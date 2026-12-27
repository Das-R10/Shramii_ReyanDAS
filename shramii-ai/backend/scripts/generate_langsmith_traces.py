"""Reproducible generator for Trace 1 (Success) and Trace 2 (Controlled Failure) in LangSmith.

Runs both scenarios against isolated temporary database state so no production appointments are modified.
Never prints or logs secret API keys.
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
SUBMISSION_MD = BACKEND_DIR.parent / "submission" / "LANGSMITH_TRACES.md"
sys.path.insert(0, str(BACKEND_DIR))


def _wait_for_run(client, run_id: str, timeout_s: float = 25.0):
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        try:
            run = client.read_run(run_id)
            if run is not None and getattr(run, "end_time", None) is not None:
                return run
        except Exception as exc:
            last_err = exc
        time.sleep(1.5)
    raise RuntimeError(f"Run {run_id} not finalized in LangSmith within {timeout_s}s: {last_err}")


def main() -> int:
    from app.core.config import get_settings
    from app.core.observability import verify_langsmith_connection

    get_settings.cache_clear()
    settings = get_settings()
    print(f"LangSmith Tracing Enabled: {settings.effective_langsmith_tracing}")
    print(f"LangSmith Project: {settings.effective_langsmith_project}")
    print(f"LangSmith Endpoint: {settings.effective_langsmith_endpoint}")
    print(f"LangSmith Key Configured: {bool(settings.effective_langsmith_api_key)}")

    conn = verify_langsmith_connection()
    if not conn.get("ok"):
        print("\n[BLOCKED] Cannot connect to LangSmith API with the configured credentials.")
        print(f"Diagnostic: {conn.get('error')}")
        return 2

    from langsmith import Client
    client = Client(
        api_key=settings.effective_langsmith_api_key,
        api_url=settings.effective_langsmith_endpoint,
    )

    with tempfile.TemporaryDirectory(prefix="shramii_ls_trace_", ignore_cleanup_errors=True) as tmp_dir:
        tmp_path = Path(tmp_dir)
        os.environ["DATABASE_URL"] = f"sqlite:///{(tmp_path / 'trace_isolated.db').as_posix()}"
        os.environ["ALLOW_SQLITE_FALLBACK"] = "true"
        os.environ["MONGOMOCK_PERSIST_PATH"] = str(tmp_path / "mongo_trace.json")
        os.environ["ALLOW_MONGOMOCK_FALLBACK"] = "true"
        get_settings.cache_clear()
        settings = get_settings()

        from app.database.models import TechnicianSchedule, Visit
        from app.database.mongodb import init_mongodb
        from app.database.postgres import get_session_factory, init_db_engine
        from app.graph.workflow import execute_agent_workflow
        from app.services.scheduling import SchedulingServiceFailure
        from data.seed_data import seed_all_data

        init_db_engine(force_reinit=True)
        init_mongodb(force_reinit=True)

        db = get_session_factory()()
        try:
            seed_all_data(db, reset=True)
            # In this isolated trace DB, ensure TECH_01's 14:00-16:00 slot is open for Priya Sharma's 2 PM - 4 PM request
            sched_007 = db.query(TechnicianSchedule).filter(TechnicianSchedule.visit_id == "VISIT_007").first()
            if sched_007:
                sched_007.status = "RELEASED"
                sched_007.booking_lock_key = None
            visit_007 = db.query(Visit).filter(Visit.id == "VISIT_007").first()
            if visit_007:
                visit_007.technician_id = None
            db.commit()

            # TRACE 1: Successful Execution (Priya Sharma presses 1, washing machine issue, Near City Mall, 2 PM - 4 PM)
            print("\nRunning TRACE 1 (Successful Execution)...")
            trace1_res = execute_agent_workflow(
                db,
                customer_id="CUST_001",
                visit_id="VISIT_001",
                selected_key="1",
                customer_reply=(
                    "My washing machine is making a loud noise. "
                    "My house is near City Mall. I prefer 2 PM to 4 PM."
                ),
                thread_id="trace1_success_cust001",
            )
            trace1_id = trace1_res["langsmith"]["trace"]["trace_id"]
            print("Trace 1 Run ID:", trace1_id)
            print("Trace 1 Decision:", trace1_res["scheduling_decision"])

            # TRACE 2: Deliberate Controlled Failure Execution (isolated, no production impact)
            print("\nRunning TRACE 2 (Controlled Scheduling-Service Failure)...")
            trace2_id = None
            trace2_error = None
            try:
                execute_agent_workflow(
                    db,
                    customer_id="CUST_004",
                    visit_id="VISIT_004",
                    selected_key="1",
                    customer_reply=(
                        "My washing machine water drainage is blocked near Metro Pillar 12. "
                        "I prefer 12 PM to 2 PM."
                    ),
                    simulate_scheduling_failure=True,
                    thread_id="trace2_failure_cust004",
                )
            except SchedulingServiceFailure as exc:
                trace2_id = getattr(exc, "langsmith_trace_id", None)
                trace2_error = f"{type(exc).__name__}: {exc}"
                print("Trace 2 Run ID:", trace2_id)
                print("Captured expected failure:", trace2_error)
        finally:
            db.close()
            try:
                init_db_engine().dispose()
            except Exception:
                pass

    if not trace1_id or not trace2_id:
        raise RuntimeError(f"Missing trace IDs: trace1={trace1_id}, trace2={trace2_id}")

    print("\nFlushing LangSmith trace queue...")
    client.flush()
    time.sleep(2.0)

    run1 = _wait_for_run(client, trace1_id)
    run2 = _wait_for_run(client, trace2_id)

    # Verify child spans in both trace hierarchies
    children1 = list(client.list_runs(project_name=settings.effective_langsmith_project, trace_id=run1.trace_id))
    children2 = list(client.list_runs(project_name=settings.effective_langsmith_project, trace_id=run2.trace_id))

    print("\n--- Verified Trace 1 Hierarchy ---")
    for r in sorted(children1, key=lambda x: x.start_time):
        print(f"  {r.name} ({r.run_type}) -> status={r.status}")

    print("\n--- Verified Trace 2 Hierarchy ---")
    for r in sorted(children2, key=lambda x: x.start_time):
        err_note = f" error={r.error}" if r.error else ""
        print(f"  {r.name} ({r.run_type}) -> status={r.status}{err_note}")

    assert run1.status == "success", f"Expected Trace 1 success, got {run1.status}"
    assert run2.status == "error", f"Expected Trace 2 error, got {run2.status}"
    assert any(r.name == "technician_allocation" and r.status == "error" for r in children2), (
        "Expected failing technician_allocation node with status=error in Trace 2"
    )

    url1 = client.share_run(run1.id)
    url2 = client.share_run(run2.id)

    md = f"""# SHRAMII AI – LangSmith Traces

