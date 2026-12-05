from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

import main
from app.core.config import get_settings
from app.core.exceptions import LLMError
from app.db.session import SessionLocal
from app.llm.factory import resolve_llm_provider
from app.llm.gemini_provider import GeminiProvider
from app.llm.mock_provider import MockLLMProvider
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.unavailable_provider import UnavailableLLMProvider
from app.models.credit_ledger import CreditLedger
from app.models.llm_credential import LLMProviderName
from app.models.plan import Plan, PlanStatus
from app.models.user import User
from app.services import plan_service
from app.services.plan_service import _refund_plan_use, recover_interrupted_plans
from tests.helpers import indexed_doc

USER_ID = 1


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        c.post("/llm-settings/deactivate-all")
        yield c


@pytest.fixture(autouse=True)
def _clean_credits():
    def clean():
        with SessionLocal() as db:
            db.execute(CreditLedger.__table__.delete())
            user = db.get(User, USER_ID)
            if user is not None:
                user.credit_balance = 0
            db.commit()

    clean()
    yield
    clean()


@pytest.fixture
def saas(monkeypatch):
    settings = get_settings()
    for name, value in {
        "DEPLOYMENT_MODE": "saas", "GEMINI_API_KEY": "AIza-server-test", "ANTHROPIC_API_KEY": "",
        "DEEPSEEK_API_KEY": "", "LLM_REQUEST_PACING_SECONDS": 0,
        "FREE_MAX_ACTIVE_GOALS_PER_USER": 1000, "FREE_MAX_DOCUMENTS_PER_USER": 1000,
    }.items():
        monkeypatch.setattr(settings, name, value)
    mock = MockLLMProvider()
    monkeypatch.setattr(GeminiProvider, "complete", lambda self, **kwargs: mock.complete(**kwargs))
    return settings


def set_credits(n: int) -> None:
    with SessionLocal() as db:
        db.get(User, USER_ID).credit_balance = n
        db.commit()


def credits() -> int:
    with SessionLocal() as db:
        return db.execute(select(User.credit_balance).where(User.id == USER_ID)).scalar_one()


def ledger_rows() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(CreditLedger))


def resolve(prepaid=None):
    with SessionLocal() as db:
        return resolve_llm_provider(db, USER_ID, prepaid)


def test_saas_with_credits_uses_the_server_gemini_key(client, saas):
    set_credits(1)

    resolution = resolve()

    assert isinstance(resolution.provider, GeminiProvider)
    runtime = client.get("/llm-settings/runtime").json()
    assert (runtime["source"], runtime["provider"], runtime["bundled"], runtime["free_ai"]) == (
        "ENV", "GEMINI", True, None,
    )


def test_saas_without_credits_or_server_key_is_unavailable(client, saas, monkeypatch):
    assert isinstance(resolve().provider, UnavailableLLMProvider)
    set_credits(5)
    monkeypatch.setattr(saas, "GEMINI_API_KEY", "  ")

    assert isinstance(resolve().provider, UnavailableLLMProvider)
    assert isinstance(resolve(True).provider, UnavailableLLMProvider)
    assert client.get("/llm-settings/runtime").json()["source"] == "UNAVAILABLE"


def test_prepaid_decides_over_the_balance(client, saas):
    assert isinstance(resolve(True).provider, GeminiProvider)
    set_credits(5)
    assert isinstance(resolve(False).provider, UnavailableLLMProvider)


def test_self_hosted_without_env_stays_in_demo_mode(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "GEMINI_API_KEY", "AIza-server-test")
    set_credits(5)

    assert isinstance(resolve().provider, MockLLMProvider)


def test_config_reports_free_credits(client, saas, monkeypatch):
    config = client.get("/config").json()
    assert (config["free_credits_enabled"], config["signup_bonus_credits"]) == (True, 10)

    monkeypatch.setattr(saas, "GEMINI_API_KEY", "")
    config = client.get("/config").json()
    assert (config["free_credits_enabled"], config["signup_bonus_credits"]) == (False, 0)


@pytest.fixture
def created_plans(client):
    plan_ids: list[int] = []
    yield plan_ids
    for plan_id in plan_ids:
        client.delete(f"/plans/{plan_id}")


