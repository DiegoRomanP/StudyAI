from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import BaseModel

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
