"""FastAPI application entrypoint for SHRAMII AI."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import agents, operations, rag_and_tests
from app.core.config import get_settings
from app.database.mongodb import init_mongodb
from app.database.postgres import get_session_factory, init_db_engine
from app.rag.knowledge_base import get_knowledge_base
from data.seed_data import seed_all_data


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db_engine()
    init_mongodb()
    db = get_session_factory()()
    try:
        seed_all_data(db, reset=False)
    finally:
        db.close()
    get_knowledge_base()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="SHRAMII AI – Multi-Agent Voice AI Repair Scheduling API",
        version="1.0.0",
        description="LangGraph multi-agent voice AI scheduling, RAG, PostgreSQL + MongoDB persistence.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list + ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(operations.router)
    app.include_router(agents.router)
    app.include_router(rag_and_tests.router)
    return app


app = create_app()
