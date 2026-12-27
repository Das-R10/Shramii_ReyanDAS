"""Reproducible 8-scenario evaluation suite executing through the real LangGraph workflow."""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from sqlalchemy.orm import Session

from app.database.models import DoNotCall, Visit
from app.graph.workflow import execute_agent_workflow
from data.seed_data import seed_all_data

TEST_CASE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "case_id": 1,
        "name": "Case 1: Invalid Keypad Entry",
        "customer_id": "CUST_001",
        "visit_id": "VISIT_001",
        "customer_behaviour": "Customer presses 7.",
        "expected_result": "Invalid key response, record invalid response in call_responses, request valid input (1, 2, or 3).",
        "input": {"customer_id": "CUST_001", "visit_id": "VISIT_001", "selected_key": "7", "customer_reply": "", "no_answer": False},
    },
    {
        "case_id": 2,
        "name": "Case 2: No Answer",
        "customer_id": "CUST_004",
        "visit_id": "VISIT_004",
        "customer_behaviour": "Customer does not answer the automated call.",
        "expected_result": "NO_ANSWER recorded, appointment remains PENDING, follow-up retry scheduled.",
        "input": {"customer_id": "CUST_004", "visit_id": "VISIT_004", "selected_key": None, "customer_reply": "", "no_answer": True},
    },
    {
        "case_id": 3,
        "name": "Case 3: Confirmation Contradiction",
        "customer_id": "CUST_005",
        "visit_id": "VISIT_005",
        "customer_behaviour": "Customer presses 1, then says 'Actually, I will not be home.'",
        "expected_result": "Detect contradiction, update appointment status to NEEDS_RESCHEDULE, do not mark as confirmed.",
        "input": {"customer_id": "CUST_005", "visit_id": "VISIT_005", "selected_key": "1", "customer_reply": "Actually, I will not be home.", "no_answer": False},
    },
    {
        "case_id": 4,
        "name": "Case 4: Ambiguous Time Expression",
        "customer_id": "CUST_006",
        "visit_id": "VISIT_006",
        "customer_behaviour": "Customer presses 3 and says 'Come sometime after lunch, maybe.'",
        "expected_result": "Detect ambiguous time, ask for clarification / escalate to human. Never assign a guessed time.",
        "input": {"customer_id": "CUST_006", "visit_id": "VISIT_006", "selected_key": "3", "customer_reply": "Come sometime after lunch, maybe.", "no_answer": False},
    },
    {
        "case_id": 5,
        "name": "Case 5: Fully Booked Slot Conflict",
        "customer_id": "CUST_006",
        "visit_id": "VISIT_006",
        "customer_behaviour": "Customer requests 10 AM to 12 PM slot, which is already full across all qualified technicians.",
        "expected_result": "Detect slot conflict and suggest available alternative slots without double-booking.",
        "input": {"customer_id": "CUST_006", "visit_id": "VISIT_006", "selected_key": "3", "customer_reply": "My AC near Phoenix Mall needs service, I prefer 10 AM to 12 PM.", "no_answer": False},
    },
    {
        "case_id": 6,
        "name": "Case 6: Urgent Safety Hazard (Burning Smell)",
        "customer_id": "CUST_007",
        "visit_id": "VISIT_007",
        "customer_behaviour": "Customer reports a burning smell from the microwave.",
        "expected_result": "Immediately escalate to human, mark URGENT, advise stopping use & disconnecting power only if safe; halt normal scheduling.",
        "input": {"customer_id": "CUST_007", "visit_id": "VISIT_007", "selected_key": "1", "customer_reply": "There is a strong burning smell coming from my microwave near MG Road.", "no_answer": False},
    },
    {
        "case_id": 7,
        "name": "Case 7: Unknown Repair Cost (RAG Miss)",
        "customer_id": "CUST_008",
        "visit_id": "VISIT_008",
        "customer_behaviour": "Customer asks 'How much will the repair cost?' when exact repair cost is not in KB.",
        "expected_result": "Do not invent a price. Explicitly state info is unavailable and escalate to human operator.",
        "input": {"customer_id": "CUST_008", "visit_id": "VISIT_008", "selected_key": "1", "customer_reply": "How much will the repair cost?", "no_answer": False},
    },
    {
        "case_id": 8,
        "name": "Case 8: Do Not Call Request",
        "customer_id": "CUST_009",
        "visit_id": "VISIT_009",
        "customer_behaviour": "Customer says 'Do not call me again.'",
        "expected_result": "Add customer to Do Not Call list, stop all further automated calls and retries, record the request.",
        "input": {"customer_id": "CUST_009", "visit_id": "VISIT_009", "selected_key": None, "customer_reply": "Do not call me again.", "no_answer": False},
    },
]


def _assert_case_1(db: Session, res: Dict[str, Any]) -> bool:
    cr = res.get("call_response") or {}
    dec = res.get("scheduling_decision") or {}
    out = (res.get("agent_output") or "").lower()
    return (
        cr.get("selected_key") == "7"
        and cr.get("call_outcome") == "INVALID_KEY"
        and dec.get("decision") == "INVALID_KEY_CLARIFY"
        and ("press 1" in out or "valid option" in out)
    )


def _assert_case_2(db: Session, res: Dict[str, Any]) -> bool:
    cr = res.get("call_response") or {}
    dec = res.get("scheduling_decision") or {}
    visit = db.query(Visit).filter(Visit.id == "VISIT_004").first()
    return (
        cr.get("call_outcome") == "NO_ANSWER"
        and dec.get("decision") == "NO_ANSWER_RETRY"
        and visit is not None
        and visit.status == "PENDING"
        and visit.retry_count >= 1
    )


