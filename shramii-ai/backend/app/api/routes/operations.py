"""Operational API routes: health, overview KPIs, customers, appointments, technicians, waiting list, handoffs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.observability import get_langsmith_status
from app.database.models import Customer, DoNotCall, HumanHandoff, Technician, Visit, WaitingList
from app.database.mongodb import get_mongodb_status
from app.database.postgres import get_db, get_sql_database_status
from app.database.repositories import get_dashboard_metrics, get_tomorrow_date, get_tomorrow_schedule_grouped_by_technician
from app.graph.workflow import resume_interrupted_workflow
from app.schemas.domain import AppointmentPatchRequest, HandoffResolveRequest
from app.services.handoff import resolve_human_handoff
from app.services.scheduling import DoubleBookingError, book_technician_slot, release_visit_slot_and_fill_waitlist
from data.seed_data import seed_all_data

router = APIRouter(prefix="/api", tags=["operations"])


@router.get("/health")
def health_check() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "demo_mode": not settings.is_llm_configured,
        "llm_configured": settings.is_llm_configured,
        "llm_model": settings.OPENAI_MODEL,
        "sql_database": get_sql_database_status(),
        "mongodb": get_mongodb_status(),
        "langsmith": get_langsmith_status(),
    }


@router.get("/overview")
def overview_dashboard(db: Session = Depends(get_db)) -> Dict[str, Any]:
    metrics = get_dashboard_metrics(db)
    metrics["system_status"] = health_check()
    return metrics


@router.get("/customers")
def list_customers(db: Session = Depends(get_db)) -> Dict[str, Any]:
    customers = db.query(Customer).order_by(Customer.id.asc()).all()
    dnc_ids = {d.customer_id for d in db.query(DoNotCall).all()}
    items = []
    for c in customers:
        latest_visit = db.query(Visit).filter(Visit.customer_id == c.id).order_by(Visit.visit_date.desc()).first()
        items.append(
            {
                "id": c.id,
                "name": c.name,
                "phone": c.phone,
                "address": c.address,
                "landmark": c.landmark,
                "preferred_language": c.preferred_language,
                "do_not_call": c.id in dnc_ids,
                "latest_visit_id": latest_visit.id if latest_visit else None,
                "latest_visit_status": latest_visit.status if latest_visit else None,
                "appliance_type": latest_visit.appliance_type if latest_visit else None,
            }
        )
    return {"customers": items, "total": len(items)}


@router.get("/appointments")
def list_appointments(search: str = "", status: str = "", db: Session = Depends(get_db)) -> Dict[str, Any]:
    query = (
        db.query(Visit, Customer, Technician)
        .join(Customer, Visit.customer_id == Customer.id)
        .outerjoin(Technician, Visit.technician_id == Technician.id)
        .order_by(Visit.id.asc())
    )
    rows = query.all()
    dnc_ids = {d.customer_id for d in db.query(DoNotCall).all()}
    results = []
    s_low = search.strip().lower()
    st_up = status.strip().upper()

    for visit, cust, tech in rows:
        if st_up and visit.status != st_up:
            continue
        if s_low:
            hay = f"{visit.id} {cust.id} {cust.name} {visit.appliance_type} {visit.problem_description} {visit.address_landmark} {tech.name if tech else ''}".lower()
            if s_low not in hay:
                continue
        results.append(
            {
                "id": visit.id,
                "customer_id": cust.id,
                "customer_name": cust.name,
                "customer_phone": cust.phone,
                "appliance_type": visit.appliance_type,
                "problem_description": visit.problem_description,
                "address_landmark": visit.address_landmark,
                "visit_date": str(visit.visit_date),
                "slot_start": visit.slot_start,
                "slot_end": visit.slot_end,
                "time_slot": f"{visit.slot_start}-{visit.slot_end}" if visit.slot_start and visit.slot_end else "Unassigned",
                "technician_id": visit.technician_id,
                "technician_name": tech.name if tech else "Unassigned",
                "status": visit.status,
                "urgency": visit.urgency,
                "language": visit.language,
                "retry_count": visit.retry_count,
                "do_not_call": cust.id in dnc_ids,
                "notes": visit.notes,
            }
        )
    return {"appointments": results, "total": len(results)}


@router.patch("/appointments/{visit_id}")
def patch_appointment(visit_id: str, payload: AppointmentPatchRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    visit = db.query(Visit).filter(Visit.id == visit_id).first()
    if visit is None:
        raise HTTPException(status_code=404, detail=f"Appointment {visit_id} not found")

    if payload.status == "CANCELLED":
        rel = release_visit_slot_and_fill_waitlist(db, visit_id=visit_id, cancel_status="CANCELLED")
        return {"updated": True, "visit_id": visit_id, "status": "CANCELLED", "release_result": rel}

    if payload.technician_id and payload.slot_start and payload.slot_end:
        try:
            book_technician_slot(
                db,
                technician_id=payload.technician_id,
                visit_id=visit_id,
                target_date=visit.visit_date,
                slot_start=payload.slot_start,
                slot_end=payload.slot_end,
            )
        except DoubleBookingError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    if payload.status:
        visit.status = payload.status
    if payload.notes is not None:
        visit.notes = payload.notes
    db.commit()
    db.refresh(visit)
    return {"updated": True, "visit_id": visit.id, "status": visit.status, "technician_id": visit.technician_id}


@router.get("/technicians/schedule")
def technicians_schedule(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return get_tomorrow_schedule_grouped_by_technician(db, get_tomorrow_date())


@router.post("/technicians/test-double-booking")
def test_double_booking_protection(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Attempt an overlapping booking for an already-booked slot to prove DB constraint protection."""
    tomorrow = get_tomorrow_date()
    try:
        # TECH_02 is booked 10:00-12:00 on VISIT_002; attempt to book VISIT_004 on the same slot
        book_technician_slot(
            db,
            technician_id="TECH_02",
            visit_id="VISIT_004",
            target_date=tomorrow,
            slot_start="10:00",
            slot_end="12:00",
        )
        return {"double_booking_prevented": False, "error": "Unexpectedly allowed overlapping slot"}
    except DoubleBookingError as exc:
        return {
            "double_booking_prevented": True,
            "attempted_technician": "TECH_02",
            "attempted_slot": "10:00-12:00",
            "attempted_visit": "VISIT_004",
            "guard_message": str(exc),
        }


