"""Shared LangGraph workflow state definition."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict


class AgentGraphState(TypedDict, total=False):
    # Core required state fields
    customer_info: Dict[str, Any]
    appointment_info: Optional[Dict[str, Any]]
    call_response: Dict[str, Any]
    extracted_details: Dict[str, Any]
    conversation_history: List[Dict[str, Any]]
    agent_output: str
    scheduling_decision: Dict[str, Any]
    human_handoff: Dict[str, Any]
    errors: List[str]
    execution_status: str

    # Inputs & routing controls
    thread_id: str
    selected_key: Optional[str]
    customer_reply: Optional[str]
    pending_turns: List[str]
    no_answer: bool
    enable_interrupt: bool
    simulate_scheduling_failure: bool
    classification: str
    validation_route: str
    rag_result: Dict[str, Any]
    waiting_list_result: Dict[str, Any]
    persistence_result: Dict[str, Any]
    execution_events: List[Dict[str, Any]]
    started_at: str
