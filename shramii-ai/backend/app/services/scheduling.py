"""Atomic technician scheduling engine, double-booking prevention, and waiting-list allocation."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import (
    Customer,
    Technician,
    TechnicianSchedule,
    Visit,
    WaitingList,
)
from app.database.postgres import atomic_booking_transaction, is_postgresql
from app.database.repositories import get_tomorrow_date

STANDARD_SLOTS: List[Tuple[str, str]] = [
    ("10:00", "12:00"),
    ("12:00", "14:00"),
    ("14:00", "16:00"),
    ("16:00", "18:00"),
]


class DoubleBookingError(Exception):
    """Raised when attempting to assign a technician to an already booked overlapping slot."""


class SchedulingServiceFailure(RuntimeError):
    """Test-only injected failure for LangSmith observability verification."""


def raise_injected_scheduling_failure(reason: str | None = None) -> None:
    """Explicit test-only hook to trigger a controlled scheduling failure."""
    raise SchedulingServiceFailure(
        reason
        or "Injected test-only scheduling-service failure: technician slot transaction lock aborted before commit."
    )


def _slots_overlap(a_start: str, a_end: str, b_start: str, b_end: str) -> bool:
    return a_start < b_end and b_start < a_end


def _lock_technician_row(db: Session, technician_id: str) -> Optional[Technician]:
    query = db.query(Technician).filter(Technician.id == technician_id, Technician.active.is_(True))
    if is_postgresql():
        query = query.with_for_update()
    return query.first()


def _get_booked_slots_for_tech(
    db: Session, technician_id: str, target_date: date, exclude_visit_id: Optional[str] = None
) -> List[TechnicianSchedule]:
    query = db.query(TechnicianSchedule).filter(
        TechnicianSchedule.technician_id == technician_id,
        TechnicianSchedule.schedule_date == target_date,
        TechnicianSchedule.status == "BOOKED",
    )
    if exclude_visit_id:
        query = query.filter(TechnicianSchedule.visit_id != exclude_visit_id)
    if is_postgresql():
        query = query.with_for_update()
    return query.all()


def find_available_slots(
    db: Session,
    *,
    appliance_type: str,
    target_date: date | None = None,
    preferred_start: Optional[str] = None,
    preferred_end: Optional[str] = None,
    exclude_visit_id: Optional[str] = None,
    landmark: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return available (technician, slot) candidates ranked by skill, area match, and workload."""
    target = target_date or get_tomorrow_date()
    technicians = db.query(Technician).filter(Technician.active.is_(True)).order_by(Technician.id).all()
    candidates: List[Dict[str, Any]] = []

    for tech in technicians:
        skills = [s.lower() for s in (tech.skills or [])]
        if appliance_type and appliance_type.lower() not in skills:
            continue
        booked = _get_booked_slots_for_tech(db, tech.id, target, exclude_visit_id=exclude_visit_id)
        if len(booked) >= tech.max_daily_workload:
            continue

        area_match = False
        if landmark:
            lm_low = landmark.lower()
            area_match = any(area.lower() in lm_low for area in (tech.service_areas or []))

        for slot_obj in tech.available_slots or []:
            s_start = slot_obj["start"] if isinstance(slot_obj, dict) else slot_obj.split("-")[0]
            s_end = slot_obj["end"] if isinstance(slot_obj, dict) else slot_obj.split("-")[1]
            has_conflict = any(_slots_overlap(s_start, s_end, b.slot_start, b.slot_end) for b in booked)
            if has_conflict:
                continue

            exact_pref = bool(preferred_start and preferred_end and s_start == preferred_start and s_end == preferred_end)
            score = (100 if exact_pref else 0) + (20 if area_match else 0) - len(booked) * 5
            candidates.append(
                {
                    "technician_id": tech.id,
                    "technician_name": tech.name,
                    "slot_start": s_start,
                    "slot_end": s_end,
                    "slot": f"{s_start}-{s_end}",
                    "area_match": area_match,
                    "current_workload": len(booked),
                    "score": score,
                }
            )

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def book_technician_slot(
    db: Session,
    *,
    technician_id: str,
    visit_id: str,
    target_date: date,
    slot_start: str,
    slot_end: str,
) -> TechnicianSchedule:
    """Atomically book a technician slot, releasing any previous slot held by the same visit.

    Uses PostgreSQL row locking (FOR UPDATE) / SQLite BEGIN IMMEDIATE + DB unique booking_lock_key
    constraint so double-booking is impossible even under concurrent requests.
    """
    with atomic_booking_transaction(db):
        tech = _lock_technician_row(db, technician_id)
        if tech is None:
            raise ValueError(f"Technician {technician_id} not found or inactive.")

        visit = db.query(Visit).filter(Visit.id == visit_id).first()
        if visit is None:
            raise ValueError(f"Visit {visit_id} not found.")

        # Release existing slot(s) for this visit before rebooking
        existing_visit_scheds = (
            db.query(TechnicianSchedule)
            .filter(TechnicianSchedule.visit_id == visit_id, TechnicianSchedule.status == "BOOKED")
            .all()
        )
        for old_s in existing_visit_scheds:
            if (
                old_s.technician_id == technician_id
                and old_s.schedule_date == target_date
                and old_s.slot_start == slot_start
                and old_s.slot_end == slot_end
            ):
                # Idempotent: visit already holds this exact technician+slot
                return old_s
            old_s.status = "RELEASED"
            old_s.booking_lock_key = None
        db.flush()

        booked = _get_booked_slots_for_tech(db, technician_id, target_date, exclude_visit_id=visit_id)
        if len(booked) >= tech.max_daily_workload:
            raise DoubleBookingError(
                f"Technician {technician_id} has reached max daily workload ({tech.max_daily_workload})."
            )

        for b in booked:
            if _slots_overlap(slot_start, slot_end, b.slot_start, b.slot_end):
                raise DoubleBookingError(
                    f"Technician {technician_id} is already booked on {target_date} for {b.slot_start}-{b.slot_end} (Visit {b.visit_id})."
                )

        lock_key = f"{technician_id}:{target_date.isoformat()}:{slot_start}:{slot_end}"
        new_sched = TechnicianSchedule(
            id=f"SCHED_{uuid.uuid4().hex[:10].upper()}",
            technician_id=technician_id,
            visit_id=visit_id,
            schedule_date=target_date,
            slot_start=slot_start,
            slot_end=slot_end,
            status="BOOKED",
            booking_lock_key=lock_key,
        )
        db.add(new_sched)
        visit.technician_id = technician_id
        visit.visit_date = target_date
        visit.slot_start = slot_start
        visit.slot_end = slot_end
        try:
            db.flush()
        except IntegrityError as exc:
            raise DoubleBookingError(
                f"Database constraint prevented double booking for {lock_key}."
            ) from exc
        return new_sched