def _body(client) -> dict:
    goal = client.post("/goals", json={"goal_type": "LEARNING", "title": "Créditos", "description": ""}).json()
    return {"goal_id": goal["id"], "document_ids": [indexed_doc(client)]}


def _generate(client, body, created_plans, **kwargs):
    response = client.post("/plans/generate", json=body, **kwargs)
    if response.status_code == 202:
        created_plans.append(response.json()["id"])
    return response


def _status(client, plan_id) -> dict:
    return client.get(f"/plans/{plan_id}").json()


def reasons(reference_id: int) -> list[str]:
    with SessionLocal() as db:
        return [
            reason.value
            for reason in db.scalars(
                select(CreditLedger.reason)
                .where(CreditLedger.reference_id == reference_id)
                .order_by(CreditLedger.id)
            )
        ]


def _break_gemini(monkeypatch):
    def fail(self, **kwargs):
        raise LLMError("caído", code="LLM_PROVIDER_ERROR")

    monkeypatch.setattr(GeminiProvider, "complete", fail)


def _hold_tasks(monkeypatch) -> list[int]:
    held: list[int] = []
    monkeypatch.setattr("app.api.v1.routes.plans.generate_plan_task", held.append)
    return held


def _own_key(monkeypatch, client):
    monkeypatch.setattr(OpenAICompatibleProvider, "test_connection", lambda self: None)
    mock = MockLLMProvider()
    monkeypatch.setattr(OpenAICompatibleProvider, "complete", lambda self, **kwargs: mock.complete(**kwargs))
    saved = client.put("/llm-settings/OPENAI", json={"api_key": "sk-test-1234567890"}).json()
    draft = client.patch(
        "/llm-settings/OPENAI/model",
        json={"model": "gpt-4o-mini", "expected_revision": saved["config_revision"]},
    ).json()
    tested = client.post("/llm-settings/OPENAI/test", json={"expected_revision": draft["config_revision"]}).json()
    activated = client.post(
        "/llm-settings/OPENAI/activate",
        json={"expected_revision": tested["credential"]["config_revision"]},
    )
    assert activated.status_code == 200


@pytest.fixture
def forget_own_key(client):
    yield
    client.delete("/llm-settings/OPENAI")


def test_the_last_credit_pays_a_whole_plan(client, saas, created_plans):
    body = _body(client)
    set_credits(1)

    plan_id = _generate(client, body, created_plans).json()["id"]

    assert _status(client, plan_id)["status"] == "READY"
    assert credits() == 0
    assert reasons(plan_id) == ["plan"]
    with SessionLocal() as db:
        assert db.get(Plan, plan_id).charge_ledger_id is None


def test_without_credits_the_plan_fails_asking_for_a_key(client, saas, created_plans):
    body = _body(client)

    plan_id = _generate(client, body, created_plans).json()["id"]

    plan = _status(client, plan_id)
    assert plan["status"] == "FAILED" and "Conecta tu API key" in plan["error_message"]
    assert ledger_rows() == 0


def test_a_failed_plan_is_refunded_once_and_resuming_charges_again(client, saas, created_plans, monkeypatch):
    body = _body(client)
    set_credits(1)
    with monkeypatch.context() as broken:
        _break_gemini(broken)
        plan_id = _generate(client, body, created_plans).json()["id"]
    assert _status(client, plan_id)["status"] == "FAILED"
    with SessionLocal() as db:
        _refund_plan_use(db, plan_id, USER_ID)
    assert credits() == 1 and reasons(plan_id) == ["plan", "refund"]

    assert client.post(f"/plans/{plan_id}/resume").status_code == 202

    assert _status(client, plan_id)["status"] == "READY"
    assert credits() == 0 and reasons(plan_id) == ["plan", "refund", "plan"]


def test_resume_reuses_a_credit_the_plan_still_holds(client, saas, created_plans, monkeypatch):
    body = _body(client)
    set_credits(1)
    held = _hold_tasks(monkeypatch)
    plan_id = _generate(client, body, created_plans).json()["id"]
    with SessionLocal() as db:
        db.get(Plan, plan_id).status = PlanStatus.FAILED
        db.commit()

    assert client.post(f"/plans/{plan_id}/resume").status_code == 202
    plan_service.generate_plan_task(held[-1])

    assert _status(client, plan_id)["status"] == "READY"
    assert credits() == 0 and reasons(plan_id) == ["plan"]


