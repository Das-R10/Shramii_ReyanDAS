# SHRAMII AI – Booking Platform Integration Design

## 1. Integration Architecture Diagram

```mermaid
flowchart LR
    BP["Existing Booking Platform (CRM / Dispatch)"]
    WH["Webhook Receiver + Idempotency Guard"]
    API["SHRAMII FastAPI Gateway"]
    LG["LangGraph Multi-Agent Engine"]
    PG[("PostgreSQL: Customers, Visits, Schedules, Handoffs")]
    MG[("MongoDB: Transcripts, Extracted JSON, Decision Logs")]
    DLQ["Dead-Letter Queue & Retry Worker"]

    BP -->|"Webhooks: booking.created / updated / cancelled"| WH
    WH --> API
    API --> LG
    LG --> PG
    LG --> MG
    API -->|"Outbound Webhooks: call.completed / appointment.confirmed / human_handoff.created"| BP
    API -.->|"On transient timeout / DB lock failure"| DLQ
```

## 2. REST API Surface

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/calls/campaign` | Trigger sequential or targeted calling campaign for tomorrow's visits |
| `POST` | `/api/calls/simulate` | Simulate a single customer call with keypad & natural-language input |
| `GET` | `/api/appointments` | Search and filter repair appointments |
| `PATCH` | `/api/appointments/{id}` | Update status/slot or cancel & auto-allocate waiting list |
| `GET` | `/api/technicians/schedule` | Fetch tomorrow's schedule grouped by technician |
| `GET` | `/api/handoffs` | Retrieve escalated human handoff cases |
| `POST` | `/api/handoffs/{id}/resolve` | Approve/reject/resolve handoff and resume LangGraph checkpoint |
| `POST` | `/api/agent/run` | Execute the LangGraph StateGraph directly |

## 3. Webhook Events

- **Inbound (Booking Platform → SHRAMII)**:
  - `booking.created`: Inserts visit into PostgreSQL `visits` and reserves initial slot if assigned.
  - `booking.updated`: Updates address/notes/slot idempotently using `X-Idempotency-Key`.
  - `booking.cancelled`: Releases `technician_schedules` slot (`booking_lock_key = NULL`) and invokes waiting-list allocation.
- **Outbound (SHRAMII → Booking Platform)**:
  - `call.completed`: Dispatched after `persistence_node` saves `call_responses`.
  - `appointment.confirmed`: Dispatched when `Decision Agent` confirms technician & slot.
  - `appointment.rescheduled`: Dispatched when visit moves to a newly verified available slot.
  - `human_handoff.created`: Immediately notifies dispatch operators (high-priority alert when `urgency == "urgent"`).

## 4. Failure Handling, Retries & Transaction Safety

| Failure Scenario | Handling Strategy |
|---|---|
| **API Timeout** | Exponential backoff (`1s → 2s → 4s`, max 3 retries) with circuit breaker and DLQ fallback. |
| **Duplicate Webhook** | Deduplicate by `X-Idempotency-Key` / `event_id`; return `200 OK` without re-mutating state. |
| **Database Unavailable** | Pool pre-ping, graceful 503 health status, failed mutations queued to dead-letter storage. |
| **LLM Unavailable** | Seamless fallback to deterministic Hindi/English rule-based extractor; `extraction_mode: "deterministic_demo"`. |
| **Invalid Structured Output** | Pydantic validation catches malformed LLM output, retries once, then falls back or escalates to human. |
| **No Answer** | Records `NO_ANSWER` in `call_responses`, keeps visit `PENDING`, increments `retry_count` (bounded retries). |
| **Human Handoff Failure** | Guarantees `OPEN` record in PostgreSQL `human_handoffs` + MongoDB audit log; triggers backup operator alert. |
| **Concurrent Double Booking** | PostgreSQL `SELECT ... FOR UPDATE` + unique `booking_lock_key` (`technician_id:date:start:end`) inside atomic transaction. |
