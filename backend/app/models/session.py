"""Study Session and its generated material."""

from __future__ import annotations

import enum
from datetime import date, datetime

from sqlalchemy import Enum, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import ActivityMixin, TimestampMixin


class SessionStatus(str, enum.Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"


class SessionKind(str, enum.Enum):
    NEW = "NEW"          # first time the topic is studied
    REVIEW = "REVIEW"    # created after an exam to reinforce the topic


class ReinforcementStatus(str, enum.Enum):
    NONE = "NONE"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class Session(ActivityMixin, TimestampMixin, Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"), index=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    topic_name: Mapped[str] = mapped_column(String(255))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=25)
    # Ebbinghaus offset in days from plan creation (1, 3, 7, 14, 30...).
    review_offset_days: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[SessionStatus] = mapped_column(
        Enum(SessionStatus), default=SessionStatus.PENDING
    )
    completed_at: Mapped[datetime | None] = mapped_column(default=None, nullable=True)
    kind: Mapped[SessionKind] = mapped_column(
        Enum(SessionKind, native_enum=False, length=16), default=SessionKind.NEW
    )
    # Soft link to PlanTopic (no FK: the plan cascade already removes both).
    topic_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    scheduled_date: Mapped[date | None] = mapped_column(nullable=True)
    # [{"prompt", "answer"}] of the questions failed in the exam that created a REVIEW.
    review_points: Mapped[list[dict] | None] = mapped_column(JSON, default=list)
    reinforcement_status: Mapped[ReinforcementStatus] = mapped_column(
        Enum(ReinforcementStatus, native_enum=False, length=16),
        default=ReinforcementStatus.NONE,
    )
    reinforcement_error: Mapped[str] = mapped_column(String(1024), default="")
    reinforcement_run_token: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reinforcement_charge_ledger_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    plan = relationship("Plan", back_populates="sessions")
    material = relationship(
        "SessionMaterial",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    quiz = relationship(
        "Quiz",
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    # Read-only: results are owned (and deleted) through Quiz. Newest first.
    quiz_results = relationship(
        "QuizResult",
        viewonly=True,
        lazy="selectin",
        order_by="(QuizResult.created_at.desc(), QuizResult.id.desc())",
    )

    @property
    def last_result(self):
        """The latest graded attempt, or None if the test was never submitted."""
        return self.quiz_results[0] if self.quiz_results else None

    @property
    def content_ready(self) -> bool:
        if self.material is None:
            return False
        if self.plan is not None and self.plan.content_version == 2:
            return self.material.lesson_blocks is not None
        return True


class SessionMaterial(Base):
    __tablename__ = "session_materials"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    content_markdown: Mapped[str] = mapped_column(Text, default="")
    # Keywords the frontend turns into YouTube *search* URLs (never raw LLM URLs).
    youtube_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Versioned v2 content is additive; legacy Markdown/keywords remain unchanged.
    pedagogy_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    lesson_blocks: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)

    session = relationship("Session", back_populates="material")
