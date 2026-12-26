"""
Database connection helpers used by the Streamlit app, scripts and ingest.

DATABASE_URL in .env selects the database:
  - PostgreSQL (recommended):
      postgresql+psycopg://campus_app:PASSWORD@localhost:5432/campus_ai_copilot
  - If DATABASE_URL is NOT set, a local SQLite file (data/campus_app.db) is
    used automatically, so the app runs with zero database setup. Fine for
    demos and development; use PostgreSQL for a shared/deployed instance.
"""

import os
from collections.abc import Generator
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
SQLITE_FALLBACK_PATH = ROOT_DIR / "data" / "campus_app.db"


class Base(DeclarativeBase):
    """Base class shared by every database model."""


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        return database_url
    SQLITE_FALLBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{SQLITE_FALLBACK_PATH.as_posix()}"


def database_label() -> str:
    """Human-readable description of the configured database (no password)."""
    url = get_database_url()
    if url.startswith("sqlite"):
        return "SQLite (local file - set DATABASE_URL for PostgreSQL)"
    try:
        from sqlalchemy.engine import make_url

        parsed = make_url(url)
        return f"PostgreSQL {parsed.host}:{parsed.port or 5432}/{parsed.database}"
    except Exception:
        return "PostgreSQL"


@lru_cache(maxsize=1)
def get_engine():
    """One shared engine (connection pool) per process."""
    url = get_database_url()
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_session_factory():
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False,
                        expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI-style dependency: one database session per request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_connection() -> str | None:
    """Returns None if the database is reachable, else a readable error."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return None
    except Exception as error:
        return f"{type(error).__name__}: {str(error).splitlines()[0]}"


def create_all_tables() -> list[str]:
    """
    Create missing tables, then add any columns that were added to the
    models after the tables were first created (e.g. users.student_id).
    Safe to run repeatedly. Returns a list of the changes it made.
    """
    from app_core import models  # noqa: F401  (registers models on Base.metadata)

    engine = get_engine()
    Base.metadata.create_all(bind=engine)

    changes = []
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing or not column.nullable:
                    continue
                column_type = column.type.compile(dialect=engine.dialect)
                connection.execute(text(
                    f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {column_type}'
                ))
                changes.append(f"added column {table.name}.{column.name}")
    return changes
