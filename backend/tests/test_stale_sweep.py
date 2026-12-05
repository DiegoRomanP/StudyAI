"""Lambda has no startup recovery: the worker fails whatever has been silent longer than a Lambda can live."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

import worker_handler
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.models.document import Document, DocumentStatus
from app.models.goal import Goal, GoalType
from app.models.plan import Plan, PlanStatus
from app.models.quiz import Quiz
from app.models.session import ReinforcementStatus
from app.models.session import Session as StudySession


def _rows(db) -> list:
    goal = Goal(user_id=1, goal_type=GoalType.LEARNING, title="Barrido")
    db.add(goal)
    db.flush()
    plan = Plan(user_id=1, goal_id=goal.id, status=PlanStatus.PROCESSING)
    db.add(plan)
    db.flush()
    session = StudySession(plan_id=plan.id, topic_name="T", reinforcement_status=ReinforcementStatus.PROCESSING)
    db.add(session)
    db.flush()
    quiz = Quiz(session_id=session.id, assessment_state="grading")
    document = Document(user_id=1, filename="a.md", file_type="md", status=DocumentStatus.PENDING)
    db.add_all([quiz, document])
    db.commit()
    return [plan, session, quiz, document]


def _age(db, rows, minutes) -> None:
    for row in rows:
        value = None if minutes is None else datetime.now(timezone.utc) - timedelta(minutes=minutes)
        db.execute(update(type(row)).where(type(row).id == row.id).values(updated_at=value))
    db.commit()


def _states(rows) -> tuple:
    with SessionLocal() as db:
        plan, session, quiz, document = [db.get(type(row), row.id) for row in rows]
        return plan.status, session.reinforcement_status, quiz.assessment_state, document.status


ALIVE = (PlanStatus.PROCESSING, ReinforcementStatus.PROCESSING, "grading", DocumentStatus.PENDING)
SWEPT = (PlanStatus.FAILED, ReinforcementStatus.FAILED, "open", DocumentStatus.FAILED)


@pytest.mark.parametrize(("minutes", "expected"), [(16, SWEPT), (None, SWEPT), (14, ALIVE)])
def test_worker_fails_only_tasks_silent_for_more_than_15_minutes(monkeypatch, minutes, expected):
    init_db()
    with SessionLocal() as db:
        rows = _rows(db)
        _age(db, rows, minutes)
    monkeypatch.setattr(worker_handler, "generate_plan_task", lambda plan_id: None)

    worker_handler.handler({"task": "generate_plan", "payload": {"plan_id": 0}})

    assert _states(rows) == expected


@pytest.mark.parametrize(
    ("task", "index", "task_fn", "payload"),
    [
        ("generate_plan", 0, "generate_plan_task", "plan_id"),
        ("generate_reinforcement", 1, "generate_reinforcement_task", "session_id"),
        ("index_document", 3, "index_document_task", "document_id"),
    ],
)
def test_worker_never_sweeps_the_task_it_is_about_to_run(monkeypatch, task, index, task_fn, payload):
    init_db()
    with SessionLocal() as db:
        rows = _rows(db)
        _age(db, rows, 16)
    seen = []
    monkeypatch.setattr(worker_handler, task_fn, lambda *args: seen.append(_states(rows)[index]))

    worker_handler.handler({"task": task, "payload": {payload: rows[index].id, "user_id": 1}})

    assert seen == [ALIVE[index]]
