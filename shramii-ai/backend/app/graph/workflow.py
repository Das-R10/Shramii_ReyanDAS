"""Compiled LangGraph StateGraph driving SHRAMII AI multi-agent workflow."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from sqlalchemy.orm import Session

from app.core.observability import build_langgraph_run_config, get_langsmith_status, trace_operation
from app.database.models import Customer, Visit
from app.graph.nodes import (
    calling_agent_node,
    cancellation_handler_node,
    clarification_handler_node,
    decision_agent_node,
    detail_collection_agent_node,
    detail_validation_node,
    dnc_handler_node,
    follow_up_handler_node,
    human_handoff_node,
    persistence_node,
    rag_faq_handler_node,
    response_classification_node,
    retry_handler_node,
    technician_allocation_node,
)
from app.graph.state import AgentGraphState


def _route_after_classification(state: AgentGraphState) -> str:
    classification = state.get("classification", "INVALID_KEY")
    return {
        "CANCEL": "cancellation_handler",
        "CONFIRM": "detail_collection_agent",
        "RESCHEDULE": "detail_collection_agent",
        "NO_ANSWER": "retry_handler",
        "INVALID_KEY": "clarification_handler",
        "DO_NOT_CALL": "dnc_handler",
        "BLOCKED_DNC": "dnc_handler",
    }.get(classification, "clarification_handler")


def _route_after_validation(state: AgentGraphState) -> str:
    return state.get("validation_route", "decision_agent")


def _route_after_rag(state: AgentGraphState) -> str:
    rag_res = state.get("rag_result") or {}
    return "human_handoff_node" if rag_res.get("requires_human") else "decision_agent"


def build_shramii_workflow():
    """Construct and compile the genuine LangGraph StateGraph with checkpointing."""
    graph = StateGraph(AgentGraphState)

    graph.add_node("calling_agent", calling_agent_node)
    graph.add_node("response_classification", response_classification_node)
    graph.add_node("cancellation_handler", cancellation_handler_node)
    graph.add_node("retry_handler", retry_handler_node)
    graph.add_node("clarification_handler", clarification_handler_node)
    graph.add_node("dnc_handler", dnc_handler_node)
    graph.add_node("detail_collection_agent", detail_collection_agent_node)
    graph.add_node("detail_validation", detail_validation_node)
    graph.add_node("follow_up_handler", follow_up_handler_node)
    graph.add_node("rag_faq_handler", rag_faq_handler_node)
    graph.add_node("human_handoff_node", human_handoff_node)
    graph.add_node("decision_agent", decision_agent_node)
    graph.add_node("technician_allocation", technician_allocation_node)
    graph.add_node("persistence_node", persistence_node)

    graph.add_edge(START, "calling_agent")
    graph.add_edge("calling_agent", "response_classification")

    graph.add_conditional_edges(
        "response_classification",
        _route_after_classification,
        {
            "cancellation_handler": "cancellation_handler",
            "detail_collection_agent": "detail_collection_agent",
            "retry_handler": "retry_handler",
            "clarification_handler": "clarification_handler",
            "dnc_handler": "dnc_handler",
        },
    )

    graph.add_edge("cancellation_handler", "persistence_node")
    graph.add_edge("retry_handler", "persistence_node")
    graph.add_edge("clarification_handler", "persistence_node")
    graph.add_edge("dnc_handler", "persistence_node")

    graph.add_edge("detail_collection_agent", "detail_validation")
    graph.add_conditional_edges(
        "detail_validation",
        _route_after_validation,
        {
            "dnc_handler": "dnc_handler",
            "follow_up_handler": "follow_up_handler",
            "rag_faq_handler": "rag_faq_handler",
            "human_handoff_node": "human_handoff_node",
            "decision_agent": "decision_agent",
        },
    )

    graph.add_edge("follow_up_handler", "detail_collection_agent")
    graph.add_conditional_edges(
        "rag_faq_handler",
        _route_after_rag,
        {
            "human_handoff_node": "human_handoff_node",
            "decision_agent": "decision_agent",
        },
    )

    graph.add_edge("human_handoff_node", "persistence_node")
    graph.add_edge("decision_agent", "technician_allocation")
    graph.add_edge("technician_allocation", "persistence_node")
    graph.add_edge("persistence_node", END)

    checkpointer = MemorySaver()
    return graph.compile(checkpointer=checkpointer)


_compiled_workflow = None


def get_compiled_workflow():
    global _compiled_workflow
    if _compiled_workflow is None:
        _compiled_workflow = build_shramii_workflow()
    return _compiled_workflow


def get_workflow_topology() -> Dict[str, Any]:
    """Return graph nodes and edges for the frontend Agent Workflow Visualizer."""
    return {
        "nodes": [
            {"id": "START", "label": "Start", "group": "system"},
            {"id": "calling_agent", "label": "Calling Agent", "group": "agent"},
            {"id": "response_classification", "label": "Response Classification", "group": "router"},
            {"id": "cancellation_handler", "label": "Cancellation Handler", "group": "handler"},
            {"id": "retry_handler", "label": "Retry / Follow-up", "group": "handler"},
            {"id": "clarification_handler", "label": "Clarification Handler", "group": "handler"},
            {"id": "dnc_handler", "label": "Do Not Call Handler", "group": "handler"},
            {"id": "detail_collection_agent", "label": "Detail Collection Agent", "group": "agent"},
            {"id": "detail_validation", "label": "Detail Validation", "group": "router"},
            {"id": "follow_up_handler", "label": "Ask Follow-up", "group": "handler"},
            {"id": "rag_faq_handler", "label": "RAG FAQ & Pricing", "group": "rag"},
            {"id": "human_handoff_node", "label": "Human Handoff (Interrupt)", "group": "handoff"},
            {"id": "decision_agent", "label": "Decision Agent", "group": "agent"},
            {"id": "technician_allocation", "label": "Technician Allocation", "group": "scheduler"},
            {"id": "persistence_node", "label": "PostgreSQL + MongoDB", "group": "db"},
            {"id": "END", "label": "End", "group": "system"},
        ],
        "edges": [
            {"from": "START", "to": "calling_agent", "condition": "invoke"},
            {"from": "calling_agent", "to": "response_classification", "condition": "classified"},
            {"from": "response_classification", "to": "cancellation_handler", "condition": "Cancel (Key 2)"},
            {"from": "response_classification", "to": "detail_collection_agent", "condition": "Confirm (1) / Reschedule (3)"},
            {"from": "response_classification", "to": "retry_handler", "condition": "No Answer"},
            {"from": "response_classification", "to": "clarification_handler", "condition": "Invalid Key"},
            {"from": "response_classification", "to": "dnc_handler", "condition": "Do Not Call"},
            {"from": "detail_collection_agent", "to": "detail_validation", "condition": "extracted"},
            {"from": "detail_validation", "to": "follow_up_handler", "condition": "Missing / Clarify"},
            {"from": "follow_up_handler", "to": "detail_collection_agent", "condition": "next turn"},
            {"from": "detail_validation", "to": "rag_faq_handler", "condition": "FAQ / Price Query"},
            {"from": "rag_faq_handler", "to": "human_handoff_node", "condition": "Not in KB"},
            {"from": "rag_faq_handler", "to": "decision_agent", "condition": "Answered"},
            {"from": "detail_validation", "to": "human_handoff_node", "condition": "Urgent / Ambiguous"},
            {"from": "detail_validation", "to": "decision_agent", "condition": "Valid / Contradiction"},
            {"from": "decision_agent", "to": "technician_allocation", "condition": "decision ready"},
            {"from": "cancellation_handler", "to": "persistence_node", "condition": "slot released"},
            {"from": "retry_handler", "to": "persistence_node", "condition": "retry logged"},
            {"from": "clarification_handler", "to": "persistence_node", "condition": "logged"},
            {"from": "dnc_handler", "to": "persistence_node", "condition": "DNC saved"},
            {"from": "human_handoff_node", "to": "persistence_node", "condition": "escalated / resumed"},
            {"from": "technician_allocation", "to": "persistence_node", "condition": "allocated"},
            {"from": "persistence_node", "to": "END", "condition": "done"},
        ],
    }


def _load_context(db: Session, customer_id: str, visit_id: Optional[str]) -> Dict[str, Any]:
    cust = db.query(Customer).filter(Customer.id == customer_id).first()
    if cust is None:
        raise ValueError(f"Customer {customer_id} not found.")

    visit = (
        db.query(Visit).filter(Visit.id == visit_id).first()
        if visit_id
        else db.query(Visit).filter(Visit.customer_id == customer_id).order_by(Visit.visit_date.asc()).first()
    )
    customer_dict = {
        "id": cust.id,
        "name": cust.name,
        "phone": cust.phone,
        "address": cust.address,
        "landmark": cust.landmark,
        "preferred_language": cust.preferred_language,
    }
    visit_dict = (
        {
            "id": visit.id,
            "customer_id": visit.customer_id,
            "technician_id": visit.technician_id,
            "appliance_type": visit.appliance_type,
            "problem_description": visit.problem_description,
            "address_landmark": visit.address_landmark,
            "visit_date": str(visit.visit_date),
            "slot_start": visit.slot_start,
            "slot_end": visit.slot_end,
            "status": visit.status,
            "urgency": visit.urgency,
            "language": visit.language,
        }
        if visit
        else None
    )
    return {"customer": customer_dict, "visit": visit_dict}


def execute_agent_workflow(
    db: Session,
    *,
    customer_id: str,
    visit_id: Optional[str] = None,
    selected_key: Optional[str] = None,
    customer_reply: Optional[str] = None,
    no_answer: bool = False,
    conversation_turns: Optional[List[str]] = None,
    enable_interrupt: bool = False,
    simulate_scheduling_failure: bool = False,
    thread_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the compiled LangGraph workflow end-to-end and return full execution trace & state."""
    ctx = _load_context(db, customer_id, visit_id)
    tid = thread_id or f"thread_{customer_id}_{uuid.uuid4().hex[:8]}"
    app = get_compiled_workflow()
    config = build_langgraph_run_config(
        thread_id=tid,
        run_name=f"shramii_call_{customer_id}",
        metadata={"customer_id": customer_id, "visit_id": ctx["visit"]["id"] if ctx["visit"] else None},
    )

    initial_state: AgentGraphState = {
        "thread_id": tid,
        "customer_info": ctx["customer"],
        "appointment_info": ctx["visit"],
        "selected_key": selected_key,
        "customer_reply": customer_reply,
        "pending_turns": list(conversation_turns or []),
        "no_answer": no_answer,
        "enable_interrupt": enable_interrupt,
        "simulate_scheduling_failure": simulate_scheduling_failure,
        "conversation_history": [],
        "errors": [],
        "execution_events": [],
        "execution_status": "STARTED",
        "started_at": datetime.now(timezone.utc).isoformat(),
    }

    with trace_operation("shramii_langgraph_workflow", run_type="chain", inputs=initial_state) as wf_trace:
        try:
            final_state = app.invoke(initial_state, config=config)
        except Exception as exc:
            setattr(exc, "langsmith_trace_id", wf_trace.get("trace_id"))
            raise

    snapshot = app.get_state(config)
    is_interrupted = bool(getattr(snapshot, "next", ()))
    return {
        "thread_id": tid,
        "interrupted": is_interrupted,
        "next_nodes": list(snapshot.next) if is_interrupted else [],
        "customer_info": final_state.get("customer_info"),
        "appointment_info": final_state.get("appointment_info"),
        "call_response": final_state.get("call_response"),
        "extracted_details": final_state.get("extracted_details"),
        "conversation_history": final_state.get("conversation_history"),
        "agent_output": final_state.get("agent_output"),
        "scheduling_decision": final_state.get("scheduling_decision"),
        "human_handoff": final_state.get("human_handoff"),
        "waiting_list_result": final_state.get("waiting_list_result"),
        "persistence_result": final_state.get("persistence_result"),
        "execution_events": final_state.get("execution_events"),
        "execution_status": "INTERRUPTED_HANDOFF" if is_interrupted else final_state.get("execution_status"),
        "langsmith": {**get_langsmith_status(), "trace": wf_trace},
    }


def resume_interrupted_workflow(thread_id: str, resume_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Resume a LangGraph thread paused at human_handoff_node via Command(resume=...)."""
    app = get_compiled_workflow()
    config = build_langgraph_run_config(thread_id=thread_id, run_name=f"shramii_resume_{thread_id}")
    snapshot = app.get_state(config)
    if not getattr(snapshot, "next", ()):
        return {"resumed": False, "reason": "Thread is not currently paused at an interrupt."}
    final_state = app.invoke(Command(resume=resume_payload), config=config)
    return {
        "resumed": True,
        "thread_id": thread_id,
        "execution_status": final_state.get("execution_status"),
        "execution_events": final_state.get("execution_events"),
        "persistence_result": final_state.get("persistence_result"),
    }
