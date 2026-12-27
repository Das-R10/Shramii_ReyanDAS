# SHRAMII AI – 3-Minute Demo Video Storyboard & Script

- **0:00 – 0:25 | Problem & Overview Dashboard**
  - Open `http://localhost:3000` (Overview).
  - Narrate: *"Home appliance technicians frequently arrive at locked homes. SHRAMII AI automates tomorrow's confirmation calls using a 3-agent LangGraph workflow backed by PostgreSQL, MongoDB, and ChromaDB."*
  - Point out the 10 tomorrow appointments, 3 technicians, 4 waiting-list customers, and Recharts operational charts.

- **0:25 – 0:55 | Simulated Call Campaign & Hindi/English Extraction**
  - Navigate to **Call Campaigns**.
  - Run a Hindi reply on a customer (`"Mera fridge thanda nahi kar raha hai. Mera ghar railway station ke paas hai. Mujhe dopahar 12 se 2 baje ka slot chahiye."`).
  - Show the live transcript and structured JSON output (`language: "hi"`, `preferred_time_slot: 12:00-14:00`).

- **0:55 – 1:30 | LangGraph Workflow Visualizer & Double-Booking Guard**
  - Navigate to **Agent Workflow**, run a flow, and highlight real backend node transitions (`calling_agent -> response_classification -> detail_collection_agent -> detail_validation -> decision_agent -> technician_allocation -> persistence_node`).
  - Navigate to **Technician Schedule**, click **Test Double-Booking Guard** to demonstrate PostgreSQL row locking & `booking_lock_key` rejecting an overlapping slot.

- **1:30 – 2:05 | Cancellation → Waiting List & Human Handoff**
  - Cancel `VISIT_001` in **Appointments** (or run Key 2 in **Call Campaigns**), then open **Waiting List** to show `WAIT_001` (Neha Kapoor) automatically allocated with the exact explanation.
  - Open **Human Handoffs** to show an urgent burning-smell escalation (`URGENT_ESCALATED`), operator notes, and approve/resolve + LangGraph resume.

- **2:05 – 2:40 | RAG Knowledge Base & 8 Test Scenarios**
  - Open **Knowledge Base**, ask `"Which appliances do we repair?"` (grounded answer + sources), then ask `"How much will the repair cost?"` (honest refusal + human handoff).
  - Open **Test Scenarios**, click **Run All Tests**, and show all **8/8 PASS** results.

- **2:40 – 3:00 | Integration Design & LangSmith Wrap-Up**
  - Briefly show **Integration Design** (APIs, webhooks, failure handling, PostgreSQL vs. MongoDB) and close.
