"""
Database session and schema management.

Supports SQLite (default, zero-config) and PostgreSQL (production).
Switch by setting DATABASE_URL=postgresql://user:pass@host:5432/viceme in .env.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.models import Base


def _build_engine():
    url = get_settings().database_url
    if url.startswith("sqlite"):
        # SQLite: disable the same-thread check (Streamlit uses multiple threads)
        return create_engine(url, connect_args={"check_same_thread": False})
    # PostgreSQL / other: connection pool for multi-user deployment
    return create_engine(
        url,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=1800,
    )


engine = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

_is_sqlite: bool = get_settings().database_url.startswith("sqlite")


def _archive_incompatible_tables() -> None:
    """Rename legacy SQLite tables that are missing required columns."""
    if not _is_sqlite:
        return  # PostgreSQL: handled by proper migrations / create_all
    inspector = inspect(engine)
    table_names = inspector.get_table_names()
    if "life_schedules" in table_names:
        columns = {column["name"] for column in inspector.get_columns("life_schedules")}
        required_columns = {"user_id", "schedule_name", "timezone", "blocks_json", "metrics_json"}
        if not required_columns.issubset(columns):
            suffix = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            legacy_table_name = f"life_schedules_legacy_{suffix}"
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE life_schedules RENAME TO {legacy_table_name}"))

    if "agent_traces" in table_names:
        columns = {column["name"] for column in inspector.get_columns("agent_traces")}
        required_columns = {"trigger_type", "latency_ms", "status", "error", "tokens_estimated"}
        if not required_columns.issubset(columns):
            suffix = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            legacy_table_name = f"agent_traces_legacy_{suffix}"
            with engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE agent_traces RENAME TO {legacy_table_name}"))


def _add_missing_columns() -> None:
    """Add columns added in newer schema versions (SQLite-only backward-compat helper)."""
    if not _is_sqlite:
        return  # PostgreSQL: create_all with checkfirst handles fresh tables
    inspector = inspect(engine)
    table_columns = {
        table_name: {column["name"] for column in inspector.get_columns(table_name)}
        for table_name in inspector.get_table_names()
    }
    additions = {
        "user_profiles": {"user_id": "VARCHAR(80)"},
        "goals": {"user_id": "VARCHAR(80)"},
        "feedback": {"user_id": "VARCHAR(80)"},
        "progress_logs": {"source": "VARCHAR(120) DEFAULT 'manual' NOT NULL"},
        "agent_traces": {
            "llm_used": "BOOLEAN DEFAULT 0 NOT NULL",
            "llm_provider": "VARCHAR(80)",
            "llm_model": "VARCHAR(120)",
            "llm_latency_ms": "INTEGER DEFAULT 0 NOT NULL",
            "llm_prompt_preview": "TEXT DEFAULT '' NOT NULL",
            "llm_response_preview": "TEXT DEFAULT '' NOT NULL",
            "llm_fallback_used": "BOOLEAN DEFAULT 0 NOT NULL",
            "llm_error": "TEXT",
            "cache_hit": "BOOLEAN DEFAULT 0 NOT NULL",
            "cache_miss": "BOOLEAN DEFAULT 0 NOT NULL",
        },
        "run_metrics": {
            "cache_hit_count": "INTEGER DEFAULT 0 NOT NULL",
            "cache_miss_count": "INTEGER DEFAULT 0 NOT NULL",
        },
    }
    with engine.begin() as connection:
        for table_name, columns in additions.items():
            if table_name not in table_columns:
                continue
            for column_name, column_type in columns.items():
                if column_name not in table_columns[table_name]:
                    connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"))


def init_db() -> None:
    _archive_incompatible_tables()
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
