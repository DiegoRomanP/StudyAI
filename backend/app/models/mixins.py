"""Reusable column mixins."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import ColumnElement, or_, true
from sqlalchemy.orm import Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    """Adds a ``created_at`` column populated on insert (UTC)."""

    created_at: Mapped[datetime] = mapped_column(default=_utcnow, nullable=False)


class ActivityMixin:
    """``updated_at`` bumped on every write; NULL on rows older than the column."""

    updated_at: Mapped[datetime | None] = mapped_column(default=_utcnow, onupdate=_utcnow, nullable=True)

    @classmethod
    def stale(cls, before: datetime | None) -> ColumnElement[bool]:
        return true() if before is None else or_(cls.updated_at.is_(None), cls.updated_at < before)
