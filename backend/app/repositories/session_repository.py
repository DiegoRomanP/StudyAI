"""Session persistence."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.session import Session as StudySession
from app.repositories.base import BaseRepository


class SessionRepository(BaseRepository[StudySession]):
    model = StudySession

    def find_by_id(self, entity_id: int) -> StudySession | None:
        stmt = (
            select(StudySession)
            .options(joinedload(StudySession.plan), joinedload(StudySession.material))
            .where(StudySession.id == entity_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()
