from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

import main
import worker_handler
from app.core.auth import AuthClaims
from app.core.config import get_settings
from app.core.exceptions import LLMError
from app.db.session import SessionLocal
from app.llm.factory import resolve_llm_provider
from app.llm.gemini_provider import GeminiProvider
from app.llm.mock_provider import MockLLMProvider
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.unavailable_provider import UnavailableLLMProvider
from app.models.credit_ledger import CreditLedger, CreditReason
from app.models.free_ai_usage import FreeAiUsage
from app.models.llm_credential import LLMProviderName
from app.models.plan import Plan, PlanStatus
from app.models.user import User
from app.services import plan_service, reinforcement_service
from app.services.ai_charge import AiCharge
from app.services.credit_service import CreditService
from app.services.plan_service import _refund_plan_use, recover_interrupted_plans
from app.services.reinforcement_service import generate_reinforcement_task, recover_interrupted_reinforcements
from app.services.user_service import get_or_create_supabase_user, on_user_created
from scripts.topup_signup_credits import topup_signup_credits
from tests.helpers import indexed_doc
from tests.test_adaptive_assessment import _submit, assessment  # noqa: F401 - fixture
from tests.test_reinforcement import _review, tasks  # noqa: F401 - fixture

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


@pytest.fixture
def review(client, created_plans) -> int:
    return _review(client, created_plans, "Refuerzo créditos gratis")[1]


def _start(client, review_id):
    return client.post(f"/sessions/{review_id}/reinforcement")


def _reinforcement(client, review_id) -> str:
    return client.get(f"/sessions/{review_id}").json()["reinforcement_status"]


def _recover(before=None):
    with SessionLocal() as db:
        recover_interrupted_reinforcements(db, before)


def test_reinforcement_spends_the_last_credit_once(client, review, saas, tasks):
    set_credits(1)

    assert _start(client, review).status_code == 202
    assert _start(client, review).status_code == 202
    assert len(tasks) == 1
    generate_reinforcement_task(*tasks[0])

    assert _reinforcement(client, review) == "READY"
    _recover()
    assert credits() == 0 and reasons(review) == ["reinforcement"]


def test_a_failed_reinforcement_is_refunded_once_and_a_retry_charges_again(client, review, saas, tasks, monkeypatch):
    set_credits(1)
    assert _start(client, review).status_code == 202
    _break_gemini(monkeypatch)

    generate_reinforcement_task(*tasks[0])
    generate_reinforcement_task(*tasks[0])
    _recover()

    assert credits() == 1 and reasons(review) == ["reinforcement", "refund"]
    assert _start(client, review).status_code == 202
    assert credits() == 0


def test_losing_the_race_for_the_last_credit_releases_the_reinforcement(client, review, saas, tasks, monkeypatch):
    monkeypatch.setattr(reinforcement_service, "uses_server_ai", lambda *_: True)

    response = _start(client, review)

    assert (response.status_code, response.json()["code"]) == (402, "INSUFFICIENT_CREDITS")
    assert _reinforcement(client, review) == "NONE" and tasks == []


def test_reinforcement_with_own_key_spends_nothing(client, review, saas, tasks, monkeypatch, forget_own_key):
    _own_key(monkeypatch, client)
    set_credits(2)

    assert _start(client, review).status_code == 202
    generate_reinforcement_task(*tasks[0])

    assert _reinforcement(client, review) == "READY"
    assert credits() == 2 and ledger_rows() == 0


def test_a_key_connected_before_the_reinforcement_runs_gives_the_credit_back(
    client, review, saas, tasks, monkeypatch, forget_own_key
):
    set_credits(1)
    assert _start(client, review).status_code == 202
    _own_key(monkeypatch, client)

    generate_reinforcement_task(*tasks[0])

    assert _reinforcement(client, review) == "READY"
    assert credits() == 1 and reasons(review) == ["reinforcement", "refund"]


@pytest.mark.parametrize("cancel", [False, True])
def test_restart_refunds_an_unfinished_reinforcement_once(client, review, saas, tasks, cancel):
    set_credits(1)
    _start(client, review)
    if cancel:
        client.post(f"/sessions/{review}/reinforcement/cancel")

    _recover(datetime.now(timezone.utc) - timedelta(minutes=15))
    assert credits() == 0
    _recover()
    _recover()

    assert credits() == 1 and reasons(review) == ["reinforcement", "refund"]


