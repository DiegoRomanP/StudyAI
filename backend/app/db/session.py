"""SQLAlchemy engine, session factory and FastAPI dependency."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import Settings, get_settings


def build_engine_options(settings: Settings) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return SQLAlchemy ``connect_args`` and pool options for ``settings``."""
    if settings.DATABASE_URL.startswith("sqlite"):
        return {"check_same_thread": False, "timeout": 30}, {}
    if settings.DB_POOL_MODE == "null" or settings.RUNNING_IN_LAMBDA:
        return {"prepare_threshold": None}, {"poolclass": NullPool}
    if settings.DB_POOL_MODE == "small":
        return {}, {"pool_pre_ping": True, "pool_size": 2, "max_overflow": 2}
    return {}, {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 5}


_settings = get_settings()
_is_sqlite = _settings.DATABASE_URL.startswith("sqlite")
_connect_args, _pool_args = build_engine_options(_settings)

engine = create_engine(
    _settings.DATABASE_URL,
    connect_args=_connect_args,
    future=True,
    **_pool_args,
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record) -> None:
        # WAL lets the 3 s plan polling read while a generation step commits.
        # foreign_keys stays off on purpose: delete_plan cleans up reviews by hand.
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Iterator[Session]:
    """Yield a request-scoped session, guaranteed to close afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
