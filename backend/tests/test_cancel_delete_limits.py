"""saas: cancelling a reinforcement and deleting a plan are rate limited per user."""

import pytest
from fastapi.testclient import TestClient

import main
from app.core.config import get_settings
from app.core.rate_limit import limiter


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(autouse=True)
def saas_limited(monkeypatch):
    monkeypatch.setattr(get_settings(), "DEPLOYMENT_MODE", "saas")
    monkeypatch.setattr(get_settings(), "RATE_LIMIT_ENABLED", True)
    limiter.clear()
    yield
    limiter.clear()


@pytest.mark.parametrize(
    ("method", "url"),
    [("POST", "/sessions/987654/reinforcement/cancel"), ("DELETE", "/plans/987654")],
)
def test_the_21st_call_in_an_hour_is_429(client, method, url):
    for _ in range(20):
        assert client.request(method, url).status_code == 404
    response = client.request(method, url)
    assert response.status_code == 429
    assert response.json()["code"] == "RATE_LIMITED"