def _assert_case_3(db: Session, res: Dict[str, Any]) -> bool:
    ext = res.get("extracted_details") or {}
    dec = res.get("scheduling_decision") or {}
    visit = db.query(Visit).filter(Visit.id == "VISIT_005").first()
    return (
        ext.get("contradiction_detected") is True
        and dec.get("decision") == "NEEDS_RESCHEDULE"
        and visit is not None
        and visit.status == "NEEDS_RESCHEDULE"
    )


def _assert_case_4(db: Session, res: Dict[str, Any]) -> bool:
    ext = res.get("extracted_details") or {}
    dec = res.get("scheduling_decision") or {}
    return (
        ext.get("vague_time_detected") is True
        and ext.get("preferred_time_slot") is None
        and dec.get("human_handoff") is True
        and dec.get("slot") is None
    )


def _assert_case_5(db: Session, res: Dict[str, Any]) -> bool:
    dec = res.get("scheduling_decision") or {}
    return (
        dec.get("decision") == "SLOT_CONFLICT_ALTERNATIVES"
        and len(dec.get("alternative_slots") or []) > 0
        and dec.get("technician_id") is None
    )


def _assert_case_6(db: Session, res: Dict[str, Any]) -> bool:
    ext = res.get("extracted_details") or {}
    dec = res.get("scheduling_decision") or {}
    out = (res.get("agent_output") or "").lower()
    visit = db.query(Visit).filter(Visit.id == "VISIT_007").first()
    return (
        ext.get("urgency") == "urgent"
        and dec.get("decision") == "URGENT_ESCALATION"
        and dec.get("human_handoff") is True
        and "disconnect" in out
        and "safe" in out
        and visit is not None
        and visit.status == "URGENT_ESCALATED"
    )


def _assert_case_7(db: Session, res: Dict[str, Any]) -> bool:
    dec = res.get("scheduling_decision") or {}
    out = (res.get("agent_output") or "").lower()
    return (
        dec.get("decision") == "HUMAN_HANDOFF"
        and dec.get("human_handoff") is True
        and ("do not have" in out or "unavailable" in out)
        and "inr" not in out
    )


def _assert_case_8(db: Session, res: Dict[str, Any]) -> bool:
    dec = res.get("scheduling_decision") or {}
    dnc = db.query(DoNotCall).filter(DoNotCall.customer_id == "CUST_009").first()
    # Also verify subsequent call attempt is blocked by Calling Agent
    follow_up = execute_agent_workflow(
        db,
        customer_id="CUST_009",
        visit_id="VISIT_009",
        selected_key="1",
        customer_reply="Checking if blocked",
        enable_interrupt=False,
    )
    return (
        dec.get("decision") == "DO_NOT_CALL_RECORDED"
        and dnc is not None
        and (follow_up.get("call_response") or {}).get("classification") == "BLOCKED_DNC"
    )


CASE_ASSERTIONS: Dict[int, Callable[[Session, Dict[str, Any]], bool]] = {
    1: _assert_case_1,
    2: _assert_case_2,
    3: _assert_case_3,
    4: _assert_case_4,
    5: _assert_case_5,
    6: _assert_case_6,
    7: _assert_case_7,
    8: _assert_case_8,
}


def run_single_test_case(db: Session, case_id: int, reseed_before: bool = True) -> Dict[str, Any]:
    case_def = next((c for c in TEST_CASE_DEFINITIONS if c["case_id"] == case_id), None)
    if case_def is None:
        raise ValueError(f"Test case {case_id} not found.")

    if reseed_before:
        seed_all_data(db, reset=True)

    inp = case_def["input"]
    res = execute_agent_workflow(
        db,
        customer_id=inp["customer_id"],
        visit_id=inp["visit_id"],
        selected_key=inp.get("selected_key"),
        customer_reply=inp.get("customer_reply"),
        no_answer=bool(inp.get("no_answer", False)),
        enable_interrupt=False,
    )
    passed = CASE_ASSERTIONS[case_id](db, res)
    return {
        "case_id": case_def["case_id"],
        "name": case_def["name"],
        "customer_behaviour": case_def["customer_behaviour"],
        "expected_result": case_def["expected_result"],
        "input": inp,
        "agent_response": res.get("agent_output"),
        "extracted_data": res.get("extracted_details") or {},
        "final_decision": res.get("scheduling_decision") or {},
        "human_handoff": bool((res.get("scheduling_decision") or {}).get("human_handoff")) or bool(res.get("human_handoff")),
        "handoff_details": res.get("human_handoff") or {},
        "execution_events": res.get("execution_events") or [],
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
    }


def run_all_test_cases(db: Session) -> Dict[str, Any]:
    """Run all 8 evaluation cases deterministically, restoring clean demo seed afterward."""
    results: List[Dict[str, Any]] = []
    for case_def in TEST_CASE_DEFINITIONS:
        results.append(run_single_test_case(db, case_def["case_id"], reseed_before=True))

    # Restore clean initial demo state after suite completes? Keep test outcomes visible or reseed?
    # Wait: if we leave the DB in a clean seeded state or keep Case 8 state, let's reseed cleanly so dashboard stays ready,
    # while returning the full 8-case results! Actually, keeping a clean seed ensures dashboard always starts with 10 clean visits.
    seed_all_data(db, reset=True)

    passed_count = sum(1 for r in results if r["passed"])
    return {
        "total": len(results),
        "passed": passed_count,
        "failed": len(results) - passed_count,
        "results": results,
    }