@router.get("/waiting-list")
def list_waiting_list(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = (
        db.query(WaitingList, Customer, Technician)
        .join(Customer, WaitingList.customer_id == Customer.id)
        .outerjoin(Technician, WaitingList.allocated_technician_id == Technician.id)
        .order_by(WaitingList.priority.asc(), WaitingList.id.asc())
        .all()
    )
    items = []
    for wait, cust, tech in rows:
        items.append(
            {
                "id": wait.id,
                "customer_id": cust.id,
                "customer_name": cust.name,
                "customer_phone": cust.phone,
                "appliance_type": wait.appliance_type,
                "problem_description": wait.problem_description,
                "address_landmark": wait.address_landmark,
                "preferred_date": str(wait.preferred_date),
                "preferred_time": f"{wait.preferred_slot_start}-{wait.preferred_slot_end}",
                "priority": wait.priority,
                "status": wait.status,
                "allocated_visit_id": wait.allocated_visit_id,
                "allocated_technician_id": wait.allocated_technician_id,
                "allocated_technician_name": tech.name if tech else None,
                "allocation_reason": wait.allocation_reason,
            }
        )
    return {"waiting_list": items, "total": len(items)}


@router.get("/handoffs")
def list_handoffs(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = (
        db.query(HumanHandoff, Customer)
        .join(Customer, HumanHandoff.customer_id == Customer.id)
        .order_by(HumanHandoff.created_at.desc())
        .all()
    )
    items = []
    for ho, cust in rows:
        items.append(
            {
                "id": ho.id,
                "customer_id": cust.id,
                "customer_name": cust.name,
                "customer_phone": cust.phone,
                "visit_id": ho.visit_id,
                "call_id": ho.call_id,
                "thread_id": ho.thread_id,
                "reason": ho.reason,
                "urgency": ho.urgency,
                "transcript": ho.transcript,
                "extracted_details": ho.extracted_details,
                "agent_recommendation": ho.agent_recommendation,
                "suggested_slot": ho.suggested_slot,
                "suggested_technician_id": ho.suggested_technician_id,
                "status": ho.status,
                "operator_notes": ho.operator_notes,
                "resolved_at": ho.resolved_at.isoformat() if ho.resolved_at else None,
                "created_at": ho.created_at.isoformat() if ho.created_at else None,
            }
        )
    return {"handoffs": items, "total": len(items)}


@router.post("/handoffs/{handoff_id}/resolve")
def resolve_handoff_endpoint(
    handoff_id: str, payload: HandoffResolveRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    try:
        res = resolve_human_handoff(
            db,
            handoff_id=handoff_id,
            action=payload.action,
            operator_notes=payload.operator_notes,
            approved_slot=payload.approved_slot,
            approved_technician_id=payload.approved_technician_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    ho = db.query(HumanHandoff).filter(HumanHandoff.id == handoff_id).first()
    resume_result = None
    if payload.resume_workflow and ho and ho.thread_id:
        resume_result = resume_interrupted_workflow(
            ho.thread_id,
            {
                "action": payload.action,
                "operator_notes": payload.operator_notes,
                "resolved_at": datetime.now(timezone.utc).isoformat(),
            },
        )
    res["workflow_resume"] = resume_result
    return res


@router.post("/admin/reset")
def reset_demo_data(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return seed_all_data(db, reset=True)
