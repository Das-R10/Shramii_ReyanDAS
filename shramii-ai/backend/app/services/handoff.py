"""Human handoff creation, operator review, approval, and workflow resumption service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.database.models import HumanHandoff, Visit
from app.database.repositories import get_tomorrow_date
from app.services.scheduling import DoubleBookingError, book_technician_slot, find_available_slots


def create_human_handoff(
    db: Session,
    *,
    customer_id: str,
    visit_id: Optional[str],
    call_id: Optional[str],
    thread_id: Optional[str],
    reason: str,
    urgency: str,
    transcript: str,
    extracted_details: Dict[str, Any],
    agent_recommendation: str,
    suggested_slot: Optional[str] = None,
    suggested_technician_id: Optional[str] = None,
) -> HumanHandoff:
    """Persist an open human handoff record and mark visit status appropriately."""
    # Avoid duplicate open handoffs for the exact same call_id
    if call_id:
        existing = (
            db.query(HumanHandoff)
            .filter(HumanHandoff.call_id == call_id, HumanHandoff.status == "OPEN")
            .first()
        )
        if existing:
            return existing

    # Suggest an available slot/technician if none provided and case is not urgent safety-stop
    if not suggested_slot and urgency != "urgent" and visit_id:
        visit = db.query(Visit).filter(Visit.id == visit_id).first()
        if visit:
            candidates = find_available_slots(
                db,
                appliance_type=extracted_details.get("appliance_type") or visit.appliance_type,
                target_date=visit.visit_date,
                exclude_visit_id=visit.id,
                landmark=extracted_details.get("address_landmark") or visit.address_landmark,
            )
            if candidates:
                suggested_slot = candidates[0]["slot"]
                suggested_technician_id = candidates[0]["technician_id"]

    handoff = HumanHandoff(
        id=f"HO_{uuid.uuid4().hex[:10].upper()}",
        customer_id=customer_id,
        visit_id=visit_id,
        call_id=call_id,
        thread_id=thread_id,
        reason=reason,
        urgency="urgent" if urgency == "urgent" else "normal",
        transcript=transcript,
        extracted_details=extracted_details,
        agent_recommendation=agent_recommendation,
        suggested_slot=suggested_slot,
        suggested_technician_id=suggested_technician_id,
        status="OPEN",
    )
    db.add(handoff)

    if visit_id:
        visit = db.query(Visit).filter(Visit.id == visit_id).first()
        if visit:
            if urgency == "urgent":
                visit.status = "URGENT_ESCALATED"
                visit.urgency = "urgent"
            elif visit.status not in ("NEEDS_RESCHEDULE", "CANCELLED", "DO_NOT_CALL"):
                visit.status = "HUMAN_HANDOFF"
    db.commit()
    db.refresh(handoff)
    return handoff


def resolve_human_handoff(
    db: Session,
    *,
    handoff_id: str,
    action: str,
    operator_notes: Optional[str] = None,
    approved_slot: Optional[str] = None,
    approved_technician_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Approve, reject, or resolve a human handoff and optionally book approved slot."""
    handoff = db.query(HumanHandoff).filter(HumanHandoff.id == handoff_id).first()
    if handoff is None:
        raise ValueError(f"HumanHandoff {handoff_id} not found.")

    handoff.operator_notes = operator_notes or handoff.operator_notes
    handoff.resolved_at = datetime.now(timezone.utc)

    booking_result = None
    if action == "APPROVE":
        handoff.status = "APPROVED"
        slot_str = approved_slot or handoff.suggested_slot
        tech_id = approved_technician_id or handoff.suggested_technician_id
        if handoff.visit_id and slot_str and tech_id and "-" in slot_str:
            s_start, s_end = [p.strip() for p in slot_str.split("-", 1)]
            visit = db.query(Visit).filter(Visit.id == handoff.visit_id).first()
            target_date = visit.visit_date if visit else get_tomorrow_date()
            try:
                sched = book_technician_slot(
                    db,
                    technician_id=tech_id,
                    visit_id=handoff.visit_id,
                    target_date=target_date,
                    slot_start=s_start,
                    slot_end=s_end,
                )
                if visit:
                    visit.status = "CONFIRMED"
                    db.commit()
                booking_result = {
                    "booked": True,
                    "schedule_id": sched.id,
                    "technician_id": tech_id,
                    "slot": slot_str,
                }
            except DoubleBookingError as exc:
                booking_result = {"booked": False, "error": str(exc)}
    elif action == "REJECT":
        handoff.status = "REJECTED"
        if handoff.visit_id:
            visit = db.query(Visit).filter(Visit.id == handoff.visit_id).first()
            if visit and visit.status == "HUMAN_HANDOFF":
                visit.status = "NEEDS_RESCHEDULE"
    else:
        handoff.status = "RESOLVED"
        if handoff.visit_id:
            visit = db.query(Visit).filter(Visit.id == handoff.visit_id).first()
            if visit and visit.status == "HUMAN_HANDOFF":
                visit.status = "CONFIRMED"

    db.commit()
    db.refresh(handoff)
    return {
        "handoff_id": handoff.id,
        "status": handoff.status,
        "operator_notes": handoff.operator_notes,
        "resolved_at": handoff.resolved_at.isoformat() if handoff.resolved_at else None,
        "booking_result": booking_result,
    }
