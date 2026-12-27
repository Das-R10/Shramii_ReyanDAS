# SHRAMII AI – Assignment Submission Overview

## 1. Project Description

**SHRAMII AI** is a multi-agent Voice AI customer calling and home-appliance repair scheduling system built for the AI/ML Intern Assignment. It automates tomorrow's appointment confirmations, extracts structured repair information from Hindi and English responses, allocates qualified technicians without double-booking, fills cancelled slots from a waiting list, answers grounded FAQ/pricing queries via ChromaDB RAG, and escalates urgent or ambiguous cases to human operators.

> **Simulation Notice**: Uses fictional mock customer data exclusively (`CUST_001`–`CUST_014`). Outbound calls run in simulated `DEMO MODE` (including browser Web Speech TTS/STT live voice simulation); no real phone calls are placed.

---

## 2. Technology Stack

- **Backend**: Python 3.11, FastAPI, LangGraph (`StateGraph` + `MemorySaver` + `interrupt`/`Command(resume=...)`), LangChain, Pydantic v2, SQLAlchemy 2.0, Alembic, ChromaDB
- **Databases**: PostgreSQL (8 transactional tables with atomic slot locks; local SQLite fallback when Docker/Postgres is unavailable) + MongoDB (`call_transcripts`, `extracted_customer_details`, `agent_decision_logs`; `mongomock` JSON-backed fallback locally)
- **Observability**: LangSmith (`shramii-voice-ai` project)
- **Frontend**: Next.js 15, TypeScript, Tailwind CSS, Lucide Icons, Browser Web Speech API (`speechSynthesis` + `SpeechRecognition`) + Web Audio DTMF/ringtones
- **Testing**: `pytest` unit/integration suite + 8-scenario end-to-end LangGraph evaluation runner

---

## 3. Architecture Overview

1. **Calling Agent** ([calling_agent.py](../backend/app/agents/calling_agent.py)): Greets customer (`Press 1 to confirm, 2 to cancel, or 3 to reschedule`), classifies keypad/spoken intent, records `NO_ANSWER` retries, and enforces `do_not_call`.
2. **Detail Collection Agent** ([detail_agent.py](../backend/app/agents/detail_agent.py)): Parses Hindi/English/Hinglish multi-turn replies into validated Pydantic JSON (`ExtractedRepairDetails`), flags urgent hazards (burning smell, smoke, sparks, shock, gas leak), detects contradictions and vague time expressions without guessing missing slots/landmarks.
3. **RAG Handler** ([knowledge_base.py](../backend/app/rag/knowledge_base.py), [retriever.py](../backend/app/rag/retriever.py)): Retrieves FAQ and illustrative demo price chunks from ChromaDB; refuses to invent missing repair costs and escalates to a human operator.
4. **Decision & Scheduling Agent** ([decision_agent.py](../backend/app/agents/decision_agent.py), [scheduling.py](../backend/app/services/scheduling.py)): Assigns skill-matched technicians with PostgreSQL `FOR UPDATE` + unique `booking_lock_key` double-booking prevention, suggests alternatives on full slots, and reallocates cancelled slots to compatible waiting-list customers.

---

## 4. Demo Video

- **SHRAMII AI — 3-Minute Product Demonstration**: [INSERT VIDEO URL]
- Local rendered asset: [SHRAMII_AI_Demo.mp4](SHRAMII_AI_Demo.mp4) (`1920x1080`, 30 FPS, `180s`) | Thumbnail: [SHRAMII_AI_Demo_Thumbnail.png](SHRAMII_AI_Demo_Thumbnail.png) | Script: [SHRAMII_AI_Voiceover_Script.txt](SHRAMII_AI_Voiceover_Script.txt)

---

## 5. LangSmith Observability Traces

Both traces were executed and verified in LangSmith project **`shramii-voice-ai`** (see [LANGSMITH_TRACES.md](LANGSMITH_TRACES.md)):

- **Successful Execution Trace** (`CUST_001` confirming washing machine visit near City Mall for `2 PM–4 PM`, `TECH_01` assigned):
  https://smith.langchain.com/public/540d7677-a496-47c7-bb3c-ded40da293ea/r
- **Controlled Failed Execution Trace** (Isolated `simulate_scheduling_failure=True` test raising `SchedulingServiceFailure` in `technician_allocation` with zero production impact):
  https://smith.langchain.com/public/df0b4963-9196-49f4-bfd8-13e5bce44bae/r

---

## 6. Evaluation Results & Deliverables

- **Eight Test-Case Evaluation Results**: **8 / 8 PASS** — full observed inputs, extracted JSON, decisions, and handoff flags are documented in [TEST_RESULTS.md](TEST_RESULTS.md).
- **Ten Fine-Tuning JSONL Examples**: [backend/data/training_examples.jsonl](../backend/data/training_examples.jsonl).
- **Architecture & Integration Docs**:
  - [docs/architecture.md](../docs/architecture.md) (LangGraph workflow & system architecture diagrams)
  - [docs/integration-design.md](../docs/integration-design.md) (Booking platform APIs, webhooks, DB boundaries, retries, idempotency, DLQ)
  - [docs/workflow.md](../docs/workflow.md) (StateGraph & LangSmith setup)
  - [IMPLEMENTATION_REPORT.md](../IMPLEMENTATION_REPORT.md)

---

## 7. Local Setup Instructions

```powershell
# Optional: Start PostgreSQL & MongoDB via Docker Compose
cd shramii-ai
cp .env.example .env
docker compose up -d

# Backend (Terminal 1)
cd shramii-ai/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend (Terminal 2)
cd shramii-ai/frontend
npm install
npm run dev
```

Open **`http://localhost:3000`** (`http://localhost:3000/developer-demo` for the 8-case runner and RAG tester).