def release_visit_slot_and_fill_waitlist(
    db: Session,
    *,
    visit_id: str,
    cancel_status: str = "CANCELLED",
) -> Dict[str, Any]:
    """Release a cancelled visit's slot and allocate it to the best matching waiting-list customer."""
    freed_info: Optional[Dict[str, Any]] = None

    with atomic_booking_transaction(db):
        visit = db.query(Visit).filter(Visit.id == visit_id).first()
        if visit is None:
            raise ValueError(f"Visit {visit_id} not found.")

        visit.status = cancel_status
        active_scheds = (
            db.query(TechnicianSchedule)
            .filter(TechnicianSchedule.visit_id == visit_id, TechnicianSchedule.status == "BOOKED")
            .all()
        )
        for s in active_scheds:
            freed_info = {
                "technician_id": s.technician_id,
                "schedule_date": s.schedule_date,
                "slot_start": s.slot_start,
                "slot_end": s.slot_end,
            }
            s.status = "RELEASED"
            s.booking_lock_key = None
        db.flush()

    if not freed_info:
        return {"released": False, "waiting_list_allocation": None}

    allocation = allocate_waiting_list_for_slot(
        db,
        technician_id=freed_info["technician_id"],
        target_date=freed_info["schedule_date"],
        slot_start=freed_info["slot_start"],
        slot_end=freed_info["slot_end"],
    )
    return {
        "released": True,
        "freed_slot": {
            "technician_id": freed_info["technician_id"],
            "date": str(freed_info["schedule_date"]),
            "slot": f"{freed_info['slot_start']}-{freed_info['slot_end']}",
        },
        "waiting_list_allocation": allocation,
    }


