# SHRAMII AI – LangSmith Traces

Project: `shramii-voice-ai`

## 1. Successful Execution
- Scenario: Customer confirms repair visit (`CUST_001` / Priya Sharma — pressing `1`, washing machine loud noise, `Near City Mall`, preferred `2 PM–4 PM`).
- Agents: Calling, Detail Collection, Decision.
- Result: Technician `TECH_01` successfully assigned for `14:00-16:00`.
- Trace ID: `01a2b5f4-06b9-766c-b66d-4d01747dff36`
- Shareable URL: https://smith.langchain.com/public/540d7677-a496-47c7-bb3c-ded40da293ea/r
- Verified Spans: `shramii_langgraph_workflow` (success), `shramii_call_CUST_001` (success), `calling_agent` (success), `calling_agent` (success), `response_classification` (success), `_route_after_classification` (success), `detail_collection_agent` (success), `detail_collection_agent` (success), `detail_validation` (success), `decision_agent` (success), `decision_agent` (success), `_route_after_validation` (success), `technician_allocation` (success), `persistence_node` (success)

## 2. Failed Execution
- Scenario: Controlled scheduling-service failure (`simulate_scheduling_failure=True` on isolated test database).
- Failing component: Technician Allocation (`technician_allocation`).
- Exception: `SchedulingServiceFailure: Injected test-only scheduling-service failure: technician slot transaction lock aborted before commit.`
- Result: Execution failed and was recorded (`status=error`), with zero production appointments modified.
- Trace ID: `01a2b5f4-071d-719b-a3c4-fa1bd8ff7e9d`
- Shareable URL: https://smith.langchain.com/public/df0b4963-9196-49f4-bfd8-13e5bce44bae/r
- Verified Spans: `shramii_langgraph_workflow` (error), `shramii_call_CUST_004` (error), `calling_agent` (success), `detail_collection_agent` (success), `calling_agent` (success), `detail_collection_agent` (success), `_route_after_classification` (success), `response_classification` (success), `decision_agent` (success), `_route_after_validation` (success), `detail_validation` (success), `decision_agent` (success), `technician_allocation` (error)
