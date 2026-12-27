# SHRAMII AI – LangGraph Workflow & LangSmith Trace Guide

## 1. Shared `AgentGraphState`

Every node reads and updates a shared `AgentGraphState` dictionary containing:
- `customer_info`, `appointment_info`
- `call_response`, `extracted_details`, `conversation_history`
- `agent_output`, `scheduling_decision`, `human_handoff`
- `errors`, `execution_status`, `execution_events`

## 2. Human Handoff Interrupt & Resume

`human_handoff_node` creates a PostgreSQL `HumanHandoff` record and supports native LangGraph checkpoint suspension via `langgraph.types.interrupt(...)` when `enable_interrupt=true`. An operator can review the case in **Human Handoffs** (or **Agent Workflow**) and resume the exact checkpointed thread via `POST /api/handoffs/{id}/resolve` or `POST /api/agent/resume/{thread_id}` using `Command(resume=...)`.

## 3. LangSmith Observability Setup

Set these variables in `.env`:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=<your-langsmith-api-key>
LANGCHAIN_PROJECT=shramii-voice-ai
```

When `LANGCHAIN_API_KEY` is unset, SHRAMII AI does **not** fabricate LangSmith traces—it preserves complete local execution events in MongoDB (`agent_decision_logs`) and clearly reports `Remote LangSmith tracing is NOT configured`.

### Capturing the Two Required Traces (When LangSmith Key Is Set)

1. **Successful Execution Trace**:
   - Run Case 1 or a Hindi/English confirmation via `POST /api/agent/run`:
     ```bash
     curl -X POST http://localhost:8000/api/agent/run -H "Content-Type: application/json" -d '{"customer_id":"CUST_001","visit_id":"VISIT_001","selected_key":"1","customer_reply":"My washing machine is making a loud noise. My house is near City Mall. I prefer 10 AM to 12 PM."}'
     ```
   - Open `https://smith.langchain.com` → Project `shramii-voice-ai` → copy the trace URL for `shramii_langgraph_workflow`.

2. **Failed / Escalated Execution Trace**:
   - Trigger either an unhandled error (e.g., invalid `customer_id: "CUST_UNKNOWN"`) or a safety/slot-conflict escalation trace (Case 6 urgent burning smell or Case 7 unknown price):
     ```bash
     curl -X POST http://localhost:8000/api/agent/run -H "Content-Type: application/json" -d '{"customer_id":"CUST_007","visit_id":"VISIT_007","selected_key":"1","customer_reply":"Burning smell from microwave"}'
     ```
   - Share both run URLs from the `shramii-voice-ai` LangSmith project.
