from __future__ import annotations

from datetime import date
import json
import sys
from types import SimpleNamespace

from fastapi import BackgroundTasks
from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest

try:
    import main
except ImportError as exc:
    if "OllamaModelResponse" not in str(exc):
        raise
    import app.schemas.llm_settings as _llm_settings_schema

    class _CompatOllamaModelResponse(BaseModel):
        name: str = ""

    _llm_settings_schema.OllamaModelResponse = _CompatOllamaModelResponse
    import main
from app.core.config import get_settings
from app.core.task_dispatcher import (
    BackgroundTaskDispatcher,
    LambdaAsyncTaskDispatcher,
    get_task_dispatcher,
)
from app.db.session import SessionLocal
from app.models.document import Document, DocumentStatus
from app.models.plan import Plan, PlanStatus
from app.models.session import Session as StudySession
from app.models.session import SessionKind, SessionMaterial, SessionStatus
from app.models.quiz import Quiz


def test_get_task_dispatcher_defaults_to_background(monkeypatch):
    monkeypatch.setenv("TASK_DISPATCHER", "background")
    get_settings.cache_clear()
    try:
        dispatcher = get_task_dispatcher()
        assert isinstance(dispatcher, BackgroundTaskDispatcher)
    finally:
        get_settings.cache_clear()


def test_get_task_dispatcher_returns_lambda_async(monkeypatch):
    monkeypatch.setenv("TASK_DISPATCHER", "lambda_async")
    monkeypatch.setenv("LAMBDA_WORKER_FUNCTION_NAME", "studyai-worker")
    get_settings.cache_clear()
    try:
        dispatcher = get_task_dispatcher()
        assert isinstance(dispatcher, LambdaAsyncTaskDispatcher)
    finally:
        get_settings.cache_clear()


def test_background_dispatcher_enqueues_local_fn():
    seen: list[tuple[int, str]] = []

    def sample_fn(a: int, b: str) -> None:
        seen.append((a, b))

    bg = BackgroundTasks()
    BackgroundTaskDispatcher().dispatch("index_document", {"document_id": 1}, bg, sample_fn, 7, "ok")
    assert len(bg.tasks) == 1
    assert bg.tasks[0].func is sample_fn
    assert bg.tasks[0].args == (7, "ok")


def test_background_dispatcher_requires_background_tasks_and_local_fn():
    dispatcher = BackgroundTaskDispatcher()
    with pytest.raises(ValueError):
        dispatcher.dispatch("index_document", {"document_id": 1})


def test_lambda_dispatcher_invokes_boto3_lazily_with_event_payload(monkeypatch):
    calls: list[dict] = []

    class FakeLambdaClient:
        def invoke(self, **kwargs):
            calls.append(kwargs)
            return {"StatusCode": 202}

    fake_boto3 = SimpleNamespace(client=lambda service: FakeLambdaClient() if service == "lambda" else None)
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)

    dispatcher = LambdaAsyncTaskDispatcher("studyai-prod-worker")
    dispatcher.dispatch("generate_plan", {"plan_id": 42})

    assert len(calls) == 1
    assert calls[0]["FunctionName"] == "studyai-prod-worker"
    assert calls[0]["InvocationType"] == "Event"
    assert json.loads(calls[0]["Payload"].decode("utf-8")) == {
        "task": "generate_plan",
        "payload": {"plan_id": 42},
    }


def test_lambda_dispatcher_requires_function_name():
    dispatcher = LambdaAsyncTaskDispatcher("")
    with pytest.raises(ValueError):
        dispatcher.dispatch("index_document", {"document_id": 1})


def test_routes_dispatch_through_lambda_async(monkeypatch):
    invocations: list[dict] = []

    class FakeLambdaClient:
        def invoke(self, **kwargs):
            invocations.append(
                {
                    "function_name": kwargs["FunctionName"],
                    "invocation_type": kwargs["InvocationType"],
                    "body": json.loads(kwargs["Payload"].decode("utf-8")),
                }
            )
            return {"StatusCode": 202}

    fake_boto3 = SimpleNamespace(client=lambda service: FakeLambdaClient())
    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setenv("TASK_DISPATCHER", "lambda_async")
    monkeypatch.setenv("LAMBDA_WORKER_FUNCTION_NAME", "studyai-worker")
    get_settings.cache_clear()

    try:
        with TestClient(main.app) as client:
            upload = client.post(
                "/documents/upload",
                files={"file": ("notes.md", b"# Topic\n\nImportant study content for testing.", "text/markdown")},
            )
            assert upload.status_code == 201
            doc_id = upload.json()["id"]

            with SessionLocal() as db:
                doc = db.get(Document, doc_id)
                assert doc is not None
                doc.status = DocumentStatus.INDEXED
                db.commit()

            goal = client.post(
                "/goals",
                json={"goal_type": "LEARNING", "title": "Dispatcher Goal", "description": ""},
            )
            assert goal.status_code == 201
            goal_id = goal.json()["id"]

            plan_res = client.post(
                "/plans/generate",
                json={"goal_id": goal_id, "document_ids": [doc_id]},
            )
            assert plan_res.status_code == 202
            plan_id = plan_res.json()["id"]

            with SessionLocal() as db:
                plan = db.get(Plan, plan_id)
                assert plan is not None
                plan.status = PlanStatus.READY
                review_session = StudySession(
                    plan_id=plan_id,
                    order_index=1,
                    topic_name="Repaso",
                    kind=SessionKind.REVIEW,
                    scheduled_date=date(2026, 12, 5),
                    status=SessionStatus.PENDING,
                    review_points=[{"prompt": "point A", "answer": "A"}],
                )
                db.add(review_session)
                db.flush()
                db.add(SessionMaterial(session_id=review_session.id, content_markdown="Lesson", youtube_keywords=[]))
                db.add(Quiz(session_id=review_session.id))
                db.commit()
                review_id = review_session.id

            reinforce_res = client.post(f"/sessions/{review_id}/reinforcement")
            assert reinforce_res.status_code == 202

            client.delete(f"/plans/{plan_id}")
            client.delete(f"/documents/{doc_id}")
    finally:
        get_settings.cache_clear()

    assert [item["body"]["task"] for item in invocations] == [
        "index_document",
        "generate_plan",
        "generate_reinforcement",
    ]
    assert all(item["function_name"] == "studyai-worker" for item in invocations)
    assert all(item["invocation_type"] == "Event" for item in invocations)
    assert invocations[0]["body"]["payload"] == {"document_id": doc_id}
    assert invocations[1]["body"]["payload"] == {"plan_id": plan_id}
    assert invocations[2]["body"]["payload"]["session_id"] == review_id
    assert invocations[2]["body"]["payload"]["user_id"] == 1
