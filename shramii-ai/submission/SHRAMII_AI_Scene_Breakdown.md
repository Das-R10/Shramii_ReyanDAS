# SHRAMII AI – 3-Minute Product Demo Scene Breakdown

- **Deliverable**: `E:\sgha\shramii-ai\submission\SHRAMII_AI_Demo.mp4`
- **Resolution & Format**: 1920x1080 (16:9), 30 FPS, H.264 MP4, Stereo AAC Audio
- **Audio**: Neural English voiceover (`Kokoro v1.0 ONNX`, `am_michael`) + ducked corporate electronic ambient instrumental

| Time | Scene | Visual & Motion Design | Authentic System Proof Shown |
|---|---|---|---|
| `0:00–0:20` | **1. Opening Sequence** | Deep navy (`#070D1F`) SaaS motion graphics featuring SHRAMII AI title, subtitle, and animated preview cards (Appointment, AI Call, 3 Agent Nodes, Technician Schedule). | Sets core problem & multi-agent architecture framing. |
| `0:20–0:45` | **2. Dashboard** | Real live browser recording of `http://localhost:3000/` ("Tomorrow's Repair Operations"), subtle zoom callout on 10 visits, 3 technicians, 4 waiting-list customers, and **Start Calling Campaign** button. | Live metrics fetched from FastAPI `/api/overview`. |
| `0:45–1:30` | **3. Calling Campaign** | Real live browser recording of `http://localhost:3000/campaigns` labeled `DEMO MODE`. Priya Sharma (`CUST_001`) call states (`Initiating Call` → `Ringing` → `Connected` → `Playing AI Greeting`), chat bubbles, `1 - Confirm`, English detail extraction (`washing_machine`, `Near City Mall`, `14:00-16:00`), plus real `CALLING AGENT`, `DETAIL AGENT`, `DECISION AGENT` outputs & durations. | Real `POST /api/calls/simulate` LangGraph execution, extracted JSON, and technician assignment. |
| `1:30–2:00` | **4. Multi-Agent LangGraph & Urgent Escalation** | Clean motion-graphic LangGraph flow overlay (`CALLING AGENT → DETAIL AGENT → DECISION AGENT → TECHNICIAN ASSIGNED` + conditional branches) transitioning into a live urgent burning-smell simulation on the actual app. | Real `urgency: "urgent"`, safety-first disconnect notice, `URGENT_ESCALATION`, and `human_handoff: true`. |
| `2:00–2:25` | **5. Smart Scheduling** | Real live browser recording of `http://localhost:3000/appointments`: 3 technician columns (`Technician Schedule`), **Test Double-Booking Guard** blocking overlapping booking, cancelling a visit, and **Waiting List** showing auto-allocation. | Database `booking_lock_key` conflict guard + skill/slot/landmark waiting-list allocation. |
| `2:25–2:45` | **6. Human Review & Testing** | Real live browser recording of `http://localhost:3000/handoffs` (transcript, escalation reason, recommended action, resolve) and `http://localhost:3000/developer-demo` clicking **Run All 8 Tests**. | Actual `8 / 8 PASS` evaluation suite output across all 8 required test scenarios. |
| `2:45–3:00` | **7. Closing Sequence** | Deep navy SaaS outro card: *"SHRAMII AI — Three AI Agents. One Intelligent Workflow."* + tech stack badges (`LangGraph`, `LangChain`, `RAG`, `PostgreSQL`, `MongoDB`, `FastAPI`) + final tagline & fade out. | Clean summary and professional sign-off. |
