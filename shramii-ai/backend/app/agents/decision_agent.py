"""Agent 3: Decision & Scheduling Agent — makes operational scheduling and escalation decisions."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.observability import trace_operation
from app.database.models import Technician, Visit
from app.database.repositories import get_tomorrow_date
from app.services.scheduling import (
    DoubleBookingError,
    book_technician_slot,
    find_available_slots,
    release_visit_slot_and_fill_waitlist,
)
from app.schemas.domain import SchedulingDecision


def run_decision_agent(
    db: Session,
    *,
    customer: Dict[str, Any],
    visit: Optional[Dict[str, Any]],
    classification: str,
    extracted: Dict[str, Any],
    rag_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate workflow state and produce a deterministic SchedulingDecision + DB action."""
    customer_id = customer["id"]
    visit_id = visit["id"] if visit else None
    target_date = get_tomorrow_date()

    with trace_operation(
        "decision_agent",
        run_type="chain",
        inputs={"customer_id": customer_id, "visit_id": visit_id, "classification": classification},
    ) as trace:
        # 1. Do Not Call
        if classification in ("DO_NOT_CALL", "BLOCKED_DNC") or extracted.get("do_not_call_requested"):
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="DO_NOT_CALL_RECORDED",
                technician_id=None,
                slot=None,
                reason="Customer requested Do Not Call. Automated contact stopped and preference saved.",
                human_handoff=False,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 2. Urgent Appliance Hazard -> Immediate Human Escalation (never normal scheduling)
        if extracted.get("urgency") == "urgent":
            kw = ", ".join(extracted.get("urgent_keywords_found") or ["urgent hazard"])
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="URGENT_ESCALATION",
                technician_id=None,
                slot=None,
                reason=f"URGENT hazard detected ({kw}). Normal scheduling halted; escalated immediately to human safety operator.",
                human_handoff=True,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 3. Contradiction (Case 3: pressed 1 then said won't be home)
        if extracted.get("contradiction_detected"):
            if visit_id:
                release_visit_slot_and_fill_waitlist(db, visit_id=visit_id, cancel_status="NEEDS_RESCHEDULE")
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="NEEDS_RESCHEDULE",
                technician_id=None,
                slot=None,
                reason="Customer pressed 1 to confirm but stated they will not be home. Marked NEEDS_RESCHEDULE instead of confirmed.",
                human_handoff=True,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 4. Unanswered RAG / Unknown Price Question (Case 7)
        if rag_result and rag_result.get("requires_human"):
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="HUMAN_HANDOFF",
                technician_id=None,
                slot=None,
                reason=rag_result.get("handoff_reason") or "Question unavailable in knowledge base; escalated to human operator.",
                human_handoff=True,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 5. No Answer (Case 2)
        if classification == "NO_ANSWER":
            if visit_id:
                v_obj = db.query(Visit).filter(Visit.id == visit_id).first()
                if v_obj:
                    v_obj.retry_count += 1
                    v_obj.notes = "NO_ANSWER recorded; follow-up retry scheduled."
                    db.commit()
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="NO_ANSWER_RETRY",
                technician_id=visit.get("technician_id") if visit else None,
                slot=f"{visit['slot_start']}-{visit['slot_end']}" if visit and visit.get("slot_start") else None,
                reason="Customer did not answer. Recorded NO_ANSWER, kept appointment PENDING, and scheduled follow-up.",
                human_handoff=False,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 6. Invalid Key (Case 1)
        if classification == "INVALID_KEY":
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="INVALID_KEY_CLARIFY",
                technician_id=visit.get("technician_id") if visit else None,
                slot=f"{visit['slot_start']}-{visit['slot_end']}" if visit and visit.get("slot_start") else None,
                reason="Invalid keypad entry recorded; requested valid input (1 confirm, 2 cancel, 3 reschedule).",
                human_handoff=False,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 7. Cancellation (Key 2) -> Release slot and check waiting list
        if classification == "CANCEL":
            wl_res = (
                release_visit_slot_and_fill_waitlist(db, visit_id=visit_id, cancel_status="CANCELLED")
                if visit_id
                else {"released": False, "waiting_list_allocation": None}
            )
            alloc = wl_res.get("waiting_list_allocation")
            if alloc:
                decision = SchedulingDecision(
                    customer_id=customer_id,
                    decision="CANCELLED_AND_REALLOCATED",
                    technician_id=alloc["technician_id"],
                    slot=alloc["slot"],
                    reason=f"Appointment cancelled and slot released; reallocated to waiting-list customer {alloc['customer_id']} ({alloc['reason']}).",
                    human_handoff=False,
                    waiting_list_allocation=alloc,
                )
            else:
                decision = SchedulingDecision(
                    customer_id=customer_id,
                    decision="CANCELLED_NO_WAITLIST_MATCH",
                    technician_id=None,
                    slot=wl_res.get("freed_slot", {}).get("slot") if wl_res.get("freed_slot") else None,
                    reason="Appointment cancelled and technician slot released; no matching waiting-list customer available.",
                    human_handoff=False,
                )
            return {"decision": decision.model_dump(), "trace": trace}

        # 8. Vague Time / Ambiguous Response (Case 4) -> Do not guess time; escalate / ask clarification
        if extracted.get("vague_time_detected"):
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="HUMAN_HANDOFF",
                technician_id=None,
                slot=None,
                reason=(
                    f"Ambiguous time expression detected ('{extracted.get('vague_time_phrase')}'). "
                    "Refusing to guess time slot; escalated for clarification/human handoff."
                ),
                human_handoff=True,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # 9. Confirm or Reschedule with slot check & double-booking protection
        pref = extracted.get("preferred_time_slot")
        req_start = pref["start"] if isinstance(pref, dict) else (visit.get("slot_start") if visit else None)
        req_end = pref["end"] if isinstance(pref, dict) else (visit.get("slot_end") if visit else None)
        appliance = extracted.get("appliance_type") or (visit.get("appliance_type") if visit else "washing_machine")
        landmark = extracted.get("address_landmark") or (visit.get("address_landmark") if visit else None)

        if not req_start or not req_end:
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="HUMAN_HANDOFF",
                technician_id=None,
                slot=None,
                reason="Preferred time slot missing after follow-up; escalated to human coordinator.",
                human_handoff=True,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # Check if visit already owns that exact slot and technician supports it (confirm flow)
        if visit_id and visit and visit.get("technician_id") and visit.get("slot_start") == req_start and visit.get("slot_end") == req_end:
            tech_id = visit["technician_id"]
            v_obj = db.query(Visit).filter(Visit.id == visit_id).first()
            if v_obj:
                v_obj.status = "CONFIRMED"
                if extracted.get("problem_description"):
                    v_obj.problem_description = extracted["problem_description"]
                if extracted.get("address_landmark"):
                    v_obj.address_landmark = extracted["address_landmark"]
                v_obj.language = extracted.get("language", v_obj.language)
                db.commit()
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="ASSIGNED",
                technician_id=tech_id,
                slot=f"{req_start}-{req_end}",
                reason=f"Technician {tech_id} confirmed and supports {appliance} repairs at {req_start}-{req_end}.",
                human_handoff=False,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        # Otherwise find an available technician for the requested slot
        all_candidates = find_available_slots(
            db,
            appliance_type=appliance,
            target_date=target_date,
            preferred_start=req_start,
            preferred_end=req_end,
            exclude_visit_id=visit_id,
            landmark=landmark,
        )
        exact_matches = [
            c for c in all_candidates if c["slot_start"] == req_start and c["slot_end"] == req_end
        ]

        if not exact_matches:
            # Case 5: Requested slot is fully booked -> suggest available alternatives!
            alts: List[Dict[str, str]] = [
                {
                    "technician_id": c["technician_id"],
                    "technician_name": c["technician_name"],
                    "slot": c["slot"],
                }
                for c in all_candidates[:3]
            ]
            if visit_id:
                v_obj = db.query(Visit).filter(Visit.id == visit_id).first()
                if v_obj:
                    v_obj.status = "NEEDS_RESCHEDULE"
                    db.commit()
            alt_text = ", ".join(f"{a['slot']} ({a['technician_id']})" for a in alts) or "no slots left today"
            decision = SchedulingDecision(
                customer_id=customer_id,
                decision="SLOT_CONFLICT_ALTERNATIVES",
                technician_id=None,
                slot=f"{req_start}-{req_end}",
                reason=f"Requested slot {req_start}-{req_end} is fully booked for {appliance}. Suggested alternatives: {alt_text}.",
                human_handoff=len(alts) == 0,
                alternative_slots=alts,
            )
            return {"decision": decision.model_dump(), "trace": trace}

        chosen = exact_matches[0]
        if visit_id:
            try:
                book_technician_slot(
                    db,
                    technician_id=chosen["technician_id"],
                    visit_id=visit_id,
                    target_date=target_date,
                    slot_start=req_start,
                    slot_end=req_end,
                )
                v_obj = db.query(Visit).filter(Visit.id == visit_id).first()
                if v_obj:
                    v_obj.status = "RESCHEDULED" if classification == "RESCHEDULE" else "CONFIRMED"
                    if extracted.get("problem_description"):
                        v_obj.problem_description = extracted["problem_description"]
                    if extracted.get("address_landmark"):
                        v_obj.address_landmark = extracted["address_landmark"]
                    v_obj.language = extracted.get("language", v_obj.language)
                    db.commit()
            except DoubleBookingError as exc:
                decision = SchedulingDecision(
                    customer_id=customer_id,
                    decision="HUMAN_HANDOFF",
                    technician_id=None,
                    slot=f"{req_start}-{req_end}",
                    reason=f"Concurrency lock prevented double booking: {exc}",
                    human_handoff=True,
                )
                return {"decision": decision.model_dump(), "trace": trace}

        decision = SchedulingDecision(
            customer_id=customer_id,
            decision="RESCHEDULED" if classification == "RESCHEDULE" else "ASSIGNED",
            technician_id=chosen["technician_id"],
            slot=chosen["slot"],
            reason=f"Technician {chosen['technician_id']} ({chosen['technician_name']}) is available and supports {appliance} repairs.",
            human_handoff=False,
        )
        return {"decision": decision.model_dump(), "trace": trace}
