from __future__ import annotations

import io
import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

import main
from app.core import task_slots
from app.core.exceptions import LLMError
from app.db.session import SessionLocal, engine
from app.llm.mock_provider import MockLLMProvider
from app.models.plan import Plan
from app.models.session import Session as StudySession
from app.models.session import SessionMaterial
from app.services import plan_service


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


class _Scripted(MockLLMProvider):
    def __init__(self, hook=None, *, requires_pacing: bool = False) -> None:
        super().__init__()
        self.hook = hook
        self.requires_request_pacing = requires_pacing
        self.calls: list[tuple[str, str | None]] = []

    def complete(self, *, kind, context=None, **kwargs):
        topic = (context or {}).get("topic")
        self.calls.append((kind, topic))
        if self.hook is not None:
            override = self.hook(self, kind, topic)
            if override is not None:
                return override
        return super().complete(kind=kind, context=context, **kwargs)


def _create_goal_and_doc(client: TestClient, title: str) -> tuple[int, int]:
    goal_id = client.post(
        "/goals", json={"goal_type": "LEARNING", "title": title, "description": ""}
    ).json()["id"]
    md = (
        "# Fundamentos\n\n"
        "Conceptos de algebra, geometria, calculo, matrices, vectores, "
        "derivadas, integrales y estadistica descriptiva. " * 100
    )
    files = {"file": (f"{title}.md", io.BytesIO(md.encode()), "text/markdown")}
    doc_id = client.post("/documents/upload", files=files).json()["id"]
    assert client.get(f"/documents/{doc_id}").json()["status"] == "INDEXED"
    return goal_id, doc_id


def test_mid_generation_exposes_session1_ready_and_guards_pending_sessions(client, monkeypatch):
    goal_id, doc_id = _create_goal_and_doc(client, "Plan incremental mid-generation")
    session1_ready = threading.Event()
    allow_session2 = threading.Event()
    session_content_calls = 0

    def pause_before_second_session(provider, kind, topic):
        nonlocal session_content_calls
        if kind == "session_content":
            session_content_calls += 1
            if session_content_calls == 2:
                session1_ready.set()
                assert allow_session2.wait(timeout=10)
        return None

    provider = _Scripted(pause_before_second_session)
    monkeypatch.setattr(plan_service, "get_llm_provider", lambda *_: provider)

    scheduled_plan_ids: list[int] = []

    def defer_task(_user_id, fn, plan_id, *args, **kwargs):
        scheduled_plan_ids.append(plan_id)

    monkeypatch.setattr(task_slots, "run", defer_task)

    gen_resp = client.post("/plans/generate", json={"goal_id": goal_id, "document_ids": [doc_id]})
    assert gen_resp.status_code == 202
    plan_id = gen_resp.json()["id"]
    assert scheduled_plan_ids == [plan_id]

    worker = threading.Thread(target=plan_service.generate_plan_task, args=(plan_id,))
    worker.start()
    try:
        assert session1_ready.wait(timeout=10)

        mid_plan = client.get(f"/plans/{plan_id}").json()
        assert mid_plan["status"] == "PROCESSING"
        assert len(mid_plan["sessions"]) >= 3
        assert mid_plan["sessions"][0]["content_ready"] is True
        assert all(s["content_ready"] is False for s in mid_plan["sessions"][1:])

        s1_id = mid_plan["sessions"][0]["id"]
        s2_id = mid_plan["sessions"][1]["id"]

        s1_detail = client.get(f"/sessions/{s1_id}").json()
        s2_detail = client.get(f"/sessions/{s2_id}").json()
        assert s1_detail["content_ready"] is True
        assert s2_detail["content_ready"] is False

        complete_s2 = client.post(f"/sessions/{s2_id}/complete", json={"flashcard_qualities": {}})
        assert complete_s2.status_code == 409
        assert complete_s2.json()["code"] == "CONTENT_NOT_READY"

        ask_s2 = client.post(
            f"/sessions/{s2_id}/assistant",
            json={"mode": "STUDY", "message": "¿Qué es esto?"},
        )
        assert ask_s2.status_code == 409
        assert ask_s2.json()["code"] == "CONTENT_NOT_READY"

        complete_s1 = client.post(f"/sessions/{s1_id}/complete", json={"flashcard_qualities": {}})
        assert complete_s1.status_code == 200
        assert complete_s1.json()["status"] == "COMPLETED"
    finally:
        allow_session2.set()
        worker.join(timeout=10)

    final_plan = client.get(f"/plans/{plan_id}").json()
    assert final_plan["status"] == "READY"
    assert all(s["content_ready"] is True for s in final_plan["sessions"])
    assert final_plan["sessions"][0]["status"] == "COMPLETED"


def test_v2_content_ready_requires_lesson_blocks(client):
    goal_id, doc_id = _create_goal_and_doc(client, "Plan v2 content_ready")
    resp = client.post(
        "/plans/generate",
        json={"goal_id": goal_id, "document_ids": [doc_id], "content_version": 2},
    )
    assert resp.status_code == 202
    plan_id = resp.json()["id"]
    plan_data = client.get(f"/plans/{plan_id}").json()
    assert plan_data["status"] == "READY"
    assert all(s["content_ready"] is True for s in plan_data["sessions"])

    with SessionLocal() as db:
        plan = db.get(Plan, plan_id)
        session = StudySession(plan_id=plan.id, order_index=99, topic_name="Pending v2")
        db.add(session)
        db.flush()
        assert session.content_ready is False

        material = SessionMaterial(session_id=session.id, content_markdown="x", lesson_blocks=None)
        db.add(material)
        db.flush()
        db.refresh(session)
        assert session.content_ready is False

        material.lesson_blocks = [{"id": "b1", "kind": "explanation", "content_markdown": "ok"}]
        db.flush()
        db.refresh(session)
        assert session.content_ready is True
        db.rollback()