def test_the_sweep_refunds_and_fails_a_stuck_reinforcement(client, review, saas, tasks):
    set_credits(1)
    _start(client, review)

    _recover(datetime.now(timezone.utc) + timedelta(minutes=1))

    assert _reinforcement(client, review) == "FAILED"
    assert credits() == 1 and reasons(review) == ["reinforcement", "refund"]


def test_cancelling_while_the_ai_answers_keeps_the_credit_spent(client, review, saas, tasks, monkeypatch):
    set_credits(1)
    _start(client, review)
    mock = MockLLMProvider()

    def cancel_mid_call(self, **kwargs):
        client.post(f"/sessions/{review}/reinforcement/cancel")
        return mock.complete(**kwargs)

    monkeypatch.setattr(GeminiProvider, "complete", cancel_mid_call)
    generate_reinforcement_task(*tasks[0])
    _recover()

    assert credits() == 0 and reasons(review) == ["reinforcement"]


def test_the_lambda_payload_carries_the_credit(client, review, saas, monkeypatch):
    sent: list[dict] = []
    monkeypatch.setattr(
        "app.api.v1.routes.sessions.get_task_dispatcher",
        lambda: SimpleNamespace(dispatch=lambda name, payload, *args: sent.append(payload)),
    )
    received: list[tuple] = []
    monkeypatch.setattr(worker_handler, "generate_reinforcement_task", lambda *args: received.append(args))
    set_credits(1)
    _start(client, review)

    worker_handler.handler(json.loads(json.dumps({"task": "generate_reinforcement", "payload": sent[0]})))

    assert isinstance(received[0][2], AiCharge)
    assert credits() == 0


def _open_answers(card_id, legacy_id) -> list[dict]:
    return [
        {"question_id": f"legacy:{card_id}", "kind": "short_answer", "text": "Mi respuesta abierta."},
        {"question_id": f"legacy:{legacy_id}", "kind": "multiple_choice", "selected_option": "Segunda"},
        {"question_id": "number", "kind": "numeric", "value": "0,75"},
        {"question_id": "boolean", "kind": "true_false", "answer": True},
    ]


def _daily_uses(column) -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.coalesce(func.sum(column), 0)).where(FreeAiUsage.user_id == USER_ID))


@pytest.fixture
def fresh_quota():
    with SessionLocal() as db:
        db.execute(FreeAiUsage.__table__.delete())
        db.commit()


def test_open_grading_on_the_server_key_is_limited_per_day_without_spending_credits(
    client, assessment, saas, fresh_quota, monkeypatch
):
    _, quiz_id, card_id, legacy_id = assessment
    set_credits(2)
    monkeypatch.setattr(saas, "FREE_AI_GRADING_DAILY_LIMIT", 0)
    refused = _submit(client, quiz_id, _open_answers(card_id, legacy_id))
    assert (refused.status_code, refused.json()["code"]) == (429, "FREE_AI_GRADING_LIMIT")
    assert "Conectar IA" in refused.json()["detail"]

    monkeypatch.setattr(saas, "FREE_AI_GRADING_DAILY_LIMIT", 30)
    with monkeypatch.context() as broken:
        _break_gemini(broken)
        assert _submit(client, quiz_id, _open_answers(card_id, legacy_id)).status_code == 502
    assert _daily_uses(FreeAiUsage.grading_uses) == 0

    assert _submit(client, quiz_id, _open_answers(card_id, legacy_id)).status_code == 200
    assert _daily_uses(FreeAiUsage.grading_uses) == 1
    assert credits() == 2 and ledger_rows() == 0


def test_the_assistant_on_the_server_key_is_limited_per_day_and_needs_credits(client, review, saas, fresh_quota):
    ask = {"message": "¿Qué repaso?"}
    set_credits(1)

    answered = client.post(f"/sessions/{review}/assistant", json=ask)

    assert answered.status_code == 200, answered.text
    assert answered.json()["remaining"] == saas.FREE_AI_ASSISTANT_DAILY_LIMIT - 1
    assert credits() == 1 and ledger_rows() == 0
    set_credits(0)
    refused = client.post(f"/sessions/{review}/assistant", json=ask)
    assert (refused.status_code, refused.json()["code"]) == (502, "LLM_UNAVAILABLE")
    assert _daily_uses(FreeAiUsage.assistant_uses) == 1


def _signup(email: str) -> int:
    with SessionLocal() as db:
        return get_or_create_supabase_user(db, AuthClaims(sub=uuid4().hex, email=email)).id


def _balance(user_id: int) -> int:
    with SessionLocal() as db:
        return CreditService(db).available(user_id)


