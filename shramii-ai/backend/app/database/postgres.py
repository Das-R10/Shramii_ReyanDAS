"""PostgreSQL engine, session lifecycle, locking helpers, and local SQLite fallback."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.models import Base

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_active_backend_kind: str = "uninitialized"
_connection_warning: str | None = None


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def init_db_engine(force_reinit: bool = False, create_tables: bool = True) -> Engine:
    global _engine, _SessionLocal, _active_backend_kind, _connection_warning
    if _engine is not None and not force_reinit:
        if create_tables:
            Base.metadata.create_all(bind=_engine)
        return _engine

    settings = get_settings()
    primary_url = settings.DATABASE_URL

    if primary_url.startswith("postgresql"):
        try:
            pg_engine = create_engine(
                primary_url,
                pool_pre_ping=True,
                pool_size=10,
                max_overflow=20,
                isolation_level="READ COMMITTED",
            )
            with pg_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            _engine = pg_engine
            _active_backend_kind = "postgresql"
            _connection_warning = None
        except Exception as exc:
            if not settings.ALLOW_SQLITE_FALLBACK:
                raise
            _connection_warning = (
                f"PostgreSQL unreachable ({exc.__class__.__name__}); running on local SQLite fallback."
            )
            _engine = create_engine(
                settings.SQLITE_FALLBACK_URL,
                connect_args={"check_same_thread": False},
                pool_pre_ping=True,
            )
            event.listen(_engine, "connect", _configure_sqlite_pragmas)
            _active_backend_kind = "sqlite_fallback"
    else:
        connect_args = {"check_same_thread": False} if primary_url.startswith("sqlite") else {}
        _engine = create_engine(primary_url, connect_args=connect_args, pool_pre_ping=True)
        if primary_url.startswith("sqlite"):
            event.listen(_engine, "connect", _configure_sqlite_pragmas)
            _active_backend_kind = "sqlite"
        else:
            _active_backend_kind = "sql"
        _connection_warning = None

    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    if create_tables:
        Base.metadata.create_all(bind=_engine)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _SessionLocal is None:
        init_db_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Generator[Session, None, None]:
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def atomic_booking_transaction(db: Session) -> Generator[Session, None, None]:
    """Execute technician schedule mutations inside an atomic transaction with row/write locking."""
    if _active_backend_kind.startswith("sqlite"):
        # Ensure write lock is acquired before checking slot availability
        try:
            db.execute(text("BEGIN IMMEDIATE"))
        except Exception:
            pass
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def is_postgresql() -> bool:
    if _engine is None:
        init_db_engine()
    return _active_backend_kind == "postgresql"


def get_sql_database_status() -> Dict[str, Any]:
    if _engine is None:
        init_db_engine()
    return {
        "backend": _active_backend_kind,
        "is_postgresql": _active_backend_kind == "postgresql",
        "warning": _connection_warning,
    }
