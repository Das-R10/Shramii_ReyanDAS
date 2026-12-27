"""MongoDB client with mongomock JSON-persisted fallback for local demo execution."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import mongomock
from pymongo import MongoClient
from pymongo.database import Database

from app.core.config import get_settings

_mongo_client: Any = None
_mongo_db: Any = None
_is_real_mongodb: bool = False
_mongo_warning: Optional[str] = None


def _persist_mongomock_snapshot() -> None:
    if _is_real_mongodb or _mongo_db is None:
        return
    settings = get_settings()
    path = Path(settings.MONGOMOCK_PERSIST_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, List[Dict[str, Any]]] = {}
    for col_name in ("call_transcripts", "extracted_customer_details", "agent_decision_logs"):
        docs = list(_mongo_db[col_name].find({}, {"_id": 0}))
        payload[col_name] = docs
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _load_mongomock_snapshot(db: Any) -> None:
    settings = get_settings()
    path = Path(settings.MONGOMOCK_PERSIST_PATH)
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for col_name, docs in data.items():
            if docs:
                db[col_name].delete_many({})
                db[col_name].insert_many(docs)
    except Exception:
        pass


def init_mongodb(force_reinit: bool = False) -> Database:
    global _mongo_client, _mongo_db, _is_real_mongodb, _mongo_warning
    if _mongo_db is not None and not force_reinit:
        return _mongo_db

    settings = get_settings()
    try:
        client = MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=1500)
        client.admin.command("ping")
        _mongo_client = client
        _mongo_db = client[settings.MONGODB_DB_NAME]
        _is_real_mongodb = True
        _mongo_warning = None
    except Exception as exc:
        if not settings.ALLOW_MONGOMOCK_FALLBACK:
            raise
        _mongo_warning = (
            f"MongoDB unreachable ({exc.__class__.__name__}); running on local mongomock JSON-backed store."
        )
        _mongo_client = mongomock.MongoClient()
        _mongo_db = _mongo_client[settings.MONGODB_DB_NAME]
        _is_real_mongodb = False
        _load_mongomock_snapshot(_mongo_db)

    # Ensure indexes on real MongoDB / mongomock
    for col_name in ("call_transcripts", "extracted_customer_details", "agent_decision_logs"):
        _mongo_db[col_name].create_index("customer_id")
        _mongo_db[col_name].create_index("call_id")
    _mongo_db["agent_decision_logs"].create_index("human_handoff")
    return _mongo_db


def get_mongo_db() -> Any:
    if _mongo_db is None:
        return init_mongodb()
    return _mongo_db


def get_mongodb_status() -> Dict[str, Any]:
    if _mongo_db is None:
        init_mongodb()
    return {
        "backend": "mongodb" if _is_real_mongodb else "mongomock_fallback",
        "is_real_mongodb": _is_real_mongodb,
        "database": get_settings().MONGODB_DB_NAME,
        "warning": _mongo_warning,
    }


def save_call_document_bundle(
    *,
    customer_id: str,
    call_id: str,
    transcript: List[Dict[str, Any]] | str,
    extracted_json: Dict[str, Any],
    agent_decisions: Dict[str, Any] | List[Dict[str, Any]],
    execution_timestamps: Dict[str, Any],
    escalation_reason: Optional[str],
    human_handoff: bool,
    execution_events: Optional[List[Dict[str, Any]]] = None,
    langsmith_trace: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Save correlated documents into call_transcripts, extracted_customer_details, and agent_decision_logs."""
    db = get_mongo_db()
    now_iso = datetime.now(timezone.utc).isoformat()

    transcript_doc = {
        "customer_id": customer_id,
        "call_id": call_id,
        "transcript": transcript,
        "extracted_json": extracted_json,
        "agent_decisions": agent_decisions,
        "execution_timestamps": {**execution_timestamps, "saved_at": now_iso},
        "escalation_reason": escalation_reason,
        "human_handoff": human_handoff,
    }
    extracted_doc = {
        "customer_id": customer_id,
        "call_id": call_id,
        "transcript": transcript,
        "extracted_json": extracted_json,
        "agent_decisions": agent_decisions,
        "execution_timestamps": {**execution_timestamps, "saved_at": now_iso},
        "escalation_reason": escalation_reason,
        "human_handoff": human_handoff,
    }
    decision_doc = {
        "customer_id": customer_id,
        "call_id": call_id,
        "transcript": transcript,
        "extracted_json": extracted_json,
        "agent_decisions": agent_decisions,
        "execution_timestamps": {**execution_timestamps, "saved_at": now_iso},
        "escalation_reason": escalation_reason,
        "human_handoff": human_handoff,
        "execution_events": execution_events or [],
        "langsmith_trace": langsmith_trace or {},
    }

    db["call_transcripts"].insert_one(dict(transcript_doc))
    db["extracted_customer_details"].insert_one(dict(extracted_doc))
    db["agent_decision_logs"].insert_one(dict(decision_doc))
    _persist_mongomock_snapshot()
    return decision_doc


def get_human_handoff_mongo_logs(limit: int = 50) -> List[Dict[str, Any]]:
    """MongoDB query retrieving all cases escalated to a human operator."""
    db = get_mongo_db()
    query = {"$or": [{"human_handoff": True}, {"escalation_reason": {"$ne": None}}]}
    cursor = db["agent_decision_logs"].find(query, {"_id": 0}).sort("execution_timestamps.saved_at", -1).limit(limit)
    return list(cursor)


def get_sample_mongo_document() -> Optional[Dict[str, Any]]:
    """Retrieve one saved MongoDB document for demonstration."""
    db = get_mongo_db()
    doc = db["agent_decision_logs"].find_one({}, {"_id": 0})
    return doc


def get_recent_decision_logs(limit: int = 25) -> List[Dict[str, Any]]:
    db = get_mongo_db()
    cursor = db["agent_decision_logs"].find({}, {"_id": 0}).sort("execution_timestamps.saved_at", -1).limit(limit)
    return list(cursor)


def clear_mongo_collections() -> None:
    db = get_mongo_db()
    for col_name in ("call_transcripts", "extracted_customer_details", "agent_decision_logs"):
        db[col_name].delete_many({})
    _persist_mongomock_snapshot()
