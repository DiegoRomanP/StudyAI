"""PostgreSQL-only enum migration safety for newly registered providers."""

from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

init_db_module = importlib.import_module("app.db.init_db")


class _RecordingTransaction:
    def __init__(self, events: list[str]):
        self.events = events

    def __enter__(self):
        self.events.append("begin")
        return self

    def exec_driver_sql(self, statement: str):
        self.events.append(statement)

    def __exit__(self, exception_type, _exception, _traceback):
        self.events.append("rollback" if exception_type else "commit")
        return False


class _RecordingEngine:
    def __init__(self, events: list[str], dialect):
        self.events = events
        self.dialect = dialect

    def begin(self):
        return _RecordingTransaction(self.events)


def _migration_helper():
    helper = getattr(init_db_module, "_ensure_provider_enum_values", None)
    assert callable(helper), "database bootstrap must add later provider enum labels"
    return helper


def test_postgres_enum_backfill_runs_after_create_all_and_commits(monkeypatch):
    events: list[str] = []
    monkeypatch.setattr(
        init_db_module,
        "engine",
        _RecordingEngine(events, postgresql.dialect()),
    )
    monkeypatch.setattr(
        init_db_module.Base.metadata,
        "create_all",
        lambda bind: events.append("create_all"),
    )
    for name in (
        "_ensure_document_error_message_column",
        "_ensure_plan_error_message_column",
        "_ensure_plan_idempotency_columns",
        "_ensure_plan_generation_columns",
        "_ensure_free_ai_assistant_column",
        "_ensure_free_ai_grading_column",
        "_ensure_user_auth_columns",
        "_ensure_admin_and_ledger_audit_columns",
        "_ensure_credit_columns",
        "_ensure_goal_deleted_at_column",
        "_ensure_goal_exam_date_column",
        "_purge_retired_provider_credentials",
        "_ensure_llm_verification_columns",
        "_ensure_adaptive_route_columns",
        "_ensure_adaptive_content_columns",
        "_seed_default_user",
        "_seed_products",
        "sync_id_sequences",
        "_enable_row_level_security",
    ):
        monkeypatch.setattr(init_db_module, name, lambda: None)

    init_db_module.init_db()

    assert events == [
        "create_all",
        "begin",
        "ALTER TYPE llmprovidername ADD VALUE IF NOT EXISTS 'GEMINI'",
        "ALTER TYPE llmprovidername ADD VALUE IF NOT EXISTS 'DEEPSEEK'",
        "ALTER TYPE llmprovidername ADD VALUE IF NOT EXISTS 'XAI'",
        "commit",
    ]


def test_llm_provider_enum_has_exact_five_byok_providers():
    from app.models.llm_credential import LLMProviderName

    assert {member.value for member in LLMProviderName} == {
        "ANTHROPIC",
        "OPENAI",
        "GEMINI",
        "DEEPSEEK",
        "XAI",
    }


def test_retired_provider_credentials_are_purged_before_the_orm_reads_them(monkeypatch, tmp_path):
    from app.db.base import Base
    from app.models.llm_credential import LLMCredential

    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        for provider in (
            "GLM",
            "HUGGINGFACE",
            "OPENROUTER",
            "NVIDIA",
            "OLLAMA",
            "CLAUDE_CODE",
            "OPENCODE",
            "PI",
            "CODEX",
            "OPENAI",
            "XAI",
        ):
            connection.execute(
                text(
                    "INSERT INTO llm_credentials (user_id, provider, encrypted_api_key, key_preview, "
                    "model, base_url, is_active, config_revision, created_at) "
                    "VALUES (1, :provider, 'x', '', '', '', 0, 1, CURRENT_TIMESTAMP)"
                ),
                {"provider": provider},
            )
    monkeypatch.setattr(init_db_module, "engine", engine)

    init_db_module._purge_retired_provider_credentials()

    with Session(engine) as session:
        providers = [credential.provider.value for credential in session.scalars(select(LLMCredential))]
    assert providers == ["OPENAI", "XAI"]


