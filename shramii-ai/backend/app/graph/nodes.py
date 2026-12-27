"""LangGraph node implementations driving the three-agent voice AI workflow."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from langgraph.types import interrupt

from app.agents.calling_agent import run_calling_agent
from app.agents.decision_agent import run_decision_agent
from app.agents.detail_agent import run_detail_collection_agent
from app.database.models import CallResponse, Customer, DoNotCall, Visit
from app.database.mongodb import save_call_document_bundle
from app.database.postgres import get_session_factory
from app.database.repositories import is_customer_dnc
from app.graph.state import AgentGraphState
from app.rag.retriever import answer_with_rag
from app.services.handoff import create_human_handoff
from app.services.scheduling import raise_injected_scheduling_failure, release_visit_slot_and_fill_waitlist


def _record_event(
    state: AgentGraphState,
    *,
    node: str,
    status: str,
    input_summary: Any,
    output_summary: Any,
    route_taken: str | None = None,
    duration_ms: float | None = None,
) -> List[Dict[str, Any]]:
    events = list(state.get("execution_events") or [])
    events.append(
        {
            "step": len(events) + 1,
            "node": node,
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "duration_ms": duration_ms,
            "input_summary": input_summary,
            "output_summary": output_summary,
            "route_taken": route_taken,
        }
    )
    return events


def calling_agent_node(state: AgentGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    db = get_session_factory()()
    try:
        already_dnc = is_customer_dnc(db, customer["id"])
        attempts = db.query(CallResponse).filter(CallResponse.customer_id == customer["id"]).count() + 1
    finally:
        db.close()

    res = run_calling_agent(
        customer=customer,
        visit=visit,
        selected_key=state.get("selected_key"),
        customer_reply=state.get("customer_reply"),
        no_answer=bool(state.get("no_answer", False)),
        already_on_dnc=already_dnc,
        attempt_number=attempts,
    )
    history = list(state.get("conversation_history") or []) + res["transcript_turns"]
    events = _record_event(
        state,
        node="calling_agent",
        status="completed",
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        input_summary={
            "customer_id": customer["id"],
            "selected_key": state.get("selected_key"),
            "no_answer": state.get("no_answer", False),
        },
        output_summary={
            "call_id": res["call_id"],
            "call_outcome": res["call_outcome"],
            "classification": res["classification"],
        },
    )
    return {
        "call_response": res,
        "classification": res["classification"],
        "conversation_history": history,
        "agent_output": res["agent_reply"],
        "execution_events": events,
        "execution_status": "CALL_CLASSIFIED",
    }


def response_classification_node(state: AgentGraphState) -> Dict[str, Any]:
    classification = state.get("classification", "INVALID_KEY")
    route_map = {
        "CANCEL": "cancellation_handler",
        "CONFIRM": "detail_collection_agent",
        "RESCHEDULE": "detail_collection_agent",
        "NO_ANSWER": "retry_handler",
        "INVALID_KEY": "clarification_handler",
        "DO_NOT_CALL": "dnc_handler",
        "BLOCKED_DNC": "dnc_handler",
    }
    target = route_map.get(classification, "clarification_handler")
    events = _record_event(
        state,
        node="response_classification",
        status="completed",
        input_summary={"classification": classification},
        output_summary={"next_node": target},
        route_taken=target,
    )
    return {"execution_events": events}


def cancellation_handler_node(state: AgentGraphState) -> Dict[str, Any]:
    visit = state.get("appointment_info")
    customer = state["customer_info"]
    db = get_session_factory()()
    try:
        res = run_decision_agent(
            db,
            customer=customer,
            visit=visit,
            classification="CANCEL",
            extracted={},
        )
    finally:
        db.close()

    decision = res["decision"]
    alloc = decision.get("waiting_list_allocation")
    msg = (
        f"Visit cancelled and slot reassigned to waiting-list customer {alloc['customer_name']} ({alloc['customer_id']})."
        if alloc
        else "Visit cancelled and technician slot released."
    )
    history = list(state.get("conversation_history") or []) + [{"speaker": "agent", "text": msg}]
    events = _record_event(
        state,
        node="cancellation_handler",
        status="completed",
        input_summary={"visit_id": visit["id"] if visit else None},
        output_summary=decision,
        route_taken="persistence_node",
    )
    return {
        "scheduling_decision": decision,
        "waiting_list_result": alloc or {},
        "agent_output": msg,
        "conversation_history": history,
        "execution_events": events,
        "execution_status": "CANCELLED",
    }


def retry_handler_node(state: AgentGraphState) -> Dict[str, Any]:
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    db = get_session_factory()()
    try:
        res = run_decision_agent(
            db,
            customer=customer,
            visit=visit,
            classification="NO_ANSWER",
            extracted={},
        )
    finally:
        db.close()

    decision = res["decision"]
    events = _record_event(
        state,
        node="retry_handler",
        status="completed",
        input_summary={"customer_id": customer["id"], "visit_id": visit["id"] if visit else None},
        output_summary=decision,
        route_taken="persistence_node",
    )
    return {
        "scheduling_decision": decision,
        "agent_output": "NO_ANSWER recorded; appointment kept PENDING and follow-up retry scheduled.",
        "execution_events": events,
        "execution_status": "NO_ANSWER_FOLLOWUP",
    }


def clarification_handler_node(state: AgentGraphState) -> Dict[str, Any]:
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    db = get_session_factory()()
    try:
        res = run_decision_agent(
            db,
            customer=customer,
            visit=visit,
            classification="INVALID_KEY",
            extracted={},
        )
    finally:
        db.close()

    decision = res["decision"]
    msg = state.get("call_response", {}).get("agent_reply") or "Invalid key pressed. Please press 1, 2, or 3."
    events = _record_event(
        state,
        node="clarification_handler",
        status="completed",
        input_summary={"selected_key": state.get("selected_key")},
        output_summary=decision,
        route_taken="persistence_node",
    )
    return {
        "scheduling_decision": decision,
        "agent_output": msg,
        "execution_events": events,
        "execution_status": "AWAITING_VALID_KEY",
    }


def dnc_handler_node(state: AgentGraphState) -> Dict[str, Any]:
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    call_id = state.get("call_response", {}).get("call_id")
    db = get_session_factory()()
    try:
        existing = db.query(DoNotCall).filter(DoNotCall.customer_id == customer["id"]).first()
        if not existing:
            db.add(
                DoNotCall(
                    id=f"DNC_{uuid.uuid4().hex[:8].upper()}",
                    customer_id=customer["id"],
                    phone=customer["phone"],
                    reason=state.get("customer_reply") or "Customer requested Do Not Call",
                    call_id=call_id,
                )
            )
        if visit:
            release_visit_slot_and_fill_waitlist(db, visit_id=visit["id"], cancel_status="DO_NOT_CALL")
        db.commit()
        res = run_decision_agent(
            db,
            customer=customer,
            visit=visit,
            classification="DO_NOT_CALL",
            extracted={"do_not_call_requested": True},
        )
    finally:
        db.close()

    decision = res["decision"]
    msg = "Customer added to Do Not Call list. All further automated calls and retries are stopped."
    events = _record_event(
        state,
        node="dnc_handler",
        status="completed",
        input_summary={"customer_id": customer["id"]},
        output_summary=decision,
        route_taken="persistence_node",
    )
    return {
        "scheduling_decision": decision,
        "agent_output": msg,
        "execution_events": events,
        "execution_status": "DO_NOT_CALL",
    }


def detail_collection_agent_node(state: AgentGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    turns: List[str] = []
    if state.get("customer_reply"):
        turns.append(state["customer_reply"] or "")
    for item in state.get("conversation_history") or []:
        if item.get("speaker") == "customer":
            txt = item.get("text", "")
            # Remove "[Pressed X]" prefix before extraction
            cleaned = txt.split("]", 1)[1].strip() if txt.startswith("[Pressed") and "]" in txt else txt
            if cleaned and cleaned not in turns:
                turns.append(cleaned)

    out = run_detail_collection_agent(
        conversation_turns=turns,
        selected_key=state.get("selected_key"),
        existing_visit=state.get("appointment_info"),
    )
    extracted = out["extracted"]
    history = list(state.get("conversation_history") or [])
    if out.get("follow_up_question"):
        history.append({"speaker": "agent", "text": out["follow_up_question"]})

    events = _record_event(
        state,
        node="detail_collection_agent",
        status="completed",
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        input_summary={"turns": turns, "selected_key": state.get("selected_key")},
        output_summary=extracted,
    )
    return {
        "extracted_details": extracted,
        "conversation_history": history,
        "agent_output": out.get("follow_up_question") or state.get("agent_output", ""),
        "execution_events": events,
        "execution_status": "DETAILS_EXTRACTED",
    }


def detail_validation_node(state: AgentGraphState) -> Dict[str, Any]:
    ext = state.get("extracted_details") or {}
    pending = list(state.get("pending_turns") or [])

    if ext.get("do_not_call_requested"):
        route = "dnc_handler"
    elif ext.get("urgency") == "urgent":
        route = "human_handoff_node"
    elif ext.get("contradiction_detected"):
        route = "decision_agent"
    elif ext.get("is_knowledge_question"):
        route = "rag_faq_handler"
    elif ext.get("vague_time_detected"):
        route = "follow_up_handler" if pending else "human_handoff_node"
    elif ext.get("missing_fields") and pending:
        route = "follow_up_handler"
    elif ext.get("missing_fields") and not state.get("customer_reply"):
        # Pure key 1 confirmation without extra text uses existing appointment record
        route = "decision_agent"
    elif ext.get("missing_fields"):
        # Partial info provided without follow-up turns left -> ask follow-up or handoff
        route = "human_handoff_node" if "preferred_time_slot" in ext.get("missing_fields", []) and not state.get("appointment_info") else "decision_agent"
    else:
        route = "decision_agent"

    events = _record_event(
        state,
        node="detail_validation",
        status="completed",
        input_summary={
            "urgency": ext.get("urgency"),
            "contradiction": ext.get("contradiction_detected"),
            "vague_time": ext.get("vague_time_detected"),
            "missing_fields": ext.get("missing_fields"),
            "is_knowledge_question": ext.get("is_knowledge_question"),
        },
        output_summary={"route": route},
        route_taken=route,
    )
    return {"validation_route": route, "execution_events": events}


def follow_up_handler_node(state: AgentGraphState) -> Dict[str, Any]:
    pending = list(state.get("pending_turns") or [])
    next_turn = pending.pop(0) if pending else ""
    history = list(state.get("conversation_history") or [])
    if next_turn:
        history.append({"speaker": "customer", "text": next_turn})

    events = _record_event(
        state,
        node="follow_up_handler",
        status="completed",
        input_summary={"remaining_turns": len(pending)},
        output_summary={"next_customer_turn": next_turn},
        route_taken="detail_collection_agent",
    )
    return {
        "pending_turns": pending,
        "customer_reply": next_turn,
        "conversation_history": history,
        "execution_events": events,
    }


def rag_faq_handler_node(state: AgentGraphState) -> Dict[str, Any]:
    question = (state.get("extracted_details") or {}).get("knowledge_question") or state.get("customer_reply") or ""
    rag_res = answer_with_rag(question)
    history = list(state.get("conversation_history") or []) + [{"speaker": "agent", "text": rag_res["answer"]}]
    route = "human_handoff_node" if rag_res.get("requires_human") else "decision_agent"

    events = _record_event(
        state,
        node="rag_faq_handler",
        status="completed",
        input_summary={"question": question},
        output_summary={
            "answer_found": rag_res["answer_found"],
            "requires_human": rag_res["requires_human"],
            "sources": [s["source"] for s in rag_res.get("sources", [])],
        },
        route_taken=route,
    )
    return {
        "rag_result": rag_res,
        "agent_output": rag_res["answer"],
        "conversation_history": history,
        "execution_events": events,
    }


def human_handoff_node(state: AgentGraphState) -> Dict[str, Any]:
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    ext = state.get("extracted_details") or {}
    rag_res = state.get("rag_result") or {}
    call_resp = state.get("call_response") or {}
    history = state.get("conversation_history") or []
    transcript_str = " | ".join(f"{t['speaker']}: {t['text']}" for t in history)

    if ext.get("urgency") == "urgent":
        urgency = "urgent"
        reason = f"URGENT appliance safety hazard reported ({', '.join(ext.get('urgent_keywords_found') or ['hazard'])})."
        recommendation = "Immediately contact customer for safety follow-up. Advise disconnecting power only if safe. Do not schedule routine visit."
        decision_code = "URGENT_ESCALATION"
        agent_msg = (
            "URGENT SAFETY ALERT: Please stop using the appliance immediately and disconnect the power supply "
            "only if it is safe to do so. A human safety specialist is taking over immediately."
        )
    elif rag_res.get("requires_human"):
        urgency = "normal"
        reason = rag_res.get("handoff_reason") or "Customer asked a pricing/policy question not present in knowledge base."
        recommendation = "Human operator should verify exact repair estimate after technician inspection or answer policy question."
        decision_code = "HUMAN_HANDOFF"
        agent_msg = rag_res.get("answer") or "Escalated to human operator because pricing information is unavailable."
    elif ext.get("vague_time_detected"):
        urgency = "normal"
        reason = f"Ambiguous time preference ('{ext.get('vague_time_phrase')}'). Agent refused to guess a slot."
        recommendation = "Call or message customer to confirm an exact 2-hour slot before assigning technician."
        decision_code = "HUMAN_HANDOFF"
        agent_msg = (
            f"Customer provided an ambiguous time ('{ext.get('vague_time_phrase')}'). "
            "No time slot was guessed; escalated to human operator for clarification."
        )
    else:
        urgency = "normal"
        reason = "Customer response unclear or missing critical booking fields."
        recommendation = "Human operator should clarify missing details and confirm slot."
        decision_code = "HUMAN_HANDOFF"
        agent_msg = "Escalated to human operator for clarification."

    db = get_session_factory()()
    try:
        handoff_obj = create_human_handoff(
            db,
            customer_id=customer["id"],
            visit_id=visit["id"] if visit else None,
            call_id=call_resp.get("call_id"),
            thread_id=state.get("thread_id"),
            reason=reason,
            urgency=urgency,
            transcript=transcript_str,
            extracted_details=ext,
            agent_recommendation=recommendation,
        )
        handoff_payload = {
            "handoff_id": handoff_obj.id,
            "customer_id": customer["id"],
            "visit_id": visit["id"] if visit else None,
            "reason": reason,
            "urgency": urgency,
            "status": handoff_obj.status,
            "agent_recommendation": recommendation,
            "suggested_slot": handoff_obj.suggested_slot,
            "suggested_technician_id": handoff_obj.suggested_technician_id,
        }
    finally:
        db.close()

    # Optional real LangGraph interrupt/resume when running in interactive operator mode
    if state.get("enable_interrupt"):
        resumed_payload = interrupt(
            {
                "type": "human_handoff",
                "handoff": handoff_payload,
                "message": agent_msg,
            }
        )
        if isinstance(resumed_payload, dict) and resumed_payload.get("operator_notes"):
            handoff_payload["operator_resolution"] = resumed_payload

    decision = {
        "customer_id": customer["id"],
        "decision": decision_code,
        "technician_id": None,
        "slot": None,
        "reason": reason,
        "human_handoff": True,
    }
    events = _record_event(
        state,
        node="human_handoff_node",
        status="completed",
        input_summary={"urgency": urgency, "reason": reason},
        output_summary=handoff_payload,
        route_taken="persistence_node",
    )
    return {
        "human_handoff": handoff_payload,
        "scheduling_decision": decision,
        "agent_output": agent_msg,
        "execution_events": events,
        "execution_status": decision_code,
    }


def decision_agent_node(state: AgentGraphState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    ext = state.get("extracted_details") or {}
    rag_res = state.get("rag_result")
    classification = state.get("classification", "CONFIRM")

    db = get_session_factory()()
    try:
        res = run_decision_agent(
            db,
            customer=customer,
            visit=visit,
            classification=classification,
            extracted=ext,
            rag_result=rag_res,
        )
    finally:
        db.close()

    decision = res["decision"]
    events = _record_event(
        state,
        node="decision_agent",
        status="completed",
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        input_summary={"classification": classification, "preferred_slot": ext.get("preferred_time_slot")},
        output_summary=decision,
        route_taken="technician_allocation",
    )
    return {
        "scheduling_decision": decision,
        "execution_events": events,
        "execution_status": decision["decision"],
    }


def technician_allocation_node(state: AgentGraphState) -> Dict[str, Any]:
    if state.get("simulate_scheduling_failure"):
        raise_injected_scheduling_failure()
    decision = state.get("scheduling_decision") or {}
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    ext = state.get("extracted_details") or {}
    handoff_payload = state.get("human_handoff") or {}

    if decision.get("human_handoff") and not handoff_payload:
        db = get_session_factory()()
        try:
            transcript_str = " | ".join(
                f"{t['speaker']}: {t['text']}" for t in (state.get("conversation_history") or [])
            )
            ho = create_human_handoff(
                db,
                customer_id=customer["id"],
                visit_id=visit["id"] if visit else None,
                call_id=state.get("call_response", {}).get("call_id"),
                thread_id=state.get("thread_id"),
                reason=decision.get("reason", "Escalated by Decision Agent"),
                urgency=ext.get("urgency", "normal"),
                transcript=transcript_str,
                extracted_details=ext,
                agent_recommendation=decision.get("reason", "Operator review required"),
            )
            handoff_payload = {
                "handoff_id": ho.id,
                "reason": ho.reason,
                "urgency": ho.urgency,
                "status": ho.status,
            }
        finally:
            db.close()

    if decision.get("decision") == "SLOT_CONFLICT_ALTERNATIVES":
        alts = decision.get("alternative_slots") or []
        alt_str = ", ".join(f"{a['slot']} with {a['technician_name']}" for a in alts)
        agent_msg = (
            f"Your requested slot {decision.get('slot')} is already fully booked. "
            f"Available alternative slots: {alt_str}."
        )
    elif decision.get("technician_id"):
        agent_msg = (
            f"Confirmed! Technician {decision['technician_id']} is assigned for {decision.get('slot')}. "
            f"{decision.get('reason')}"
        )
    else:
        agent_msg = decision.get("reason") or state.get("agent_output", "")

    events = _record_event(
        state,
        node="technician_allocation",
        status="completed",
        input_summary={"decision": decision.get("decision")},
        output_summary={"technician_id": decision.get("technician_id"), "slot": decision.get("slot")},
        route_taken="persistence_node",
    )
    return {
        "human_handoff": handoff_payload,
        "agent_output": agent_msg,
        "execution_events": events,
    }


def persistence_node(state: AgentGraphState) -> Dict[str, Any]:
    customer = state["customer_info"]
    visit = state.get("appointment_info")
    call_resp = state.get("call_response") or {}
    ext = state.get("extracted_details") or {}
    decision = state.get("scheduling_decision") or {}
    handoff = state.get("human_handoff") or {}
    history = state.get("conversation_history") or []
    call_id = call_resp.get("call_id") or f"CALL_{uuid.uuid4().hex[:10].upper()}"
    transcript_str = " | ".join(f"{t['speaker']}: {t['text']}" for t in history)

    db = get_session_factory()()
    try:
        existing_cr = db.query(CallResponse).filter(CallResponse.call_id == call_id).first()
        if existing_cr is None:
            db.add(
                CallResponse(
                    id=f"CR_{uuid.uuid4().hex[:10].upper()}",
                    call_id=call_id,
                    customer_id=customer["id"],
                    visit_id=visit["id"] if visit else None,
                    selected_key=call_resp.get("selected_key"),
                    call_outcome=decision.get("decision") or call_resp.get("call_outcome", "UNKNOWN"),
                    language=ext.get("language") or call_resp.get("language", "en"),
                    transcript=transcript_str,
                    retry_status=call_resp.get("retry_status", "NONE"),
                    attempt_number=call_resp.get("attempt_number", 1),
                )
            )
            db.commit()
    finally:
        db.close()

    now_iso = datetime.now(timezone.utc).isoformat()
    events = _record_event(
        state,
        node="persistence_node",
        status="completed",
        input_summary={"call_id": call_id, "decision": decision.get("decision")},
        output_summary={"postgresql": "saved", "mongodb": "saved"},
        route_taken="END",
    )

    mongo_doc = save_call_document_bundle(
        customer_id=customer["id"],
        call_id=call_id,
        transcript=history,
        extracted_json=ext,
        agent_decisions=decision,
        execution_timestamps={"started_at": state.get("started_at", now_iso), "completed_at": now_iso},
        escalation_reason=handoff.get("reason") if handoff else None,
        human_handoff=bool(decision.get("human_handoff") or handoff),
        execution_events=events,
        langsmith_trace={
            "thread_id": state.get("thread_id"),
            "call_trace": call_resp.get("trace"),
        },
    )

    return {
        "execution_events": events,
        "persistence_result": {
            "postgresql_call_id": call_id,
            "mongodb_saved": True,
            "human_handoff": mongo_doc["human_handoff"],
        },
        "execution_status": "COMPLETED",
    }
