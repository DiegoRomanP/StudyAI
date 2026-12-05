from __future__ import annotations

from datetime import date
import importlib
from pathlib import Path
import subprocess
import sys
from types import ModuleType

from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest
from sqlalchemy.pool import NullPool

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
from app.db.session import build_engine_options

ROOT = Path(__file__).resolve().parents[2]


def test_lambda_handler_registers_handlers_and_wraps_app(monkeypatch):
    mangum_calls: list[tuple[object, dict]] = []

    fake_mangum_mod = ModuleType("mangum")

    class FakeMangum:
        def __init__(self, app, **kwargs):
            mangum_calls.append((app, kwargs))
            self.app = app
            self.kwargs = kwargs

    fake_mangum_mod.Mangum = FakeMangum
    monkeypatch.setitem(sys.modules, "mangum", fake_mangum_mod)

    progress_calls: list[str] = []
    route_calls: list[str] = []
    import app.services.adaptive_route_service as adaptive_route_service
    import app.services.progress_service as progress_service

    monkeypatch.setattr(progress_service, "register_handlers", lambda: progress_calls.append("progress"))
    monkeypatch.setattr(adaptive_route_service, "register_handlers", lambda: route_calls.append("route"))

    sys.modules.pop("lambda_handler", None)
    lambda_handler = importlib.import_module("lambda_handler")

    assert len(progress_calls) == 1
    assert len(route_calls) == 1
    assert len(mangum_calls) == 1
    assert mangum_calls[0][0] is main.app
    assert mangum_calls[0][1] == {"lifespan": "off"}
    assert lambda_handler.handler.app is main.app


