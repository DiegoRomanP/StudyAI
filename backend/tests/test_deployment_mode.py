"""DEPLOYMENT_MODE=saas: the learner's own key only, never the mock or a server key."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.llm.factory import get_llm_provider
from app.llm.mock_provider import MockLLMProvider
from app.llm.openai_compatible_provider import OpenAICompatibleProvider
from app.llm.unavailable_provider import UnavailableLLMProvider
from tests.helpers import indexed_doc


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def saas(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "saas")
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "")
    return settings


def _provider():
    with SessionLocal() as db:
        return get_llm_provider(db, 1)


def test_self_hosted_default_unchanged(client):
    client.post("/llm-settings/deactivate-all")

    assert get_settings().DEPLOYMENT_MODE == "self_hosted"
    assert client.get("/llm-settings/runtime").json()["source"] == "MOCK"
    assert isinstance(_provider(), MockLLMProvider)
    assert client.get("/llm-settings").status_code == 200


def test_saas_uses_the_learners_own_key(client, saas, monkeypatch):
    monkeypatch.setattr(OpenAICompatibleProvider, "test_connection", lambda self: None)
    saved = client.put("/llm-settings/OPENAI", json={"api_key": "sk-test-1234567890"}).json()
    draft = client.patch(
        "/llm-settings/OPENAI/model",
        json={"model": "gpt-4o-mini", "expected_revision": saved["config_revision"]},
    ).json()
    verified = client.post("/llm-settings/OPENAI/test", json={"expected_revision": draft["config_revision"]}).json()
    client.post(
        "/llm-settings/OPENAI/activate",
        json={"expected_revision": verified["credential"]["config_revision"]},
    )

    runtime = client.get("/llm-settings/runtime").json()
    deleted = client.delete("/llm-settings/OPENAI")

    assert (runtime["source"], runtime["provider"]) == ("USER", "OPENAI")
    assert deleted.status_code == 204


def test_saas_without_key_never_uses_mock_or_server_keys(client, saas, monkeypatch):
    monkeypatch.setattr(saas, "ANTHROPIC_API_KEY", "server-key")
    monkeypatch.setattr(saas, "DEEPSEEK_API_KEY", "free-tier-key")

    assert isinstance(_provider(), UnavailableLLMProvider)
    runtime = client.get("/llm-settings/runtime").json()
    assert runtime["source"] == "UNAVAILABLE" and runtime["free_ai"] is None


def test_saas_plan_without_key_fails_without_charging(client, saas, monkeypatch):
    monkeypatch.setattr(saas, "FREE_MAX_ACTIVE_GOALS_PER_USER", 1000)
    monkeypatch.setattr(saas, "FREE_MAX_DOCUMENTS_PER_USER", 1000)
    goal_id = client.post("/goals", json={"goal_type": "EXAM", "title": "Saas", "description": ""}).json()["id"]
    response = client.post("/plans/generate", json={"goal_id": goal_id, "document_ids": [indexed_doc(client)]})

    plan = client.get(f"/plans/{response.json()['id']}").json()

    assert response.status_code == 202
    assert plan["status"] == "FAILED"
    assert "no está disponible" in plan["error_message"]


def test_billing_routes_are_gone(client, saas):
    assert client.get("/billing/products").status_code == 404
    assert client.post("/billing/checkout", json={}).status_code == 404


def test_config_endpoint_reports_byok_without_billing(client, saas):
    config = client.get("/config").json()
    assert (config["deployment_mode"], config["byok_enabled"], config["billing_enabled"]) == ("saas", True, False)