def test_a_repeated_request_charges_once(client, saas, created_plans):
    body = _body(client)
    set_credits(3)
    headers = {"Idempotency-Key": "free-credits-double-click"}

    first = _generate(client, body, created_plans, headers=headers)
    second = _generate(client, body, created_plans, headers=headers)

    assert first.json()["id"] == second.json()["id"]
    assert credits() == 2


def test_losing_the_race_for_the_last_credit_leaves_no_plan(client, saas, created_plans, monkeypatch):
    body = _body(client)
    monkeypatch.setattr(plan_service, "uses_server_ai", lambda *_: True)
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(Plan))

    response = _generate(client, body, created_plans)

    assert (response.status_code, response.json()["code"]) == (402, "INSUFFICIENT_CREDITS")
    assert "Recarga" not in response.json()["detail"]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Plan)) == before


def test_own_key_never_spends_credits(client, saas, created_plans, monkeypatch, forget_own_key):
    _own_key(monkeypatch, client)
    body = _body(client)
    set_credits(4)

    plan_id = _generate(client, body, created_plans).json()["id"]

    assert _status(client, plan_id)["status"] == "READY"
    assert credits() == 4 and ledger_rows() == 0


def test_a_key_connected_before_the_task_runs_gives_the_credit_back(
    client, saas, created_plans, monkeypatch, forget_own_key
):
    body = _body(client)
    set_credits(1)
    held = _hold_tasks(monkeypatch)
    plan_id = _generate(client, body, created_plans).json()["id"]
    _own_key(monkeypatch, client)

    plan_service.generate_plan_task(held[0])

    assert _status(client, plan_id)["status"] == "READY"
    assert credits() == 1 and reasons(plan_id) == ["plan", "refund"]


def test_removing_the_own_key_before_the_task_runs_never_uses_the_server_for_free(
    client, saas, created_plans, monkeypatch, forget_own_key
):
    _own_key(monkeypatch, client)
    body = _body(client)
    set_credits(4)
    held = _hold_tasks(monkeypatch)
    plan_id = _generate(client, body, created_plans).json()["id"]
    client.delete("/llm-settings/OPENAI")

    plan_service.generate_plan_task(held[0])

    assert _status(client, plan_id)["status"] == "FAILED"
    assert credits() == 4 and ledger_rows() == 0


def test_stuck_plans_are_refunded_once_and_live_ones_keep_the_charge(client, saas, created_plans, monkeypatch):
    body = _body(client)
    set_credits(1)
    _hold_tasks(monkeypatch)
    plan_id = _generate(client, body, created_plans).json()["id"]
    old = datetime.now(timezone.utc) - timedelta(minutes=15)

    with SessionLocal() as db:
        recover_interrupted_plans(db, old)
    assert credits() == 0
    with SessionLocal() as db:
        recover_interrupted_plans(db)
        recover_interrupted_plans(db)

    assert credits() == 1 and reasons(plan_id) == ["plan", "refund"]


def test_the_sweep_recovers_a_refund_that_never_happened(client, saas, created_plans, monkeypatch):
    body = _body(client)
    set_credits(1)
    _hold_tasks(monkeypatch)
    plan_id = _generate(client, body, created_plans).json()["id"]
    with SessionLocal() as db:
        db.get(Plan, plan_id).status = PlanStatus.FAILED
        db.commit()

    with SessionLocal() as db:
        recover_interrupted_plans(db)

    assert credits() == 1 and reasons(plan_id) == ["plan", "refund"]


def test_concurrent_refunds_give_one_credit_back(client, saas, created_plans, monkeypatch):
    body = _body(client)
    set_credits(1)
    _hold_tasks(monkeypatch)
    plan_id = _generate(client, body, created_plans).json()["id"]
    with SessionLocal() as db:
        db.get(Plan, plan_id).status = PlanStatus.FAILED
        db.commit()
    barrier = threading.Barrier(4)

    def refund(_):
        with SessionLocal() as db:
            barrier.wait()
            _refund_plan_use(db, plan_id, USER_ID)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(refund, range(4)))

    assert credits() == 1 and reasons(plan_id) == ["plan", "refund"]