Project: `{settings.effective_langsmith_project}`

## 1. Successful Execution
- Scenario: Customer confirms repair visit (`CUST_001` / Priya Sharma — pressing `1`, washing machine loud noise, `Near City Mall`, preferred `2 PM–4 PM`).
- Agents: Calling, Detail Collection, Decision.
- Result: Technician `{trace1_res['scheduling_decision'].get('technician_id')}` successfully assigned for `{trace1_res['scheduling_decision'].get('slot')}`.
- Trace ID: `{run1.id}`
- Shareable URL: {url1}
- Verified Spans: {', '.join(f'`{r.name}` ({r.status})' for r in sorted(children1, key=lambda x: x.start_time))}

## 2. Failed Execution
- Scenario: Controlled scheduling-service failure (`simulate_scheduling_failure=True` on isolated test database).
- Failing component: Technician Allocation (`technician_allocation`).
- Exception: `{trace2_error}`
- Result: Execution failed and was recorded (`status={run2.status}`), with zero production appointments modified.
- Trace ID: `{run2.id}`
- Shareable URL: {url2}
- Verified Spans: {', '.join(f'`{r.name}` ({r.status})' for r in sorted(children2, key=lambda x: x.start_time))}
"""
    SUBMISSION_MD.parent.mkdir(parents=True, exist_ok=True)
    SUBMISSION_MD.write_text(md, encoding="utf-8")
    print(f"\nSaved {SUBMISSION_MD}")
    print(f"Trace 1 Shareable URL: {url1}")
    print(f"Trace 2 Shareable URL: {url2}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
