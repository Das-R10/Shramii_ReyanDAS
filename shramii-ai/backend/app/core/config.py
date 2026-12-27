"""Application configuration and environment management for SHRAMII AI."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
ENV_CANDIDATES = [PROJECT_ROOT / ".env", BACKEND_DIR / ".env"]


def _resolve_env_file() -> str | None:
    for candidate in ENV_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    return None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    DEMO_MODE: bool = True
    API_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # PostgreSQL
    DATABASE_URL: str = "postgresql+psycopg2://shramii:shramii_pass@localhost:5432/shramii_db"
    ALLOW_SQLITE_FALLBACK: bool = True
    SQLITE_FALLBACK_URL: str = f"sqlite:///{(BACKEND_DIR / 'shramii_local.db').as_posix()}"

    # MongoDB
    MONGODB_URI: str = "mongodb://shramii:shramii_pass@localhost:27017/shramii_logs?authSource=admin"
    MONGODB_DB_NAME: str = "shramii_logs"
    ALLOW_MONGOMOCK_FALLBACK: bool = True
    MONGOMOCK_PERSIST_PATH: str = str(BACKEND_DIR / "data" / "mongodb_local_fallback.json")

    # OpenAI-compatible LLM
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # LangSmith (supports both LANGSMITH_* and legacy LANGCHAIN_* variables)
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "shramii-voice-ai"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"
    LANGSMITH_WORKSPACE_ID: str = ""

    LANGCHAIN_TRACING_V2: bool = False
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = "shramii-voice-ai"
    LANGCHAIN_ENDPOINT: str = "https://api.smith.langchain.com"

    # ChromaDB
    CHROMA_PERSIST_DIR: str = str(BACKEND_DIR / "data" / "chroma_db")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_llm_configured(self) -> bool:
        key = (self.OPENAI_API_KEY or "").strip()
        return bool(key) and not key.startswith("your_") and key != "demo"

    @property
    def effective_langsmith_tracing(self) -> bool:
        return bool(self.LANGSMITH_TRACING or self.LANGCHAIN_TRACING_V2)

    @property
    def effective_langsmith_api_key(self) -> str:
        return (self.LANGSMITH_API_KEY or self.LANGCHAIN_API_KEY or "").strip()

    @property
    def effective_langsmith_project(self) -> str:
        return (
            self.LANGSMITH_PROJECT
            if self.LANGSMITH_PROJECT != "shramii-voice-ai"
            else self.LANGCHAIN_PROJECT
        ) or "shramii-voice-ai"

    @property
    def effective_langsmith_endpoint(self) -> str:
        return (
            self.LANGSMITH_ENDPOINT
            if self.LANGSMITH_ENDPOINT != "https://api.smith.langchain.com"
            else self.LANGCHAIN_ENDPOINT
        ) or "https://api.smith.langchain.com"

    @property
    def is_langsmith_configured(self) -> bool:
        key = self.effective_langsmith_api_key
        return bool(self.effective_langsmith_tracing and key and not key.startswith("your_"))

    def apply_langsmith_env(self) -> None:
        """Propagate both LANGSMITH_* and LANGCHAIN_* variables to os.environ."""
        if self.is_langsmith_configured:
            key = self.effective_langsmith_api_key
            proj = self.effective_langsmith_project
            ep = self.effective_langsmith_endpoint
            os.environ["LANGSMITH_TRACING"] = "true"
            os.environ["LANGSMITH_API_KEY"] = key
            os.environ["LANGSMITH_PROJECT"] = proj
            os.environ["LANGSMITH_ENDPOINT"] = ep
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            os.environ["LANGCHAIN_API_KEY"] = key
            os.environ["LANGCHAIN_PROJECT"] = proj
            os.environ["LANGCHAIN_ENDPOINT"] = ep
            if self.LANGSMITH_WORKSPACE_ID.strip():
                os.environ["LANGSMITH_WORKSPACE_ID"] = self.LANGSMITH_WORKSPACE_ID.strip()
        else:
            os.environ["LANGSMITH_TRACING"] = "false"
            os.environ["LANGCHAIN_TRACING_V2"] = "false"


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    settings.apply_langsmith_env()
    return settings
