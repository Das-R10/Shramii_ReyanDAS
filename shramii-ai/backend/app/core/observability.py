"""LangSmith integration, verification, and local structured execution tracing."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, List, Optional

from app.core.config import get_settings


def get_langsmith_status() -> Dict[str, Any]:
    settings = get_settings()
    configured = settings.is_langsmith_configured
    proj = settings.effective_langsmith_project
    ep = settings.effective_langsmith_endpoint
    return {
        "langsmith_configured": configured,
        "tracing_v2": settings.effective_langsmith_tracing,
        "project": proj,
        "endpoint": ep,
        "mode": "remote_langsmith" if configured else "local_structured_logs",
        "message": (
            f"Remote LangSmith tracing active for project '{proj}'."
            if configured
            else "Remote LangSmith tracing is NOT configured (missing API key or tracing disabled). Local structured execution logs are active."
        ),
    }


def verify_langsmith_connection() -> Dict[str, Any]:
    """Verify LangSmith SDK connectivity and write/read permissions without exposing API keys."""
    settings = get_settings()
    if not settings.is_langsmith_configured:
        return {
            "ok": False,
            "error": "LangSmith tracing is disabled or API key is missing in .env.",
        }

    try:
        from langsmith import Client

        client = Client(
            api_key=settings.effective_langsmith_api_key,
            api_url=settings.effective_langsmith_endpoint,
        )
        project = settings.effective_langsmith_project
        try:
            proj_obj = client.read_project(project_name=project)
            return {"ok": True, "project": proj_obj.name, "project_id": str(proj_obj.id)}
        except Exception as read_exc:
            msg = str(read_exc)
            if "404" in msg or "not found" in msg.lower():
                proj_obj = client.create_project(project_name=project)
                return {"ok": True, "project": proj_obj.name, "project_id": str(proj_obj.id), "created": True}
            return {"ok": False, "error": msg}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def build_langgraph_run_config(
    thread_id: str,
    run_name: str,
    metadata: Optional[Dict[str, Any]] = None,
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Build LangGraph runnable config with LangSmith metadata and checkpointer thread_id."""
    settings = get_settings()
    merged_meta = {
        "project": settings.effective_langsmith_project,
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
    """Trace an operation in LangSmith if configured, and preserve exception status on failure."""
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
        from langsmith import trace as ls_trace

        with ls_trace(
            name=name,
            run_type=run_type,
            inputs=inputs or {},
            metadata=metadata or {},
            project_name=settings.effective_langsmith_project,
        ) as run_tree:
            if run_tree is not None and getattr(run_tree, "id", None):
                trace_info["trace_id"] = str(run_tree.id)
            try:
                yield trace_info
                trace_info["status"] = "completed"
            except Exception as exc:
                trace_info["status"] = "failed"
                trace_info["error"] = f"{type(exc).__name__}: {exc}"
                if run_tree is not None:
                    try:
                        run_tree.end(error=f"{type(exc).__name__}: {exc}")
                    except Exception:
                        pass
                raise
            finally:
                trace_info["ended_at"] = datetime.now(timezone.utc).isoformat()
        return

    try:
        yield trace_info
        trace_info["status"] = "completed"
    except Exception as exc:
        trace_info["status"] = "failed"
        trace_info["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        trace_info["ended_at"] = datetime.now(timezone.utc).isoformat()
