"""RAG knowledge base routes and 8-case evaluation test runner routes."""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.postgres import get_db
from app.rag.knowledge_base import get_knowledge_base
from app.rag.retriever import answer_with_rag
from app.schemas.domain import KnowledgeDocCreateRequest, RagQueryRequest
from app.services.handoff import create_human_handoff
from app.services.test_runner import TEST_CASE_DEFINITIONS, run_all_test_cases, run_single_test_case

router = APIRouter(prefix="/api", tags=["rag-and-tests"])


@router.get("/rag/documents")
def list_rag_documents() -> Dict[str, Any]:
    kb = get_knowledge_base()
    return {
        "source_files": kb.list_source_files(),
        "chunks": kb.list_documents(),
        "total_chunks": kb.collection.count(),
    }


@router.post("/rag/documents")
def add_rag_document(payload: KnowledgeDocCreateRequest) -> Dict[str, Any]:
    kb = get_knowledge_base()
    chunks_added = kb.add_document(
        title=payload.title,
        category=payload.category,
        content=payload.content,
        source="operator_added",
    )
    return {"added": True, "chunks_added": chunks_added, "total_chunks": kb.collection.count()}


@router.post("/rag/query")
def query_rag(payload: RagQueryRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    result = answer_with_rag(payload.question)
    if result.get("requires_human") and payload.create_handoff_on_miss and payload.customer_id:
        ho = create_human_handoff(
            db,
            customer_id=payload.customer_id,
            visit_id=payload.visit_id,
            call_id=None,
            thread_id=None,
            reason=result.get("handoff_reason") or "RAG query unanswered",
            urgency="normal",
            transcript=f"Customer asked: {payload.question}",
            extracted_details={"rag_question": payload.question},
            agent_recommendation="Provide verified pricing/policy answer to customer.",
        )
        result["created_handoff_id"] = ho.id
    return result


@router.get("/tests/cases")
def list_test_cases() -> Dict[str, Any]:
    return {"cases": TEST_CASE_DEFINITIONS}


@router.post("/tests/run")
def execute_all_tests(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return run_all_test_cases(db)


@router.post("/tests/run/{case_id}")
def execute_single_test(case_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        return run_single_test_case(db, case_id, reseed_before=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
