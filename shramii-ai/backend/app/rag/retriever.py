"""Grounded RAG answering service with strict anti-hallucination and human handoff fallback."""

from __future__ import annotations

import re
from typing import Any, Dict, List

from app.core.config import get_settings
from app.core.observability import trace_operation
from app.rag.knowledge_base import get_knowledge_base

UNLISTED_COST_PATTERNS = [
    r"\bhow much\b.*\b(repair|fix|cost|charge|bill|total|price)\b",
    r"\b(repair|fix)\s+cost\b",
    r"\bkitna\s+(kharcha|paisa|charge|cost|lagega)\b",
    r"\bprice\s+for\s+(my|the)\s+(repair|compressor|pcb|motor|board|coil|drum)\b",
    r"\bwhat\s+will\s+it\s+cost\b",
]

SPECIFIC_LISTED_PRICE_TERMS = [
    "inspection",
    "diagnostic",
    "drain pipe",
    "filter cleaning",
    "jet-wash",
    "gasket alignment",
    "pre-filter",
    "thermostat reset",
]


def _is_unanswerable_cost_question(question: str) -> bool:
    q = question.lower().strip()
    if any(term in q for term in SPECIFIC_LISTED_PRICE_TERMS):
        return False
    return any(re.search(pat, q) for pat in UNLISTED_COST_PATTERNS)


def answer_with_rag(question: str, top_k: int = 4) -> Dict[str, Any]:
    """Retrieve context from ChromaDB and answer ONLY from retrieved documents.

    If the exact answer is unavailable (including generic/unlisted repair cost inquiries),
    refuse to invent pricing/policies and trigger human handoff.
    """
    settings = get_settings()
    kb = get_knowledge_base()

    with trace_operation("rag_retrieval", run_type="retriever", inputs={"question": question}) as trace:
        retrieved: List[Dict[str, Any]] = kb.search(question, top_k=top_k)

        if _is_unanswerable_cost_question(question):
            return {
                "question": question,
                "answer_found": False,
                "answer": (
                    "I do not have the exact repair cost for your specific issue in our knowledge base. "
                    "Our prices depend on technician diagnosis and required parts. "
                    "I am escalating your request to a human operator who can provide an accurate estimate."
                ),
                "requires_human": True,
                "handoff_reason": "Repair cost question cannot be answered from knowledge base (anti-hallucination policy).",
                "sources": retrieved[:2],
                "mode": "grounded_refusal",
                "trace": trace,
            }

        top_score = retrieved[0]["score"] if retrieved else 0.0
        if not retrieved or top_score < 0.22:
            return {
                "question": question,
                "answer_found": False,
                "answer": (
                    "I do not have verified information on that topic in our knowledge base. "
                    "I am transferring this question to a human operator so you receive accurate details."
                ),
                "requires_human": True,
                "handoff_reason": "Information not found in ChromaDB knowledge base.",
                "sources": retrieved,
                "mode": "grounded_refusal",
                "trace": trace,
            }

        context_text = "\n\n".join(
            f"[Source: {hit['source']} | {hit['title']}]\n{hit['content']}" for hit in retrieved[:3]
        )

        if settings.is_llm_configured:
            try:
                from langchain_core.messages import HumanMessage, SystemMessage
                from langchain_openai import ChatOpenAI

                llm = ChatOpenAI(
                    api_key=settings.OPENAI_API_KEY,
                    base_url=settings.OPENAI_BASE_URL,
                    model=settings.OPENAI_MODEL,
                    temperature=0,
                )
                sys_prompt = (
                    "You are a support assistant for Shramii Home Appliance Repair. "
                    "Answer the user's question STRICTLY and ONLY using the retrieved context below. "
                    "Never invent prices, policies, or unsupported facts. "
                    "If the retrieved context does not directly contain the exact answer, respond with exactly: "
                    "'NOT_FOUND_IN_KB'.\n\n"
                    f"Retrieved Context:\n{context_text}"
                )
                resp = llm.invoke([SystemMessage(content=sys_prompt), HumanMessage(content=question)])
                content = str(resp.content).strip()
                if "NOT_FOUND_IN_KB" in content:
                    return {
                        "question": question,
                        "answer_found": False,
                        "answer": (
                            "I do not have that specific information in our knowledge base. "
                            "I am escalating this to a human operator."
                        ),
                        "requires_human": True,
                        "handoff_reason": "LLM grounded check confirmed answer not in knowledge base.",
                        "sources": retrieved[:3],
                        "mode": "llm_grounded_refusal",
                        "trace": trace,
                    }
                return {
                    "question": question,
                    "answer_found": True,
                    "answer": content,
                    "requires_human": False,
                    "handoff_reason": None,
                    "sources": retrieved[:3],
                    "mode": "llm_rag",
                    "trace": trace,
                }
            except Exception:
                pass

        # Deterministic grounded synthesis from top retrieved chunks (Demo Mode)
        best_chunk = retrieved[0]["content"].strip()
        return {
            "question": question,
            "answer_found": True,
            "answer": best_chunk,
            "requires_human": False,
            "handoff_reason": None,
            "sources": retrieved[:3],
            "mode": "deterministic_rag_demo",
            "trace": trace,
        }
