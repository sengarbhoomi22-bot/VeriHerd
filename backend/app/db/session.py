"""SQLAlchemy engine and session factory configured for PostgreSQL.

The engine is initialized lazily so the FastAPI application and health-check
tests can start cleanly even before `DATABASE_URL` is configured locally.
"""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine using `DATABASE_URL`.

    Raises:
        RuntimeError: If `DATABASE_URL` is empty or not configured.
    """
    settings = get_settings()
    if not settings.is_database_configured:
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy backend/.env.example to "
            "backend/.env and provide a valid PostgreSQL connection string."
        )

    return create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        future=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Create and cache the SQLAlchemy session factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy database session for FastAPI requests."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
