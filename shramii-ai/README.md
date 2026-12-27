# SHRAMII AI – Multi-Agent Voice AI Repair Scheduling System

A full-stack, production-quality demonstration of an AI-powered outbound customer calling and technician scheduling system for a home appliance repair service. Built with **FastAPI**, **LangGraph**, **LangChain**, **ChromaDB**, **PostgreSQL**, **MongoDB**, **LangSmith**, and **Next.js 15 + TypeScript + Tailwind CSS + Recharts**.

> **Simulation Notice**: Uses fictional mock customer data exclusively. Never places real phone calls. Works out-of-the-box in **DEMO MODE** without paid API keys, while supporting any OpenAI-compatible LLM and LangSmith when configured.

---

## 1. Architecture & Technology Stack

- **Multi-Agent Orchestration**: Genuine `langgraph.graph.StateGraph` with conditional routing, `MemorySaver` checkpointing, and `interrupt()` / `Command(resume=...)` human handoff.
  - **Agent 1 (`calling_agent.py`)**: Simulates outbound IVR + voice call, handles keys `1`/`2`/`3`/invalid key, `NO_ANSWER`, and `DO_NOT_CALL` suppression.
  - **Agent 2 (`detail_agent.py`)**: Extracts structured repair JSON from Hindi, English, and Hinglish across single or multiple turns using Pydantic + LangChain structured output (with deterministic rule-based fallback).
  - **Agent 3 (`decision_agent.py`)**: Assigns qualified technicians, resolves conflicts with alternative slots, reallocates cancelled slots to the waiting list, and escalates urgent/ambiguous/RAG-miss cases.
- **RAG (`app/rag/`)**: ChromaDB vector store + LangChain `RecursiveCharacterTextSplitter` over FAQ and illustrative demo price documents with strict anti-hallucination refusal.
- **Frontend (`frontend/`)**: Focused 4-section SaaS product (`Dashboard`, `Calling Campaign` with browser live voice TTS/STT simulation, unified `Appointments` with 3 tabs for Appointments/Technician Schedule/Waiting List, and `Human Review`), plus a compact `Developer Demo` section for running the 8 test cases and ChromaDB RAG tester.

See [docs/architecture.md](docs/architecture.md), [docs/integration-design.md](docs/integration-design.md), [docs/workflow.md](docs/workflow.md), and [docs/demo-script.md](docs/demo-script.md).

---

## 2. Why PostgreSQL + MongoDB?

| Store | Collections / Tables | Rationale |
|---|---|---|
| **PostgreSQL** | `customers`, `technicians`, `visits`, `waiting_list`, `call_responses`, `technician_schedules`, `do_not_call`, `human_handoffs` | Relational operational data needs **ACID transactions**, foreign keys, check constraints, row locking (`SELECT ... FOR UPDATE`), and a unique `booking_lock_key` constraint (`uq_technician_active_slot`) so the same technician slot can **never** be booked twice. |
| **MongoDB** | `call_transcripts`, `extracted_customer_details`, `agent_decision_logs` | Conversation transcripts, multilingual extracted JSON payloads, LangGraph step traces, and RAG evidence vary across call turns and benefit from flexible document storage and fast JSON querying without schema migrations. |

### SQL Query: Tomorrow's Schedule Grouped by Technician

```sql
SELECT
    t.id AS technician_id,
    t.name AS technician_name,
    t.max_daily_workload,
    ts.schedule_date,
    ts.slot_start,
    ts.slot_end,
    ts.status AS schedule_status,
    v.id AS visit_id,
    v.appliance_type,
    v.problem_description,
    v.status AS visit_status,
    v.urgency,
    c.id AS customer_id,
    c.name AS customer_name,
    c.landmark AS customer_landmark
FROM technicians t
LEFT JOIN technician_schedules ts
    ON t.id = ts.technician_id
    AND ts.schedule_date = CURRENT_DATE + INTERVAL '1 day'
    AND ts.status = 'BOOKED'
LEFT JOIN visits v ON ts.visit_id = v.id
LEFT JOIN customers c ON v.customer_id = c.id
ORDER BY t.id ASC, ts.slot_start ASC;
```

