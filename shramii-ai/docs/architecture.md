# SHRAMII AI – Multi-Agent Architecture

## 1. High-Level System Architecture

```mermaid
flowchart LR
    UI["Next.js 15 Dashboard (SHRAMII AI)"] -->|REST JSON| API["FastAPI Backend"]
    API --> LG["LangGraph StateGraph (MemorySaver)"]
    LG --> A1["Agent 1: Calling Agent"]
    LG --> A2["Agent 2: Detail Collection Agent (Hindi/EN)"]
    LG --> A3["Agent 3: Decision & Scheduling Agent"]
    LG --> RAG["ChromaDB + LangChain RAG"]
    A2 -.->|Optional| LLM["OpenAI-Compatible LLM"]
    LG -->|ACID + Row Locks| PG[("PostgreSQL (8 Operational Tables)")]
    LG -->|Flexible Logs| MG[("MongoDB (3 Document Collections)")]
    LG -.->|Tracing| LS["LangSmith Observability"]
```

## 2. LangGraph StateGraph Flow

```mermaid
flowchart TD
    START((START)) --> CA["calling_agent"]
    CA --> RC["response_classification"]
    RC -->|Key 2: Cancel| CH["cancellation_handler"]
    RC -->|Key 1/3: Confirm/Reschedule| DA["detail_collection_agent"]
    RC -->|No Answer| RH["retry_handler"]
    RC -->|Invalid Key| CL["clarification_handler"]
    RC -->|Do Not Call| DNC["dnc_handler"]

    DA --> DV["detail_validation"]
    DV -->|Missing Info| FU["follow_up_handler"]
    FU --> DA
    DV -->|FAQ / Price Question| RAG["rag_faq_handler"]
    RAG -->|Answer Found| DEC["decision_agent"]
    RAG -->|Not in KB| HH["human_handoff_node (interrupt/resume)"]
    DV -->|Urgent / Ambiguous| HH
    DV -->|Valid / Contradiction| DEC

    DEC --> TA["technician_allocation"]
    TA --> PER["persistence_node"]
    CH --> PER
    RH --> PER
    CL --> PER
    DNC --> PER
    HH --> PER
    PER --> END((END))
```

## 3. Key Design Decisions

1. **PostgreSQL for Operational Integrity vs. MongoDB for Conversation Logs**:
   - **PostgreSQL** enforces strict ACID transactions, foreign keys, check constraints, and `booking_lock_key` uniqueness (`uq_technician_active_slot`) plus `SELECT ... FOR UPDATE` row-level locking so a technician can never be double-booked.
   - **MongoDB** stores semi-structured multi-turn Hindi/English call transcripts, extracted JSON snapshots, LangGraph execution event arrays, and RAG evidence without rigid schema migrations.
2. **Deterministic Safety & Demo Mode**:
   - Urgent hazard detection (burning smell, smoke, sparks, shock, gas leakage), Do-Not-Call suppression, contradiction detection, and vague-time guards run deterministically even when an LLM API key is absent (`DEMO_MODE=true`), and act as safety post-checks when an LLM is active.
3. **Anti-Hallucination RAG**:
   - ChromaDB retrieves chunks from curated FAQ and illustrative demo price documents. Unknown repair quotes (e.g., *"How much will the repair cost?"*) are never guessed and automatically trigger a human handoff.
