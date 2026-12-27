"""Simulated calling campaign service driving the LangGraph workflow across customers."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database.models import Customer, Visit
from app.database.repositories import get_tomorrow_date
from app.graph.workflow import execute_agent_workflow

# Default realistic behaviors when an operator launches a full 10-customer campaign simulation
DEFAULT_CAMPAIGN_SCRIPTS: Dict[str, Dict[str, Any]] = {
    "CUST_001": {
        "selected_key": "1",
        "customer_reply": "My washing machine is making a loud noise. My house is near City Mall. I prefer 10 AM to 12 PM.",
        "no_answer": False,
    },
    "CUST_002": {
        "selected_key": "1",
        "customer_reply": "Confirmed, split AC blowing warm air near High Court Gate, 10 AM to 12 PM.",
        "no_answer": False,
    },
    "CUST_003": {
        "selected_key": "1",
        "customer_reply": "Mera fridge thanda nahi kar raha hai. Mera ghar railway station ke paas hai. Subah 10 se 12 baje ka slot theek hai.",
        "no_answer": False,
    },
    "CUST_004": {
        "selected_key": "2",
        "customer_reply": "Please cancel tomorrow's visit, issue resolved on its own.",
        "no_answer": False,
    },
    "CUST_005": {
        "selected_key": "1",
        "customer_reply": "Mera fridge thanda nahi kar raha hai. Mera ghar railway station ke paas hai. Mujhe dopahar 12 se 2 baje ka slot chahiye.",
        "no_answer": False,
    },
    "CUST_006": {
        "selected_key": "3",
        "customer_reply": "Please reschedule my AC visit near Phoenix Mall to 12 PM to 2 PM.",
        "no_answer": False,
    },
    "CUST_007": {
        "selected_key": "7",
        "customer_reply": "",
        "no_answer": False,
    },
    "CUST_008": {
        "selected_key": None,
        "customer_reply": "",
        "no_answer": True,
    },
    "CUST_009": {
        "selected_key": "1",
        "customer_reply": "Geyser has a burning smell and sparks when switched on!",
        "no_answer": False,
    },
    "CUST_010": {
        "selected_key": "1",
        "customer_reply": "Fridge door gasket loose near Sector 14 Park, 4 PM to 6 PM works.",
        "no_answer": False,
    },
}


def run_simulated_call(
    db: Session,
    *,
    customer_id: str,
    visit_id: Optional[str] = None,
    selected_key: Optional[str] = None,
    customer_reply: Optional[str] = None,
    no_answer: bool = False,
    follow_up_reply: Optional[str] = None,
) -> Dict[str, Any]:
    turns = [follow_up_reply] if follow_up_reply else []
    return execute_agent_workflow(
        db,
        customer_id=customer_id,
        visit_id=visit_id,
        selected_key=selected_key,
        customer_reply=customer_reply,
        no_answer=no_answer,
        conversation_turns=turns,
        enable_interrupt=False,
    )


def run_calling_campaign(
    db: Session,
    *,
    visit_ids: Optional[List[str]] = None,
    scenario_overrides: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    tomorrow = get_tomorrow_date()
    query = (
        db.query(Visit, Customer)
        .join(Customer, Visit.customer_id == Customer.id)
        .filter(Visit.visit_date == tomorrow)
        .order_by(Visit.id.asc())
    )
    if visit_ids:
        query = query.filter(Visit.id.in_(visit_ids))

    rows = query.all()
    results: List[Dict[str, Any]] = []
    overrides = scenario_overrides or {}

    for visit, cust in rows:
        script = overrides.get(cust.id) or DEFAULT_CAMPAIGN_SCRIPTS.get(
            cust.id,
            {"selected_key": "1", "customer_reply": "Confirming tomorrow's visit.", "no_answer": False},
        )
        res = execute_agent_workflow(
            db,
            customer_id=cust.id,
            visit_id=visit.id,
            selected_key=script.get("selected_key"),
            customer_reply=script.get("customer_reply"),
            no_answer=bool(script.get("no_answer", False)),
            enable_interrupt=False,
        )
        results.append(
            {
                "visit_id": visit.id,
                "customer_id": cust.id,
                "customer_name": cust.name,
                "call_id": (res.get("call_response") or {}).get("call_id"),
                "selected_key": (res.get("call_response") or {}).get("selected_key"),
                "call_outcome": (res.get("call_response") or {}).get("call_outcome"),
                "decision": res.get("scheduling_decision"),
                "human_handoff": bool((res.get("scheduling_decision") or {}).get("human_handoff")),
                "agent_output": res.get("agent_output"),
                "execution_events": res.get("execution_events"),
            }
        )

    return {
        "total_processed": len(results),
        "results": results,
    }