def allocate_waiting_list_for_slot(
    db: Session,
    *,
    technician_id: str,
    target_date: date,
    slot_start: str,
    slot_end: str,
) -> Optional[Dict[str, Any]]:
    """Find best waiting-list customer matching technician skills, slot, priority, and landmark."""
    tech = db.query(Technician).filter(Technician.id == technician_id, Technician.active.is_(True)).first()
    if tech is None:
        return None

    waiting_rows = (
        db.query(WaitingList, Customer)
        .join(Customer, WaitingList.customer_id == Customer.id)
        .filter(WaitingList.status == "WAITING", WaitingList.preferred_date == target_date)
        .order_by(WaitingList.priority.asc(), WaitingList.created_at.asc())
        .all()
    )

    tech_skills = {s.lower() for s in (tech.skills or [])}
    tech_areas = [a.lower() for a in (tech.service_areas or [])]

    scored_matches: List[Tuple[int, WaitingList, Customer, bool, bool]] = []
    for wait, cust in waiting_rows:
        if wait.appliance_type.lower() not in tech_skills:
            continue
        exact_slot = wait.preferred_slot_start == slot_start and wait.preferred_slot_end == slot_end
        overlap_slot = _slots_overlap(wait.preferred_slot_start, wait.preferred_slot_end, slot_start, slot_end)
        area_match = any(area in (wait.address_landmark or "").lower() for area in tech_areas)
        score = (
            (100 if exact_slot else (40 if overlap_slot else 10))
            + (25 if area_match else 0)
            + max(0, (10 - wait.priority) * 5)
        )
        scored_matches.append((score, wait, cust, exact_slot, area_match))

    if not scored_matches:
        return None

    scored_matches.sort(key=lambda item: item[0], reverse=True)
    _, best_wait, best_cust, exact_slot, area_match = scored_matches[0]

    new_visit_id = f"VISIT_WL_{best_wait.id}"
    existing_wl_visit = db.query(Visit).filter(Visit.id == new_visit_id).first()
    if existing_wl_visit is None:
        new_visit = Visit(
            id=new_visit_id,
            customer_id=best_cust.id,
            technician_id=tech.id,
            appliance_type=best_wait.appliance_type,
            problem_description=best_wait.problem_description,
            address_landmark=best_wait.address_landmark,
            visit_date=target_date,
            slot_start=slot_start,
            slot_end=slot_end,
            status="CONFIRMED",
            urgency="normal",
            language=best_cust.preferred_language,
            notes=f"Auto-allocated from waiting list ({best_wait.id})",
        )
        db.add(new_visit)
        db.commit()
    else:
        existing_wl_visit.status = "CONFIRMED"
        db.commit()

    book_technician_slot(
        db,
        technician_id=tech.id,
        visit_id=new_visit_id,
        target_date=target_date,
        slot_start=slot_start,
        slot_end=slot_end,
    )

    reason_parts = [
        f"Matched waiting-list entry {best_wait.id} (priority {best_wait.priority})",
        f"technician {tech.id} ({tech.name}) supports {best_wait.appliance_type}",
        "exact preferred slot match" if exact_slot else f"assigned freed slot {slot_start}-{slot_end}",
    ]
    if area_match:
        reason_parts.append(f"landmark '{best_wait.address_landmark}' matches technician service area")
    reason = "; ".join(reason_parts) + "."

    best_wait.status = "ALLOCATED"
    best_wait.allocated_visit_id = new_visit_id
    best_wait.allocated_technician_id = tech.id
    best_wait.allocation_reason = reason
    db.commit()

    return {
        "waiting_list_id": best_wait.id,
        "customer_id": best_cust.id,
        "customer_name": best_cust.name,
        "visit_id": new_visit_id,
        "technician_id": tech.id,
        "technician_name": tech.name,
        "slot": f"{slot_start}-{slot_end}",
        "reason": reason,
    }
