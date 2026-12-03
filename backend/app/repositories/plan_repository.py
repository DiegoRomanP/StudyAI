"""Plan persistence."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import load_only, selectinload

from app.models.plan import Plan
from app.models.session import Session as StudySession
from app.models.session import SessionMaterial
from app.repositories.base import BaseRepository


def _plan_load_options():
    return (
        selectinload(Plan.topics),
        selectinload(Plan.sessions)
        .selectinload(StudySession.material)
        .load_only(SessionMaterial.id, SessionMaterial.session_id, SessionMaterial.lesson_blocks),
    )


class PlanRepository(BaseRepository[Plan]):
    model = Plan

    def find_by_id(self, entity_id: int) -> Plan | None:
        stmt = select(Plan).options(*_plan_load_options()).where(Plan.id == entity_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_for_user(self, user_id: int) -> list[Plan]:
        stmt = (
            select(Plan)
            .options(*_plan_load_options())
            .where(Plan.user_id == user_id)
            .order_by(Plan.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())
