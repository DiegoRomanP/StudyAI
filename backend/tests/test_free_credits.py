from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

import main
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.llm.factory import resolve_llm_provider
from app.llm.gemini_provider import GeminiProvider
from app.llm.mock_provider import MockLLMProvider
from app.llm.unavailable_provider import UnavailableLLMProvider
from app.models.credit_ledger import CreditLedger
from app.models.llm_credential import LLMProviderName
from app.models.user import User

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