def test_failure_at_session_3_keeps_1_and_2_ready_and_resume_completes_only_3_to_n(client, monkeypatch):
    goal_id, doc_id = _create_goal_and_doc(client, "Plan fallo sesion 3")
    content_calls_first_run = 0

    def fail_third_session(provider, kind, topic):
        nonlocal content_calls_first_run
        if kind == "session_content":
            content_calls_first_run += 1
            if content_calls_first_run >= 3:
                raise LLMError("fallo temporal", code="LLM_OUTPUT_LIMIT")
        return None

    monkeypatch.setattr(plan_service, "get_llm_provider", lambda *_: _Scripted(fail_third_session))
    gen_resp = client.post("/plans/generate", json={"goal_id": goal_id, "document_ids": [doc_id]})
    assert gen_resp.status_code == 202
    plan_id = gen_resp.json()["id"]

    failed_plan = client.get(f"/plans/{plan_id}").json()
    assert failed_plan["status"] == "FAILED"
    total_sessions = len(failed_plan["sessions"])
    assert total_sessions >= 3
    assert failed_plan["sessions"][0]["content_ready"] is True
    assert failed_plan["sessions"][1]["content_ready"] is True
    assert all(s["content_ready"] is False for s in failed_plan["sessions"][2:])

    s1_id = failed_plan["sessions"][0]["id"]
    assert client.post(f"/sessions/{s1_id}/complete", json={"flashcard_qualities": {}}).status_code == 200

    resume_provider = _Scripted()
    monkeypatch.setattr(plan_service, "get_llm_provider", lambda *_: resume_provider)
    resume_resp = client.post(f"/plans/{plan_id}/resume")
    assert resume_resp.status_code == 202

    resumed_plan = client.get(f"/plans/{plan_id}").json()
    assert resumed_plan["status"] == "READY"
    assert all(s["content_ready"] is True for s in resumed_plan["sessions"])
    assert [kind for kind, _ in resume_provider.calls] == ["session_content"] * (total_sessions - 2)


def test_list_plans_query_count_is_constant(client):
    def count_selects() -> int:
        queries: list[str] = []

        def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                queries.append(statement)

        event.listen(engine, "before_cursor_execute", before_cursor_execute)
        try:
            resp = client.get("/plans")
            assert resp.status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", before_cursor_execute)
        return len(queries)

    goal_id, doc_id = _create_goal_and_doc(client, "Plan query count 1")
    client.post("/plans/generate", json={"goal_id": goal_id, "document_ids": [doc_id]})
    count_with_one_more = count_selects()

    for idx in range(2, 4):
        g_id, d_id = _create_goal_and_doc(client, f"Plan query count {idx}")
        client.post("/plans/generate", json={"goal_id": g_id, "document_ids": [d_id]})

    count_with_three_more = count_selects()
    assert count_with_three_more == count_with_one_more


def test_pacing_runs_before_next_call_not_before_session1_commit_or_after_last_call(client, monkeypatch):
    goal_id, doc_id = _create_goal_and_doc(client, "Plan pacing order")
    events: list[tuple[str, str]] = []

    def record_call(provider, kind, topic):
        events.append(("llm", kind))
        return None

    provider = _Scripted(record_call, requires_pacing=True)
    monkeypatch.setattr(plan_service, "get_llm_provider", lambda *_: provider)
    monkeypatch.setattr(plan_service, "get_settings", lambda: _settings_with_pacing())
    monkeypatch.setattr(plan_service.time, "sleep", lambda seconds: events.append(("sleep", str(seconds))))

    original_set_progress = plan_service._Generator._set_progress

    def tracked_set_progress(self, plan_id, stage, done, total):
        original_set_progress(self, plan_id, stage, done, total)
        events.append(("commit", f"{stage.value}:{done}/{total}"))

    monkeypatch.setattr(plan_service._Generator, "_set_progress", tracked_set_progress)

    gen_resp = client.post("/plans/generate", json={"goal_id": goal_id, "document_ids": [doc_id]})
    assert gen_resp.status_code == 202
    plan_id = gen_resp.json()["id"]
    plan_data = client.get(f"/plans/{plan_id}").json()
    assert plan_data["status"] == "READY"

    num_sessions = len(plan_data["sessions"])
    llm_indices = [i for i, (kind, _) in enumerate(events) if kind == "llm"]
    sleep_indices = [i for i, (kind, _) in enumerate(events) if kind == "sleep"]

    assert len(llm_indices) == 2 + num_sessions
    assert len(sleep_indices) == (2 + num_sessions) - 1
    assert sleep_indices[0] > llm_indices[0]
    assert events[-1][0] != "sleep"

    first_session_commit = events.index(("commit", f"CONTENT:1/{num_sessions}"))
    first_session_llm = [i for i, e in enumerate(events) if e == ("llm", "session_content")][0]
    assert not any(e[0] == "sleep" for e in events[first_session_llm + 1 : first_session_commit])


def _settings_with_pacing():
    from app.core.config import get_settings

    base = get_settings()
    return base.model_copy(update={"LLM_REQUEST_PACING_SECONDS": 2.0})
