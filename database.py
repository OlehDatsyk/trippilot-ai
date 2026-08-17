"""
TripPilot AI - Database Engine & Session Management
======================================================
Uses SQLAlchemy so the same models work against SQLite locally and
PostgreSQL in production (Render/Railway) simply by changing DATABASE_URL.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from config import get_settings

settings = get_settings()

# SQLite requires this connect_arg when used with multiple threads (FastAPI).
_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
# An in-memory SQLite database (used in tests) only persists for the
# lifetime of a single connection unless the pool shares one connection
# across the whole process - StaticPool does exactly that.
_engine_kwargs = {}
if ":memory:" in settings.database_url:
    _engine_kwargs["poolclass"] = StaticPool

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
    **_engine_kwargs,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""
    pass


def init_db() -> None:
    """Create all tables if they do not already exist."""
    import models  # noqa: F401  (ensures models are registered on Base.metadata)
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session() -> Generator[Session, None, None]:
    """Context manager for use outside of FastAPI request handlers."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
