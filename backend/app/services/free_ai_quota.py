"""Daily limit on the included free-tier AI: ``FREE_AI_DAILY_LIMIT`` uses per user.

A "use" is one plan generation (``2 + N`` LLM calls) or one AI reinforcement of a review (1 call).
It is spent when the work is requested and given back if it fails, so a provider outage never
burns the learner's day.
Days follow UTC, like every other timestamp in the app.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DailyLimitError
from app.llm.factory import resolve_llm_provider
from app.models.free_ai_usage import FreeAiUsage

_LIMIT_MESSAGE = (
    "Ya usaste tus {limit} usos gratis de hoy. Conecta tu propia IA en «Conectar IA» "
    "o vuelve mañana."
)


@dataclass(frozen=True)
class FreeAiStatus:
    limit: int
    used: int

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)


def uses_free_ai(db: Session, user_id: int) -> bool:
    """Whether the next generation for this learner runs on the included free-tier AI."""
    if get_settings().is_saas:  # saas bills credits (CreditService), never the daily free quota
        return False
    resolution = resolve_llm_provider(db, user_id)
    resolution.provider.close()
    return resolution.runtime.bundled


def utc_today() -> date:
    return datetime.now(timezone.utc).date()


_ASSISTANT_LIMIT_MESSAGE = (
    "Ya usaste tus {limit} mensajes gratis del asistente de hoy. Conecta tu propia IA en "
    "«Conectar IA» o vuelve mañana."
)
_SAAS_ASSISTANT_LIMIT_MESSAGE = "Ya usaste tus {limit} mensajes del asistente de hoy. Vuelve mañana."
_GRADING_LIMIT_MESSAGE = (
    "Ya usaste tus {limit} correcciones con IA gratis de hoy. Conecta tu propia IA en "
    "«Conectar IA» o vuelve mañana."
)
_SAAS_GRADING_LIMIT_MESSAGE = "Ya usaste tus {limit} correcciones con IA de hoy. Vuelve mañana."


class FreeAiQuota:
    """Plan/reinforcement uses by default; ``assistant=True`` counts study-assistant messages."""

    def __init__(self, db: Session, *, assistant: bool = False) -> None:
        self.db = db
        settings = get_settings()
        self.limit = settings.FREE_AI_ASSISTANT_DAILY_LIMIT if assistant else settings.FREE_AI_DAILY_LIMIT
        self._column = FreeAiUsage.assistant_uses if assistant else FreeAiUsage.uses
        assistant_message = _SAAS_ASSISTANT_LIMIT_MESSAGE if settings.is_saas else _ASSISTANT_LIMIT_MESSAGE
        self._message = assistant_message if assistant else _LIMIT_MESSAGE
        self._code = "FREE_AI_ASSISTANT_LIMIT" if assistant else "FREE_AI_DAILY_LIMIT"

    def _row(self, user_id: int) -> FreeAiUsage | None:
        return self.db.scalar(
            select(FreeAiUsage).where(
                FreeAiUsage.user_id == user_id, FreeAiUsage.usage_date == utc_today()
            )
        )

    def status(self, user_id: int) -> FreeAiStatus:
        row = self._row(user_id)
        return FreeAiStatus(limit=self.limit, used=getattr(row, self._column.key) if row else 0)

    def consume(self, user_id: int) -> date:
        """Spend one use or raise ``DailyLimitError``; returns the UTC day it was spent on.

        The increment is atomic in SQL. Keep the returned day to refund that same day.
        """
        return self._consume_column(user_id, self._column, self.limit, self._message, self._code)

    def refund(self, user_id: int, day: date | None = None) -> None:
        """Give one use back on ``day`` (today by default), the day it was spent."""
        self._refund_column(user_id, self._column, day)

    def consume_grading(self, user_id: int) -> date:
        settings = get_settings()
        limit = getattr(settings, "FREE_AI_GRADING_DAILY_LIMIT", 30)
        message = _SAAS_GRADING_LIMIT_MESSAGE if settings.is_saas else _GRADING_LIMIT_MESSAGE
        return self._consume_column(
            user_id, FreeAiUsage.grading_uses, limit, message, "FREE_AI_GRADING_LIMIT"
        )

    def refund_grading(self, user_id: int, day: date | None = None) -> None:
        self._refund_column(user_id, FreeAiUsage.grading_uses, day)

    def _consume_column(self, user_id: int, column, limit: int, message: str, code: str) -> date:
        today = utc_today()
        if self._row(user_id) is None:
            try:
                self.db.add(FreeAiUsage(user_id=user_id, usage_date=today, uses=0))
                self.db.commit()
            except IntegrityError:
                self.db.rollback()
        spent = self.db.execute(
            update(FreeAiUsage)
            .where(
                FreeAiUsage.user_id == user_id,
                FreeAiUsage.usage_date == today,
                column < limit,
            )
            .values({column: column + 1})
        )
        self.db.commit()
        if spent.rowcount == 0:
            raise DailyLimitError(message.format(limit=limit), code=code)
        return today

    def _refund_column(self, user_id: int, column, day: date | None = None) -> None:
        self.db.execute(
            update(FreeAiUsage)
            .where(
                FreeAiUsage.user_id == user_id,
                FreeAiUsage.usage_date == (day or utc_today()),
                column > 0,
            )
            .values({column: column - 1})
        )
        self.db.commit()