def test_a_new_saas_account_receives_the_signup_credits_once_per_inbox(client, saas, monkeypatch):
    monkeypatch.setattr(saas, "NEW_ACCOUNTS_PER_IP_PER_DAY", 0)
    inbox = f"alumno{uuid4().hex[:8]}"

    first = _signup(f"{inbox}@gmail.com")
    alias = _signup(f"{inbox}+otra@gmail.com")
    throwaway = _signup(f"{inbox}@mailinator.com")

    assert (_balance(first), _balance(alias), _balance(throwaway)) == (10, 0, 0)


def test_self_hosted_accounts_receive_no_credits(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "NEW_ACCOUNTS_PER_IP_PER_DAY", 0)

    assert _balance(_signup(f"{uuid4().hex}@example.com")) == 0


def _registered(balance: int, domain: str = "example.com", registered: bool = True) -> int:
    with SessionLocal() as db:
        user = User(
            email=f"{uuid4().hex}@{domain}", credit_balance=balance,
            supabase_user_id=uuid4().hex if registered else None,
        )
        db.add(user)
        db.commit()
        return user.id


def test_topup_completes_registered_balances_to_ten_and_is_idempotent(client):
    low, empty, rich = _registered(3), _registered(0), _registered(25)
    demo, throwaway = _registered(0, registered=False), _registered(0, "mailinator.com")
    mine = {low, empty, rich, demo, throwaway}

    def run(dry_run: bool) -> dict[int, int]:
        with SessionLocal() as db:
            return {uid: delta for uid, delta in topup_signup_credits(db, dry_run=dry_run) if uid in mine}

    assert run(True) == {low: 7, empty: 10}
    assert (_balance(low), ledger_rows()) == (3, 0)
    assert run(False) == {low: 7, empty: 10}
    assert [_balance(uid) for uid in (low, empty, rich, demo, throwaway)] == [10, 10, 25, 0, 0]
    with SessionLocal() as db:
        db.get(User, low).credit_balance = 1
        db.commit()
    assert run(False) == {}
    with SessionLocal() as db:
        rows = CreditService(db).history(low)
    assert [(r.delta, r.reason, r.balance_after) for r in rows] == [(7, CreditReason.ADMIN_ADJUSTMENT, 10)]


def _aliases(*balances: int) -> list[int]:
    inbox = uuid4().hex
    with SessionLocal() as db:
        users = [
            User(email=f"{inbox}+{i}@example.com", credit_balance=balance, supabase_user_id=uuid4().hex)
            for i, balance in enumerate(balances)
        ]
        db.add_all(users)
        db.commit()
        return [user.id for user in users]


def test_topup_gives_one_inbox_a_single_top_up_and_blocks_later_alias_signups(client, saas):
    first, second = _aliases(0, 0)
    rich, poor = _aliases(25, 0)
    older, welcomed = _aliases(0, 0)
    with SessionLocal() as db:
        on_user_created(db, db.get(User, welcomed))
        db.get(User, welcomed).credit_balance = 4
        db.commit()
    mine = {first, second, rich, poor, older, welcomed}

    def run(dry_run: bool) -> dict[int, int]:
        with SessionLocal() as db:
            return {uid: delta for uid, delta in topup_signup_credits(db, dry_run=dry_run) if uid in mine}

    assert run(True) == {first: 10, welcomed: 6}
    assert run(False) == {first: 10, welcomed: 6}
    with SessionLocal() as db:
        db.get(User, first).credit_balance = 0
        db.commit()
        late = User(email=db.get(User, first).email.replace("+0@", "+late@"), supabase_user_id=uuid4().hex)
        db.add(late)
        db.commit()
        on_user_created(db, late)
        late_id = late.id
    assert run(False) == {}
    assert [_balance(uid) for uid in (first, second, poor, older, welcomed, late_id)] == [0, 0, 0, 0, 10, 0]


def test_topup_writes_nothing_if_one_user_fails(client, monkeypatch):
    first, second = _registered(0), _registered(0)
    grant = CreditService.grant

    def fail_on_second(self, user_id, **kwargs):
        if user_id == second:
            raise RuntimeError("corte")
        return grant(self, user_id, **kwargs)

    monkeypatch.setattr(CreditService, "grant", fail_on_second)
    with SessionLocal() as db, pytest.raises(RuntimeError):
        topup_signup_credits(db, dry_run=False)

    assert (_balance(first), ledger_rows()) == (0, 0)
