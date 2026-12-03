from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

import app.db.init_db as init_db_module
from app.core.config import get_settings
from app.core.exceptions import DailyLimitError
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.free_ai_usage import FreeAiUsage
from app.models.user import User
from app.services import free_ai_quota as free_ai_quota_module
from app.services.free_ai_quota import FreeAiQuota, utc_today

USER_ID = 1


def _reset_usage() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.query(FreeAiUsage).delete()
        if db.get(User, USER_ID) is None:
            db.add(User(id=USER_ID, email="demo@studyai.local"))
        db.commit()


def _grading_uses(day=None) -> int:
    with SessionLocal() as db:
        row = db.scalar(
            select(FreeAiUsage).where(
                FreeAiUsage.user_id == USER_ID,
                FreeAiUsage.usage_date == (day or utc_today()),
            )
        )
        return row.grading_uses if row else 0


def test_consume_grading_increments_and_enforces_limit(monkeypatch):
    _reset_usage()
    monkeypatch.setattr(
        free_ai_quota_module,
        "get_settings",
        lambda: SimpleNamespace(
            FREE_AI_DAILY_LIMIT=3,
            FREE_AI_ASSISTANT_DAILY_LIMIT=20,
            FREE_AI_GRADING_DAILY_LIMIT=2,
            is_saas=False,
        ),
    )

    with SessionLocal() as db:
        quota = FreeAiQuota(db)
        day1 = quota.consume_grading(USER_ID)
        day2 = quota.consume_grading(USER_ID)
        assert day1 == utc_today()
        assert day2 == utc_today()
        assert _grading_uses() == 2

        with pytest.raises(DailyLimitError) as exc_info:
            quota.consume_grading(USER_ID)
        assert exc_info.value.code == "FREE_AI_GRADING_LIMIT"
        assert _grading_uses() == 2


def test_consume_grading_defaults_to_thirty_when_setting_missing(monkeypatch):
    _reset_usage()
    settings = get_settings()
    if hasattr(settings, "FREE_AI_GRADING_DAILY_LIMIT"):
        monkeypatch.delattr(settings, "FREE_AI_GRADING_DAILY_LIMIT", raising=False)

    with SessionLocal() as db:
        quota = FreeAiQuota(db)
        for _ in range(30):
            quota.consume_grading(USER_ID)
        assert _grading_uses() == 30
        with pytest.raises(DailyLimitError) as exc_info:
            quota.consume_grading(USER_ID)
        assert exc_info.value.code == "FREE_AI_GRADING_LIMIT"


def test_refund_grading_decrements_and_never_underflows(monkeypatch):
    _reset_usage()
    yesterday = utc_today() - timedelta(days=1)

    with SessionLocal() as db:
        db.add(FreeAiUsage(user_id=USER_ID, usage_date=yesterday, grading_uses=1))
        db.commit()

    with SessionLocal() as db:
        quota = FreeAiQuota(db)
        day = quota.consume_grading(USER_ID)
        assert _grading_uses(day) == 1
        quota.refund_grading(USER_ID, day)
        assert _grading_uses(day) == 0
        quota.refund_grading(USER_ID, day)
        assert _grading_uses(day) == 0
        assert _grading_uses(yesterday) == 1
        quota.refund_grading(USER_ID, yesterday)
        assert _grading_uses(yesterday) == 0


def test_sqlite_backfill_adds_grading_uses_idempotently(monkeypatch, tmp_path):
    legacy = create_engine(f"sqlite:///{tmp_path / 'legacy_free_ai.db'}")
    with legacy.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE free_ai_usage ("
                "id INTEGER PRIMARY KEY, "
                "user_id INTEGER NOT NULL, "
                "usage_date DATE NOT NULL, "
                "uses INTEGER NOT NULL DEFAULT 0, "
                "assistant_uses INTEGER NOT NULL DEFAULT 0)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO free_ai_usage (id, user_id, usage_date, uses, assistant_uses) "
                "VALUES (1, 1, '2026-12-03', 2, 5)"
            )
        )

    monkeypatch.setattr(init_db_module, "engine", legacy)
    monkeypatch.setattr(init_db_module, "SessionLocal", sessionmaker(bind=legacy))
    init_db_module._create_schema()
    init_db_module._create_schema()

    columns = {c["name"] for c in inspect(legacy).get_columns("free_ai_usage")}
    assert "grading_uses" in columns
    with legacy.connect() as conn:
        value = conn.execute(text("SELECT grading_uses FROM free_ai_usage WHERE id = 1")).scalar_one()
    assert value == 0
    legacy.dispose()


def test_alembic_0003_grading_quota_chains_from_0002():
    alembic_ini = init_db_module.__file__.replace("app/db/init_db.py", "alembic.ini")
    cfg = Config(alembic_ini)
    script = ScriptDirectory.from_config(cfg)
    head = script.get_current_head()
    assert head == "0003_grading_quota"
    revision = script.get_revision("0003_grading_quota")
    assert revision.down_revision == "0002_reinforcement_charge"
