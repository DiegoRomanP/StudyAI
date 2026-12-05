"""AWS Lambda entrypoint for asynchronous background worker tasks."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
import json
from typing import Any

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services.document_service import index_document_task
from app.services.plan_service import generate_plan_task
from app.services.reinforcement_service import generate_reinforcement_task

configure_logging(get_settings().LOG_LEVEL)


def _deserialize_spent(raw: Any) -> Any:
    if raw is None:
        return None
    if isinstance(raw, str):
        return date.fromisoformat(raw)
    if isinstance(raw, dict) and "ledger_id" in raw:
        from app.services.ai_charge import AiCharge

        return AiCharge(int(raw["ledger_id"]))
    raise ValueError("Unsupported spent payload for generate_reinforcement.")


def _run_index_document(payload: dict[str, Any]) -> None:
    index_document_task(int(payload["document_id"]))


def _run_generate_plan(payload: dict[str, Any]) -> None:
    generate_plan_task(int(payload["plan_id"]))


def _run_generate_reinforcement(payload: dict[str, Any]) -> None:
    spent = _deserialize_spent(payload.get("spent"))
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
    _TASK_HANDLERS[task_name](payload)
    return {"status": "ok", "task": task_name}
