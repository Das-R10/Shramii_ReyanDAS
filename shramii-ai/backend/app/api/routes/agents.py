"""Agent workflow, call simulation, campaign, and MongoDB log routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.models import CallResponse, Customer
from app.database.mongodb import (
    get_human_handoff_mongo_logs,
    get_recent_decision_logs,
    get_sample_mongo_document,
)
from app.database.postgres import get_db
from app.graph.workflow import execute_agent_workflow, get_workflow_topology, resume_interrupted_workflow
from app.schemas.domain import AgentRunRequest, CallSimulationRequest, CampaignRequest
from app.services.call_simulator import DEFAULT_CAMPAIGN_SCRIPTS, run_calling_campaign, run_simulated_call

router = APIRouter(prefix="/api", tags=["agents"])


@router.get("/calls/campaign/scripts")
def get_campaign_scripts() -> Dict[str, Any]:
    return {"scripts": DEFAULT_CAMPAIGN_SCRIPTS}


@router.post("/calls/simulate")
def simulate_single_call(payload: CallSimulationRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        return run_simulated_call(
            db,
            customer_id=payload.customer_id,
            visit_id=payload.visit_id,
            selected_key=payload.selected_key,
            customer_reply=payload.customer_reply,
            no_answer=payload.no_answer,
            follow_up_reply=payload.follow_up_reply,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/calls/campaign")
def simulate_campaign(payload: CampaignRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    return run_calling_campaign(
        db,
        visit_ids=payload.visit_ids,
        scenario_overrides=payload.scenario_overrides,
    )


@router.get("/calls/history")
def list_call_history(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = (
        db.query(CallResponse, Customer)
        .join(Customer, CallResponse.customer_id == Customer.id)
        .order_by(CallResponse.created_at.desc())
        .limit(50)
        .all()
    )
    items = [
        {
            "id": cr.id,
            "call_id": cr.call_id,
            "customer_id": cr.customer_id,
            "customer_name": cust.name,
            "visit_id": cr.visit_id,
            "selected_key": cr.selected_key,
            "call_outcome": cr.call_outcome,
            "language": cr.language,
            "transcript": cr.transcript,
            "retry_status": cr.retry_status,
            "attempt_number": cr.attempt_number,
            "created_at": cr.created_at.isoformat() if cr.created_at else None,
        }
        for cr, cust in rows
    ]
    return {"calls": items, "total": len(items)}


@router.post("/agent/run")
def run_agent_graph(
    payload: AgentRunRequest, enable_interrupt: bool = False, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    try:
        return execute_agent_workflow(
            db,
            customer_id=payload.customer_id,
            visit_id=payload.visit_id,
            selected_key=payload.selected_key,
            customer_reply=payload.customer_reply,
            no_answer=payload.no_answer,
            conversation_turns=payload.conversation_turns,
            enable_interrupt=enable_interrupt,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/agent/resume/{thread_id}")
def resume_agent_graph(thread_id: str, resume_payload: Dict[str, Any]) -> Dict[str, Any]:
    return resume_interrupted_workflow(thread_id, resume_payload)


@router.get("/agent/topology")
def get_topology() -> Dict[str, Any]:
    return get_workflow_topology()


@router.get("/agent/logs")
def get_agent_mongo_logs() -> Dict[str, Any]:
    return {
        "recent_decision_logs": get_recent_decision_logs(limit=25),
        "human_handoff_logs": get_human_handoff_mongo_logs(limit=25),
        "sample_document": get_sample_mongo_document(),
        "human_handoff_query": '{"$or": [{"human_handoff": true}, {"escalation_reason": {"$ne": null}}]}',
    }