### MongoDB Sample Document & Human-Handoff Query

**Sample Document (`agent_decision_logs`):**

```json
{
  "customer_id": "CUST_007",
  "call_id": "CALL_7A9F12B3C4",
  "transcript": [
    {"speaker": "agent", "text": "Hello! This is Shramii Home Appliance Repair..."},
    {"speaker": "customer", "text": "[Pressed 1] There is a strong burning smell coming from my microwave near MG Road."}
  ],
  "extracted_json": {
    "appliance_type": "microwave",
    "problem_description": "There is a strong burning smell coming from my microwave near MG Road",
    "address_landmark": "Near MG Road",
    "preferred_time_slot": null,
    "language": "en",
    "urgency": "urgent",
    "confidence": 0.72,
    "missing_fields": ["preferred_time_slot"],
    "requires_human": true
  },
  "agent_decisions": {
    "customer_id": "CUST_007",
    "decision": "URGENT_ESCALATION",
    "technician_id": null,
    "slot": null,
    "reason": "URGENT hazard detected (burning smell). Normal scheduling halted; escalated immediately to human safety operator.",
    "human_handoff": true
  },
  "execution_timestamps": {
    "started_at": "2026-12-27T03:50:00+00:00",
    "completed_at": "2026-12-27T03:50:01+00:00",
    "saved_at": "2026-12-27T03:50:01+00:00"
  },
  "escalation_reason": "URGENT appliance safety hazard reported (burning smell).",
  "human_handoff": true
}
```

**MongoDB Query for All Cases Sent to a Human Operator:**

```javascript
db.agent_decision_logs.find({
  $or: [
    { human_handoff: true },
    { escalation_reason: { $ne: null } }
  ]
}).sort({ "execution_timestamps.saved_at": -1 });
```

---

## 3. Setup & Running Instructions

### Option A: With Docker Compose (Recommended for PostgreSQL + MongoDB)

```bash
cd shramii-ai
cp .env.example .env
docker compose up -d
```

### Option B: Local Demo Mode (No Docker Required)

If PostgreSQL or MongoDB are not running locally, the backend automatically uses local SQLite + file-backed `mongomock` when `ALLOW_SQLITE_FALLBACK=true` and `ALLOW_MONGOMOCK_FALLBACK=true` (configured in `.env.example`).

### Backend Setup & Migrations

```bash
cd shramii-ai/backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup

```bash
cd shramii-ai/frontend
npm install
npm run dev
```

Open `http://localhost:3000` (API docs at `http://localhost:8000/docs`).

---

## 4. Running Tests & Deliverables

```bash
cd shramii-ai/backend
pytest -v
```

- **8 Evaluation Test Cases**: Available via `pytest`, `POST /api/tests/run`, the compact **Developer Demo** UI (`/developer-demo`), and [submission/TEST_RESULTS.md](submission/TEST_RESULTS.md).
- **Fine-Tuning JSONL Samples (10 examples)**: [backend/data/training_examples.jsonl](backend/data/training_examples.jsonl).
- **LangSmith Traces (Verified in `shramii-voice-ai`)**:
  - **Successful Execution**: https://smith.langchain.com/public/540d7677-a496-47c7-bb3c-ded40da293ea/r — `CUST_001` (Priya Sharma) confirms by pressing `1`, provides washing machine noise issue near City Mall for `2 PM–4 PM`, Detail Agent extracts structured JSON, Decision Agent assigns `TECH_01` (`14:00-16:00`), and the workflow persists cleanly.
  - **Controlled Failed Execution**: https://smith.langchain.com/public/df0b4963-9196-49f4-bfd8-13e5bce44bae/r — Isolated observability test (`simulate_scheduling_failure=True` on temporary DB) raising `SchedulingServiceFailure` inside `technician_allocation`, preserving error status and traceback in LangSmith without modifying any production appointment.
  - Full trace details and span hierarchies: [submission/LANGSMITH_TRACES.md](submission/LANGSMITH_TRACES.md) and [docs/workflow.md](docs/workflow.md).