def test_alembic_0005_chains_from_0004_and_purges_retired_rows_on_sqlite(monkeypatch, tmp_path):
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    script = ScriptDirectory.from_config(cfg)
    head = script.get_current_head()
    assert head == "0005_byok_five_providers"
    rev = script.get_revision(head)
    assert rev is not None and rev.down_revision == "0004_admin_role_and_ledger_audit"

    db_url = f"sqlite:///{tmp_path / 'mig0005.db'}"
    from app.core.config import get_settings
    from app.db.base import Base

    monkeypatch.setattr(get_settings(), "DATABASE_URL", db_url)
    mig_engine = create_engine(db_url)
    Base.metadata.create_all(mig_engine)
    command.stamp(cfg, "0004_admin_role_and_ledger_audit")
    with mig_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, credit_balance, pass_credits, is_admin, created_at) "
                "VALUES (1, 'a@b.com', 'hash', 0, 0, 0, CURRENT_TIMESTAMP)"
            )
        )
        for idx, prov in enumerate(("OPENAI", "NVIDIA", "OPENROUTER", "OLLAMA", "CLAUDE_CODE"), start=1):
            conn.execute(
                text(
                    "INSERT INTO llm_credentials (id, user_id, provider, encrypted_api_key, key_preview, "
                    "model, base_url, is_active, config_revision, created_at) "
                    "VALUES (:id, 1, :prov, 'x', '', '', '', 0, 1, CURRENT_TIMESTAMP)"
                ),
                {"id": idx, "prov": prov},
            )

    command.upgrade(cfg, "head")
    with mig_engine.connect() as conn:
        remaining = [row[0] for row in conn.execute(text("SELECT provider FROM llm_credentials")).all()]
    mig_engine.dispose()
    assert remaining == ["OPENAI"]


def test_config_saas_production_boots_without_mp_or_server_llm_keys():
    from app.core.config import Settings

    cfg = Settings(
        _env_file=None,
        DEPLOYMENT_MODE="saas",
        APP_ENV="production",
        AUTH_MODE="supabase",
        SUPABASE_URL="https://proj.supabase.co",
        SUPABASE_JWKS_URL="https://proj.supabase.co/auth/v1/.well-known/jwks.json",
        STORAGE_BACKEND="s3",
        S3_ENDPOINT_URL="https://r2.example.com",
        S3_BUCKET="studyai",
        S3_ACCESS_KEY_ID="key",
        S3_SECRET_ACCESS_KEY="secret",
        DATABASE_URL="postgresql+psycopg://u:p@db.example.com:6543/postgres",
        SECRET_KEY="x" * 40,
        CORS_ORIGINS=["https://studyinflow.app"],
        PUBLIC_APP_URL="https://studyinflow.app",
        PUBLIC_API_URL="https://api.studyinflow.app",
    )
    assert cfg.is_saas_production is True
    assert cfg.FREE_MAX_DOCUMENTS_PER_USER == 15
    assert cfg.FREE_MAX_ACTIVE_GOALS_PER_USER == 10
    assert cfg.ORIGIN_VERIFY_SECRET == ""
    assert cfg.DB_POOL_MODE == "default"
    assert cfg.TASK_DISPATCHER == "background"
    assert cfg.LAMBDA_WORKER_FUNCTION_NAME == ""
    assert cfg.RUNNING_IN_LAMBDA is False
    assert cfg.LOG_LEVEL == "INFO"


def test_system_config_and_llm_schemas_reflect_byok_five_providers():
    import app.schemas.llm_settings as llm_schemas
    from app.api.v1.routes.system import get_config

    assert not hasattr(llm_schemas, "OllamaModelResponse")
    cfg = get_config()
    assert cfg.byok_enabled is True
    assert cfg.billing_enabled is False


def test_sqlite_enum_backfill_is_a_noop(monkeypatch):
    def unexpected_transaction():
        pytest.fail("SQLite must not run PostgreSQL enum DDL")

    monkeypatch.setattr(
        init_db_module,
        "engine",
        SimpleNamespace(dialect=sqlite.dialect(), begin=unexpected_transaction),
    )

    _migration_helper()()
