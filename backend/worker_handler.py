"""AWS Lambda entrypoint for asynchronous background worker tasks."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
import json
from typing import Any

from sqlalchemy import update

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.plan import Plan
from app.models.session import Session as StudySession
from app.repositories.quiz_repository import QuizRepository
from app.services.ai_charge import AiCharge
from app.services.document_service import index_document_task, recover_interrupted_documents
from app.services.plan_service import generate_plan_task, recover_interrupted_plans
from app.services.reinforcement_service import generate_reinforcement_task, recover_interrupted_reinforcements

configure_logging(get_settings().LOG_LEVEL)
logger = get_logger(__name__)

_STALE_AFTER = timedelta(minutes=15)
_TASK_ROWS = {
    "index_document": (Document, "document_id"),
    "generate_plan": (Plan, "plan_id"),
    "generate_reinforcement": (StudySession, "session_id"),
}


def _recover_stale_tasks(task_name: str, payload: dict[str, Any]) -> None:
    model, key = _TASK_ROWS[task_name]
    try:
        with SessionLocal() as db:
            db.execute(update(model).where(model.id == int(payload[key])).values(updated_at=datetime.now(timezone.utc)))
            db.commit()
            before = datetime.now(timezone.utc) - _STALE_AFTER
            recover_interrupted_documents(db, before)
            recover_interrupted_plans(db, before)
            recover_interrupted_reinforcements(db, before)
            QuizRepository(db).recover_interrupted_grading(before)
    except Exception:  # noqa: BLE001
        logger.warning("Could not recover stale tasks", exc_info=True)


def _run_index_document(payload: dict[str, Any]) -> None:
    index_document_task(int(payload["document_id"]))


def _run_generate_plan(payload: dict[str, Any]) -> None:
    generate_plan_task(int(payload["plan_id"]))


def _run_generate_reinforcement(payload: dict[str, Any]) -> None:
    raw = payload.get("spent")
    if isinstance(raw, dict):
        spent = AiCharge(int(raw["ledger_id"]))
    else:
        spent = date.fromisoformat(raw) if raw else None
    generate_reinforcement_task(
        int(payload["session_id"]),
        int(payload["user_id"]),
        spent,
        payload.get("run_token"),
    )


_TASK_HANDLERS: dict[str, Callable[[dict[str, Any]], None]] = {
    "index_document": _run_index_document,
    "generate_plan": _run_generate_plan,
    "generate_reinforcement": _run_generate_reinforcement,
}


def handler(event: dict[str, Any] | str, context: Any = None) -> dict[str, str]:
    """Execute one asynchronous StudyAI task sent by ``LambdaAsyncTaskDispatcher``."""
    data = json.loads(event) if isinstance(event, str) else event
    if not isinstance(data, dict):
        raise ValueError("Worker event must be a JSON object.")
    task_name = data.get("task")
    if not isinstance(task_name, str) or task_name not in _TASK_HANDLERS:
        raise ValueError(f"Unknown worker task: {task_name}")
    payload = data.get("payload")
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValueError("Worker payload must be a JSON object.")
    _recover_stale_tasks(task_name, payload)
    _TASK_HANDLERS[task_name](payload)
    return {"status": "ok", "task": task_name}