def test_lifespan_skips_init_db_and_recovery_when_running_in_lambda(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(main, "init_db", lambda: called.append("init_db"))
    monkeypatch.setattr(main, "recover_interrupted_plans", lambda db: called.append("recover_plans"))
    monkeypatch.setattr(
        main, "recover_interrupted_reinforcements", lambda db: called.append("recover_reinforcements")
    )
    monkeypatch.setattr(main, "register_handlers", lambda: called.append("register_handlers"))
    monkeypatch.setattr(main, "register_route_handlers", lambda: called.append("register_route_handlers"))
    monkeypatch.setenv("RUNNING_IN_LAMBDA", "true")
    get_settings.cache_clear()

    try:
        with TestClient(main.app) as client:
            resp = client.get("/health")
            assert resp.status_code == 200
            assert resp.json() == {"status": "ok"}
    finally:
        get_settings.cache_clear()

    assert "init_db" not in called
    assert "recover_plans" not in called
    assert "recover_reinforcements" not in called
    assert "register_handlers" in called
    assert "register_route_handlers" in called


def test_health_db_returns_200_and_503_on_failure(monkeypatch):
    with TestClient(main.app) as client:
        ok_res = client.get("/health/db")
        assert ok_res.status_code == 200
        assert ok_res.json() == {"status": "ok"}

        def broken_session():
            raise RuntimeError("db unreachable")

        monkeypatch.setattr(main, "SessionLocal", broken_session)
        err_res = client.get("/health/db")
        assert err_res.status_code == 503
        assert err_res.json() == {"status": "error"}


def test_worker_handler_dispatches_all_three_tasks(monkeypatch):
    import worker_handler

    recorded: list[tuple[str, tuple]] = []
    monkeypatch.setattr(
        worker_handler,
        "index_document_task",
        lambda doc_id: recorded.append(("index_document", (doc_id,))),
    )
    monkeypatch.setattr(
        worker_handler,
        "generate_plan_task",
        lambda plan_id: recorded.append(("generate_plan", (plan_id,))),
    )
    monkeypatch.setattr(
        worker_handler,
        "generate_reinforcement_task",
        lambda session_id, user_id, spent, run_token=None: recorded.append(
            ("generate_reinforcement", (session_id, user_id, spent, run_token))
        ),
    )

    r1 = worker_handler.handler({"task": "index_document", "payload": {"document_id": 11}}, None)
    r2 = worker_handler.handler({"task": "generate_plan", "payload": {"plan_id": 22}}, None)
    r3 = worker_handler.handler(
        {
            "task": "generate_reinforcement",
            "payload": {
                "session_id": 33,
                "user_id": 1,
                "spent": "2026-12-05",
                "run_token": "tok123",
            },
        },
        None,
    )
    r4 = worker_handler.handler(
        {
            "task": "generate_reinforcement",
            "payload": {"session_id": 44, "user_id": 2, "spent": None, "run_token": None},
        },
        None,
    )

    assert r1 == {"status": "ok", "task": "index_document"}
    assert r2 == {"status": "ok", "task": "generate_plan"}
    assert r3 == {"status": "ok", "task": "generate_reinforcement"}
    assert r4 == {"status": "ok", "task": "generate_reinforcement"}
    assert recorded == [
        ("index_document", (11,)),
        ("generate_plan", (22,)),
        ("generate_reinforcement", (33, 1, date(2026, 12, 5), "tok123")),
        ("generate_reinforcement", (44, 2, None, None)),
    ]


def test_worker_handler_rejects_unknown_task():
    import worker_handler

    with pytest.raises(ValueError, match="Unknown worker task"):
        worker_handler.handler({"task": "invalid_task", "payload": {}}, None)


def test_build_engine_options_for_null_small_default_and_sqlite():
    pg_url = "postgresql+psycopg://user:pass@host:6543/postgres"

    null_conn, null_pool = build_engine_options(Settings(DATABASE_URL=pg_url, DB_POOL_MODE="null"))
    assert null_conn == {"prepare_threshold": None}
    assert null_pool == {"poolclass": NullPool}

    lambda_conn, lambda_pool = build_engine_options(
        Settings(DATABASE_URL=pg_url, DB_POOL_MODE="default", RUNNING_IN_LAMBDA=True)
    )
    assert lambda_conn == {"prepare_threshold": None}
    assert lambda_pool == {"poolclass": NullPool}

    small_conn, small_pool = build_engine_options(Settings(DATABASE_URL=pg_url, DB_POOL_MODE="small"))
    assert small_conn == {}
    assert small_pool == {"pool_pre_ping": True, "pool_size": 2, "max_overflow": 2}

    default_conn, default_pool = build_engine_options(Settings(DATABASE_URL=pg_url, DB_POOL_MODE="default"))
    assert default_conn == {}
    assert default_pool == {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 5}

    sqlite_conn, sqlite_pool = build_engine_options(
        Settings(DATABASE_URL="sqlite:///tmp/test.db", RUNNING_IN_LAMBDA=True, DB_POOL_MODE="null")
    )
    assert sqlite_conn == {"check_same_thread": False, "timeout": 30}
    assert sqlite_pool == {}


def test_lambda_packaging_and_sam_template_constraints(tmp_path):
    reqs = (ROOT / "backend" / "requirements-lambda.txt").read_text(encoding="utf-8")
    assert "mangum" in reqs
    for forbidden in ("boto3", "botocore", "uvicorn", "uvloop", "alembic", "pytest", "onnxruntime", "numpy", "openai"):
        assert forbidden not in reqs

    template = (ROOT / "deploy" / "aws-lambda" / "template.yaml").read_text(encoding="utf-8")
    for required in (
        "ApiFunction:",
        "WorkerFunction:",
        "MonthlyBudgetAlert:",
        "AWS::Budgets::Budget",
        "Runtime: python3.14",
        "arm64",
        "AuthType: NONE",
        "ReservedConcurrentExecutions: 5",
        "ReservedConcurrentExecutions: 2",
        "MaximumRetryAttempts: 0",
        "MaximumEventAgeInSeconds: 900",
        "lambda:InvokeFunction",
    ):
        assert required in template

    for forbidden in (
        "AWS::Logs::LogGroup",
        "logs:PutLogEvents",
        "logs:",
        "AWS::SQS::Queue",
        "AWS::ECR::Repository",
        "AWS::ApiGateway",
        "AWS::Events",
        "AWS::EC2::VPC",
    ):
        assert forbidden not in template

    assert template.count("ORIGIN_VERIFY_SECRET: !Ref OriginVerifySecret") == 2
    assert "MinLength: 32" in template

    build_script = ROOT / "deploy" / "aws-lambda" / "build_zip.sh"
    assert build_script.stat().st_mode & 0o111

    out_zip = tmp_path / "studyai-lambda.zip"
    result = subprocess.run(
        ["bash", str(build_script), "--dry-run"],
        env={"PATH": "/usr/local/bin:/usr/bin:/bin", "OUTPUT_ZIP": str(out_zip)},
        check=True,
        capture_output=True,
        text=True,
    )
    assert out_zip.exists()
    assert "dry_run=1" in result.stdout
