"""Pydantic schemas for structured extraction, agent decisions, API contracts, and test cases."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class TimeSlot(BaseModel):
    start: str = Field(..., description="24-hour start time HH:MM, e.g., 14:00")
    end: str = Field(..., description="24-hour end time HH:MM, e.g., 16:00")


class ExtractedRepairDetails(BaseModel):
    appliance_type: Optional[str] = Field(
        default=None,
        description="Normalized appliance category: washing_machine, refrigerator, air_conditioner, microwave, water_purifier, geyser, etc.",
    )
    problem_description: Optional[str] = Field(
        default=None,
        description="Concise summary of the appliance issue described by the customer.",
    )
    address_landmark: Optional[str] = Field(
        default=None,
        description="Customer address or nearby landmark explicitly stated by the customer.",
    )
    preferred_time_slot: Optional[TimeSlot] = Field(
        default=None,
        description="Explicitly confirmed 24-hour time window, or null if missing/vague.",
    )
    language: Literal["en", "hi"] = Field(default="en")
    urgency: Literal["normal", "urgent"] = Field(default="normal")
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    missing_fields: List[str] = Field(default_factory=list)
    requires_human: bool = Field(default=False)

    # Extended semantic signals used by LangGraph conditional routing
    contradiction_detected: bool = Field(default=False)
    vague_time_detected: bool = Field(default=False)
    vague_time_phrase: Optional[str] = Field(default=None)
    urgent_keywords_found: List[str] = Field(default_factory=list)
    do_not_call_requested: bool = Field(default=False)
    is_knowledge_question: bool = Field(default=False)
    knowledge_question: Optional[str] = Field(default=None)
    extraction_mode: Literal["llm", "deterministic_demo"] = Field(default="deterministic_demo")


class SchedulingDecision(BaseModel):
    customer_id: str
    decision: str
    technician_id: Optional[str] = None
    slot: Optional[str] = None
    reason: str
    human_handoff: bool = False
    alternative_slots: List[Dict[str, str]] = Field(default_factory=list)
    waiting_list_allocation: Optional[Dict[str, Any]] = None


class CallSimulationRequest(BaseModel):
    customer_id: str
    visit_id: Optional[str] = None
    selected_key: Optional[str] = None
    customer_reply: Optional[str] = None
    no_answer: bool = False
    language: Optional[str] = None
    follow_up_reply: Optional[str] = None


class AgentRunRequest(BaseModel):
    customer_id: str
    visit_id: Optional[str] = None
    selected_key: Optional[str] = None
    customer_reply: Optional[str] = None
    no_answer: bool = False
    conversation_turns: List[str] = Field(default_factory=list)


class CampaignRequest(BaseModel):
    visit_ids: Optional[List[str]] = None
    mode: Literal["sequential", "single"] = "sequential"
    scenario_overrides: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class HandoffResolveRequest(BaseModel):
    action: Literal["APPROVE", "REJECT", "RESOLVE"] = "RESOLVE"
    operator_notes: Optional[str] = None
    approved_slot: Optional[str] = None
    approved_technician_id: Optional[str] = None
    resume_workflow: bool = True


class AppointmentPatchRequest(BaseModel):
    status: Optional[str] = None
    technician_id: Optional[str] = None
    slot_start: Optional[str] = None
    slot_end: Optional[str] = None
    notes: Optional[str] = None


class RagQueryRequest(BaseModel):
    question: str
    customer_id: Optional[str] = None
    visit_id: Optional[str] = None
    create_handoff_on_miss: bool = False


class KnowledgeDocCreateRequest(BaseModel):
    title: str
    category: Literal["faq", "pricing", "policy"] = "faq"
    content: str
