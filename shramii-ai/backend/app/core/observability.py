"""LangSmith integration and local structured execution tracing."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from app.core.config import get_settings


def get_langsmith_status() -> Dict[str, Any]:
    settings = get_settings()
    configured = settings.is_langsmith_configured
    return {
        "langsmith_configured": configured,
        "tracing_v2": settings.LANGCHAIN_TRACING_V2,
        "project": settings.LANGCHAIN_PROJECT,
        "endpoint": settings.LANGCHAIN_ENDPOINT,
        "mode": "remote_langsmith" if configured else "local_structured_logs",
        "message": (
            f"Remote LangSmith tracing active for project '{settings.LANGCHAIN_PROJECT}'."
            if configured
            else "Remote LangSmith tracing is NOT configured (missing LANGCHAIN_API_KEY). Local structured execution logs are active."
        ),
    }


def build_langgraph_run_config(
    thread_id: str,
    run_name: str,
    metadata: Optional[Dict[str, Any]] = None,
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Build LangGraph runnable config with LangSmith metadata and checkpointer thread_id."""
    settings = get_settings()
    merged_meta = {
        "project": settings.LANGCHAIN_PROJECT,
        "demo_mode": not settings.is_llm_configured,
        "langsmith_remote_enabled": settings.is_langsmith_configured,
        **(metadata or {}),
    }
    return {
        "configurable": {"thread_id": thread_id},
        "run_name": run_name,
        "metadata": merged_meta,
        "tags": tags or ["shramii-voice-ai", "langgraph"],
    }


@contextmanager
def trace_operation(
    name: str,
    run_type: str = "chain",
    inputs: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Iterator[Dict[str, Any]]:
    """Trace an operation in LangSmith if configured, and always record local timing."""
    settings = get_settings()
    trace_info: Dict[str, Any] = {
        "trace_id": f"trace_{uuid.uuid4().hex[:12]}",
        "name": name,
        "run_type": run_type,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "remote_traced": settings.is_langsmith_configured,
        "langsmith_run_url": None,
        "status": "running",
        "error": None,
    }

    if settings.is_langsmith_configured:
        try:
            from langsmith import trace as ls_trace

            with ls_trace(
                name=name,
                run_type=run_type,
                inputs=inputs or {},
                metadata=metadata or {},
                project_name=settings.LANGCHAIN_PROJECT,
            ) as run_tree:
                if run_tree is not None and getattr(run_tree, "id", None):
                    trace_info["trace_id"] = str(run_tree.id)
                yield trace_info
                trace_info["status"] = "completed"
                trace_info["ended_at"] = datetime.now(timezone.utc).isoformat()
                return
        except Exception as exc:  # pragma: no cover - fallback if network/LangSmith fails
            trace_info["remote_traced"] = False
            trace_info["error"] = f"LangSmith trace fallback: {exc}"

    try:
        yield trace_info
        trace_info["status"] = "completed"
    except Exception as exc:
        trace_info["status"] = "failed"
        trace_info["error"] = str(exc)
        raise
    finally:
        trace_info["ended_at"] = datetime.now(timezone.utc).isoformat()
