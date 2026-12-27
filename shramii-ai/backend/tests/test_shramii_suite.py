"""Comprehensive unit and integration test suite for SHRAMII AI."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents.detail_agent import run_detail_collection_agent
from app.database.mongodb import get_human_handoff_mongo_logs, get_sample_mongo_document, init_mongodb
from app.database.postgres import get_session_factory, init_db_engine
from app.database.repositories import get_tomorrow_date, get_tomorrow_schedule_grouped_by_technician
from app.graph.workflow import execute_agent_workflow, resume_interrupted_workflow
from app.main import app
from app.rag.retriever import answer_with_rag
from app.services.scheduling import DoubleBookingError, book_technician_slot, release_visit_slot_and_fill_waitlist
from app.services.test_runner import run_all_test_cases
from data.seed_data import seed_all_data


@pytest.fixture(autouse=True)
def reset_clean_state():
    init_db_engine()
    init_mongodb()
    db = get_session_factory()()
    try:
        seed_all_data(db, reset=True)
    finally:
        db.close()


def test_eight_required_cases():
    db = get_session_factory()()
    try:
        summary = run_all_test_cases(db)
        assert summary["total"] == 8
        assert summary["failed"] == 0, f"Failed cases: {[r for r in summary['results'] if not r['passed']]}"
        assert summary["passed"] == 8
    finally:
        db.close()


def test_english_and_hindi_extraction_plus_multiturn():
    en_out = run_detail_collection_agent(
        conversation_turns=[
            "My washing machine is making a loud noise. My house is near City Mall. I prefer 2 PM to 4 PM."
        ],
        selected_key="1",
    )["extracted"]
    assert en_out["appliance_type"] == "washing_machine"
    assert en_out["address_landmark"] == "Near City Mall"
    assert en_out["preferred_time_slot"] == {"start": "14:00", "end": "16:00"}
    assert en_out["language"] == "en"
    assert en_out["missing_fields"] == []
    assert en_out["requires_human"] is False

    hi_out = run_detail_collection_agent(
        conversation_turns=[
            "Mera fridge thanda nahi kar raha hai. Mera ghar railway station ke paas hai. Mujhe dopahar 12 se 2 baje ka slot chahiye."
        ],
        selected_key="1",
    )["extracted"]
    assert hi_out["appliance_type"] == "refrigerator"
    assert "railway station" in (hi_out["address_landmark"] or "").lower()
    assert hi_out["preferred_time_slot"] == {"start": "12:00", "end": "14:00"}
    assert hi_out["language"] == "hi"
    assert hi_out["missing_fields"] == []

    # Partial multi-turn: turn 1 lacks time & landmark -> must NOT invent them
    turn1 = run_detail_collection_agent(
        conversation_turns=["My AC is not cooling"],
        selected_key="3",
    )["extracted"]
    assert turn1["address_landmark"] is None
    assert turn1["preferred_time_slot"] is None
    assert "address_landmark" in turn1["missing_fields"]
    assert "preferred_time_slot" in turn1["missing_fields"]

    # Turn 2 supplies missing info
    turn2 = run_detail_collection_agent(
        conversation_turns=["My AC is not cooling", "Near Phoenix Mall, 4 PM to 6 PM"],
        selected_key="3",
    )["extracted"]
    assert turn2["address_landmark"] == "Near Phoenix Mall"
    assert turn2["preferred_time_slot"] == {"start": "16:00", "end": "18:00"}
    assert turn2["missing_fields"] == []


def test_double_booking_prevention():
    db = get_session_factory()()
    try:
        tomorrow = get_tomorrow_date()
        # TECH_02 is already booked for VISIT_002 at 10:00-12:00
        with pytest.raises(DoubleBookingError):
            book_technician_slot(
                db,
                technician_id="TECH_02",
                visit_id="VISIT_004",
                target_date=tomorrow,
                slot_start="10:00",
                slot_end="12:00",
            )
    finally:
        db.close()


def test_cancellation_releases_slot_and_allocates_waiting_list():
    db = get_session_factory()()
    try:
        # Cancel VISIT_001 (TECH_01, washing_machine, 10:00-12:00, Near City Mall)
        # WAIT_001 (Neha Kapoor) wants washing_machine, Near City Mall, 10:00-12:00, priority 1
        res = release_visit_slot_and_fill_waitlist(db, visit_id="VISIT_001")
        assert res["released"] is True
        alloc = res["waiting_list_allocation"]
        assert alloc is not None
        assert alloc["waiting_list_id"] == "WAIT_001"
        assert alloc["technician_id"] == "TECH_01"
        assert alloc["slot"] == "10:00-12:00"
    finally:
        db.close()


def test_rag_faq_grounded_and_unknown_cost_escalation():
    faq_res = answer_with_rag("Which appliances do we repair?")
    assert faq_res["answer_found"] is True
    assert faq_res["requires_human"] is False
    assert "washing machine" in faq_res["answer"].lower()

    miss_res = answer_with_rag("How much will the repair cost?")
    assert miss_res["answer_found"] is False
    assert miss_res["requires_human"] is True


def test_langgraph_interrupt_and_resume_handoff():
    db = get_session_factory()()
    try:
        paused = execute_agent_workflow(
            db,
            customer_id="CUST_007",
            visit_id="VISIT_007",
            selected_key="1",
            customer_reply="There is smoke and burning smell from my microwave.",
            enable_interrupt=True,
            thread_id="test_interrupt_thread_001",
        )
        assert paused["interrupted"] is True
        assert "human_handoff_node" in paused["next_nodes"]

        resumed = resume_interrupted_workflow(
            "test_interrupt_thread_001",
            {"action": "RESOLVE", "operator_notes": "Customer advised to unplug microwave."},
        )
        assert resumed["resumed"] is True
        assert resumed["execution_status"] == "COMPLETED"
    finally:
        db.close()


def test_sql_schedule_and_mongodb_queries():
    db = get_session_factory()()
    try:
        sched = get_tomorrow_schedule_grouped_by_technician(db)
        assert len(sched["technicians"]) == 3
        total_assigned = sum(t["current_workload"] for t in sched["technicians"])
        assert total_assigned == 10

        # Trigger one human handoff and verify MongoDB query retrieves it
        execute_agent_workflow(
            db,
            customer_id="CUST_007",
            visit_id="VISIT_007",
            selected_key="1",
            customer_reply="Burning smell from appliance!",
        )
        sample_doc = get_sample_mongo_document()
        assert sample_doc is not None
        handoff_logs = get_human_handoff_mongo_logs()
        assert len(handoff_logs) >= 1
        assert any(doc.get("human_handoff") is True for doc in handoff_logs)
    finally:
        db.close()


def test_fastapi_endpoints():
    with TestClient(app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_over = client.get("/api/overview")
        assert r_over.status_code == 200
        assert r_over.json()["kpis"]["total_appointments"] == 10
        assert r_over.json()["kpis"]["total_technicians"] == 3
        assert r_over.json()["kpis"]["waiting_list_customers"] == 4

        r_db = client.post("/api/technicians/test-double-booking")
        assert r_db.status_code == 200
        assert r_db.json()["double_booking_prevented"] is True

        r_tests = client.post("/api/tests/run")
        assert r_tests.status_code == 200
        assert r_tests.json()["passed"] == 8
        assert r_tests.json()["failed"] == 0
