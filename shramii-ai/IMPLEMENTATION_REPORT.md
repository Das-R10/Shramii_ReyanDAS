# SHRAMII AI – Implementation Report

## 1. Features Completed

- **Three-Agent LangGraph Workflow (`backend/app/graph/`)**:
  - Genuine compiled `langgraph.graph.StateGraph` (`AgentGraphState`) with conditional edges, `MemorySaver` checkpointing, and `interrupt()` / `Command(resume=...)` human handoff support.
  - **Calling Agent (`calling_agent.py`)**: Exact greeting, keypad handling (`1`, `2`, `3`, invalid key), `NO_ANSWER` retry tracking, and `DO_NOT_CALL` suppression.
  - **Detail Collection Agent (`detail_agent.py`)**: Multilingual Hindi/English/Hinglish extraction via Pydantic `ExtractedRepairDetails` (`with_structured_output` when `OPENAI_API_KEY` is configured + deterministic demo fallback), multi-turn partial follow-ups, vague time detection, contradiction detection, and urgent safety hazard detection.
  - **Decision & Scheduling Agent (`decision_agent.py`)**: Technician skill/area/workload matching, slot-conflict alternative suggestions, waiting-list auto-allocation on cancellations, and human handoff escalations.
- **Database Layer (`backend/app/database/`, `backend/alembic/`)**:
  - 8 SQLAlchemy ORM models + Alembic migration (`0001_initial_schema.py`): `customers`, `technicians`, `visits`, `waiting_list`, `call_responses`, `technician_schedules`, `do_not_call`, `human_handoffs`.
  - Double-booking prevention via atomic transactions (`SELECT ... FOR UPDATE` on PostgreSQL / `BEGIN IMMEDIATE` on SQLite) + unique `booking_lock_key` constraint (`uq_technician_active_slot`).
  - SQL query (`TOMORROW_SCHEDULE_SQL`) returning tomorrow's schedule grouped by technician.
  - MongoDB collections (`call_transcripts`, `extracted_customer_details`, `agent_decision_logs`) with human-handoff query (`get_human_handoff_mongo_logs`).
- **ChromaDB + LangChain RAG (`backend/app/rag/`)**:
  - Chunked FAQ (`shramii_faq.md`) and illustrative demo price list (`price_list.md`) stored in ChromaDB.
  - Grounded responses with explicit refusal & human handoff when pricing/policy details are unavailable (e.g., *"How much will the repair cost?"*).
- **Evaluation Suite & Fine-Tuning Data**:
  - Reproducible 8-case test runner (`backend/app/services/test_runner.py` + `POST /api/tests/run`) and `pytest` unit/integration suite (`backend/tests/test_shramii_suite.py`).
  - 10 Hindi/English structured extraction examples in `backend/data/training_examples.jsonl`.
- **Next.js 15 Frontend (`frontend/`)**:
  - Simplified 4-section product UI (`Dashboard`, `Calling Campaign` with browser Web Speech TTS/STT live voice simulation, unified `Appointments` with 3 tabs for Appointments/Technician Schedule/Waiting List, and `Human Review`), plus a compact `Developer Demo` section (`/developer-demo`) housing the 8 test scenarios and ChromaDB RAG tester.
- **Documentation (`docs/`, `README.md`)**:
  - Architecture & LangGraph diagrams (`docs/architecture.md`), Integration Design (`docs/integration-design.md`), LangSmith trace guide (`docs/workflow.md`), and 3-minute demo storyboard (`docs/demo-script.md`).

---

## 2. Architecture Summary

1. **Calling Agent** initiates simulated confirmation calls and classifies keypad/voice intent (`CONFIRM`, `CANCEL`, `RESCHEDULE`, `NO_ANSWER`, `INVALID_KEY`, `DO_NOT_CALL`).
2. **Detail Collection Agent** parses Hindi/English responses into validated Pydantic JSON without inventing missing landmarks or slots.
3. **RAG Handler** answers grounded FAQ/pricing queries from ChromaDB or escalates missing answers to human operators.
4. **Decision & Scheduling Agent** executes conflict-free slot allocation in SQL or releases cancelled slots to compatible waiting-list customers.
5. **Persistence Node** writes operational state to SQL and full conversation/trace bundles to MongoDB.

