# SHRAMII AI – Multi-Agent Voice AI Repair Scheduling System

This repository contains the complete **SHRAMII AI** application inside [`shramii-ai/`](shramii-ai/).

## Quick Start

See the full documentation, architecture diagrams, database schemas, and setup steps in [`shramii-ai/README.md`](shramii-ai/README.md), [`shramii-ai/submission/SUBMISSION.md`](shramii-ai/submission/SUBMISSION.md), and [`shramii-ai/IMPLEMENTATION_REPORT.md`](shramii-ai/IMPLEMENTATION_REPORT.md).

### Run Locally (Demo Mode)

```powershell
# 1. Backend (FastAPI + LangGraph + ChromaDB)
cd shramii-ai/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 2. Frontend (Next.js 15 + TypeScript + Tailwind CSS)
cd shramii-ai/frontend
npm install
npm run dev
```

Open `http://localhost:3000`.
