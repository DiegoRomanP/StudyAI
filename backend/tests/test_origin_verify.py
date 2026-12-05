from __future__ import annotations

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
from app.core.config import Settings, get_settings

_LAMBDA_PRODUCTION = dict(
    DEPLOYMENT_MODE="saas",
    AUTH_MODE="supabase",
    APP_ENV="production",
    RUNNING_IN_LAMBDA=True,
    SECRET_KEY="k" * 32,
    SUPABASE_URL="https://proj.supabase.co",
    SUPABASE_JWKS_URL="https://proj.supabase.co/auth/v1/.well-known/jwks.json",
    STORAGE_BACKEND="s3",
    S3_ENDPOINT_URL="https://r2.example.com",
    S3_BUCKET="b",
    S3_ACCESS_KEY_ID="id",
    S3_SECRET_ACCESS_KEY="secret",
    DATABASE_URL="postgresql+psycopg://u:p@db.example.com:6543/postgres",
    CORS_ORIGINS=["https://studyinflow.app"],
    PUBLIC_APP_URL="https://studyinflow.app",
    PUBLIC_API_URL="https://api.studyinflow.app",
)


def test_origin_verify_allows_all_when_secret_is_empty(monkeypatch):
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", "")
    get_settings.cache_clear()
    try:
        with TestClient(main.app) as client:
            assert client.get("/health").status_code == 200
            assert client.get("/health/db").status_code == 200
    finally:
        get_settings.cache_clear()


def test_origin_verify_rejects_missing_and_invalid_headers(monkeypatch):
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", "edge-secret-value")
    get_settings.cache_clear()
    try:
        with TestClient(main.app) as client:
            missing = client.get("/health")
            assert missing.status_code == 403
            assert missing.json() == {"detail": "Forbidden"}

            wrong = client.get("/health", headers={"X-Origin-Verify": "wrong-secret"})
            assert wrong.status_code == 403
            assert wrong.json() == {"detail": "Forbidden"}

            empty = client.get("/health", headers={"X-Origin-Verify": ""})
            assert empty.status_code == 403
            assert empty.json() == {"detail": "Forbidden"}

            db_missing = client.get("/health/db")
            assert db_missing.status_code == 403
    finally:
        get_settings.cache_clear()


def test_origin_verify_allows_matching_header(monkeypatch):
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", "edge-secret-value")
    get_settings.cache_clear()
    try:
        with TestClient(main.app) as client:
            ok_health = client.get("/health", headers={"X-Origin-Verify": "edge-secret-value"})
            assert ok_health.status_code == 200
            assert ok_health.json() == {"status": "ok"}

            ok_db = client.get("/health/db", headers={"X-Origin-Verify": "edge-secret-value"})
            assert ok_db.status_code == 200
            assert ok_db.json() == {"status": "ok"}
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("secret", ["", "   ", "x" * 31])
def test_saas_production_on_lambda_requires_a_strong_origin_secret(secret):
    with pytest.raises(ValueError, match="ORIGIN_VERIFY_SECRET"):
        Settings(_env_file=None, **_LAMBDA_PRODUCTION, ORIGIN_VERIFY_SECRET=secret)


def test_saas_production_origin_secret_is_only_mandatory_on_lambda():
    assert Settings(_env_file=None, **_LAMBDA_PRODUCTION, ORIGIN_VERIFY_SECRET="x" * 32)
    assert Settings(_env_file=None, **{**_LAMBDA_PRODUCTION, "RUNNING_IN_LAMBDA": False}, ORIGIN_VERIFY_SECRET="")