---

## 3. Observed Test & Verification Results

- **Backend `pytest -v`** (`backend/tests/test_shramii_suite.py`):
  - `8 passed` (`test_eight_required_cases`, `test_english_and_hindi_extraction_plus_multiturn`, `test_double_booking_prevention`, `test_cancellation_releases_slot_and_allocates_waiting_list`, `test_rag_faq_grounded_and_unknown_cost_escalation`, `test_langgraph_interrupt_and_resume_handoff`, `test_sql_schedule_and_mongodb_queries`, `test_fastapi_endpoints`).
- **Live FastAPI + Next.js End-to-End Verification**:
  - `/api/tests/run`: `8 / 8 PASS`, `0 FAIL` (Cases 1–8 verified through real LangGraph execution).
  - `/api/technicians/test-double-booking`: `double_booking_prevented: true`.
  - `/api/rag/query`: Grounded FAQ answered (`answer_found: true`); unknown repair cost escalated (`answer_found: false`, `requires_human: true`).
  - `/api/calls/campaign`: Processed 10 visits sequentially.
  - Frontend `next build`: Compiled and generated all 5 product routes (`/`, `/campaigns`, `/appointments`, `/handoffs`, `/developer-demo`) cleanly.
  - Live Next.js HTTP check: All 5 routes returned `HTTP 200`.
- **LangSmith Observability (`shramii-voice-ai`)**:
  - **Successful Execution Trace** (`01a2b5f4-06b9-766c-b66d-4d01747dff36`): https://smith.langchain.com/public/540d7677-a496-47c7-bb3c-ded40da293ea/r — Full end-to-end confirmation (`CUST_001` pressing `1`, washing machine issue near City Mall, `2 PM–4 PM` -> `TECH_01` assigned and persisted).
  - **Controlled Failed Execution Trace** (`01a2b5f4-071d-719b-a3c4-fa1bd8ff7e9d`): https://smith.langchain.com/public/df0b4963-9196-49f4-bfd8-13e5bce44bae/r — Isolated observability run (`simulate_scheduling_failure=True`) recording `SchedulingServiceFailure` at `technician_allocation` without modifying production appointments.

---

## 4. Known Limitations & Local Environment Notes

- **Database Services in Local Verification**: Docker, PostgreSQL, and MongoDB server binaries were not installed on the verification host machine. Accordingly, runtime verification ran against the built-in `sqlite_fallback` (with identical SQLAlchemy schema, Alembic migrations, and unique `booking_lock_key` constraints) and `mongomock_fallback` JSON-backed store. Full PostgreSQL 16 + MongoDB 7 `docker-compose.yml` configuration is included for containerized deployment.
- **LLM Mode**: `OPENAI_API_KEY` was left unset during local verification, so the Detail Collection Agent and RAG ran in deterministic `DEMO_MODE` fallback (fully supporting Hindi/English extraction and grounded KB answers).
- **LangSmith Tracing**: Configured and verified live against project `shramii-voice-ai` (`https://api.smith.langchain.com`), with both success and controlled failure traces recorded in [submission/LANGSMITH_TRACES.md](submission/LANGSMITH_TRACES.md).

---

## 5. Commands to Run the Project

```bash
# 1. Optional: Start PostgreSQL & MongoDB via Docker Compose
cd shramii-ai
cp .env.example .env
docker compose up -d

# 2. Backend (Migrations + API Server)
cd shramii-ai/backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend (in a second terminal)
cd shramii-ai/frontend
npm run dev
```

### External Configuration Needed for Cloud LLM
- Set `OPENAI_API_KEY` (and optional `OPENAI_BASE_URL` / `OPENAI_MODEL`) in `.env` to enable live OpenAI-compatible structured output and embeddings.
- LangSmith tracing (`LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT=shramii-voice-ai`) is already configured via `.env` (excluded from Git).
