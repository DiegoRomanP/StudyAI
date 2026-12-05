"""Task dispatch strategy for background execution in local vs AWS Lambda."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from fastapi import BackgroundTasks

from app.core.config import get_settings


class TaskDispatcher(ABC):
    """Dispatches asynchronous domain tasks to an execution backend."""

    @abstractmethod
    def dispatch(
        self,
        task_name: str,
        payload: dict[str, Any],
        background_tasks: BackgroundTasks | None = None,
        local_fn: Callable[..., Any] | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Schedule ``task_name`` with ``payload`` for asynchronous execution."""


class BackgroundTaskDispatcher(TaskDispatcher):
    """In-process dispatcher backed by FastAPI ``BackgroundTasks``."""

    def dispatch(
        self,
        task_name: str,
        payload: dict[str, Any],
        background_tasks: BackgroundTasks | None = None,
        local_fn: Callable[..., Any] | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        if background_tasks is None or local_fn is None:
            raise ValueError("BackgroundTaskDispatcher requires background_tasks and local_fn.")
        background_tasks.add_task(local_fn, *args, **kwargs)


class LambdaAsyncTaskDispatcher(TaskDispatcher):
    """Asynchronous AWS Lambda dispatcher using ``InvocationType='Event'``."""

    def __init__(self, function_name: str) -> None:
        self._function_name = function_name.strip()

    def dispatch(
        self,
        task_name: str,
        payload: dict[str, Any],
        background_tasks: BackgroundTasks | None = None,
        local_fn: Callable[..., Any] | None = None,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        if not self._function_name:
            raise ValueError("LAMBDA_WORKER_FUNCTION_NAME must be set when TASK_DISPATCHER=lambda_async.")
        import boto3

        client = boto3.client("lambda")
        body = json.dumps({"task": task_name, "payload": payload}).encode("utf-8")
        response = client.invoke(
            FunctionName=self._function_name,
            InvocationType="Event",
            Payload=body,
        )
        status_code = response.get("StatusCode") if isinstance(response, dict) else None
        if isinstance(status_code, int) and status_code >= 400:
            raise RuntimeError(f"Lambda worker invocation failed with status {status_code}.")


def get_task_dispatcher() -> TaskDispatcher:
    """Return the configured ``TaskDispatcher`` strategy."""
    settings = get_settings()
    if settings.TASK_DISPATCHER == "lambda_async":
        return LambdaAsyncTaskDispatcher(settings.LAMBDA_WORKER_FUNCTION_NAME)
    if settings.TASK_DISPATCHER == "background":
        return BackgroundTaskDispatcher()
    raise ValueError(f"Unsupported TASK_DISPATCHER: {settings.TASK_DISPATCHER}")
