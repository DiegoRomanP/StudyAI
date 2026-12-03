from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import main
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.models.billing import Order, OrderStatus, PaymentGatewayName, Product, ProductKind
from app.models.complaint import Complaint
from app.models.credit_ledger import CreditLedger, CreditReason, CreditSource
from app.models.document import Document, DocumentStatus
from app.models.goal import Goal
from app.models.llm_credential import LLMCredential, LLMProviderName
from app.models.llm_usage import LLMUsageRecord
from app.models.plan import Plan, PlanStatus
from app.models.user import User


def _naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture()
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'admin_test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSessionLocal() as db:
        db.add(User(id=1, email="demo@studyai.local"))
        db.commit()
    yield TestingSessionLocal
    engine.dispose()


@pytest.fixture()
def client(db_session):
    def _override_get_db():
        with db_session() as db:
            yield db

    main.app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(main.app) as c:
            yield c
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _make_user(db_session, *, email: str | None = None, is_admin: bool = False, verified: bool = False, credit_balance: int = 0, pass_credits: int = 0, pass_expires_at: datetime | None = None, created_at: datetime | None = None) -> int:
    with db_session() as db:
        u = User(
            email=email or f"{uuid.uuid4().hex[:10]}@example.com",
            hashed_password="secret-hashed-password-never-expose",
            is_admin=is_admin,
            email_verified_at=_naive_now() if verified else None,
            credit_balance=credit_balance,
            pass_credits=pass_credits,
            pass_expires_at=pass_expires_at,
        )
        if created_at is not None:
            u.created_at = created_at
        db.add(u)
        db.commit()
        return u.id


def _set_default_user_admin(db_session, is_admin: bool) -> None:
    with db_session() as db:
        u = db.get(User, 1)
        assert u is not None
        u.is_admin = is_admin
        db.commit()


def test_admin_endpoints_require_auth_in_supabase_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings(), "AUTH_MODE", "supabase")
    for method, path in (
        ("GET", "/account/me"),
        ("GET", "/admin/overview"),
        ("GET", "/admin/users"),
        ("GET", "/admin/users/1"),
        ("POST", "/admin/users/1/credits/adjust"),
    ):
        resp = client.request(method, path)
        assert resp.status_code == 401
        assert resp.json()["code"] == "AUTH_REQUIRED"


def test_admin_endpoints_reject_non_admin_with_403(client: TestClient, db_session):
    _set_default_user_admin(db_session, False)
    me = client.get("/account/me")
    assert me.status_code == 200
    assert me.json()["is_admin"] is False
    assert me.json()["id"] == 1

    for method, path, kwargs in (
        ("GET", "/admin/overview", {}),
        ("GET", "/admin/users", {}),
        ("GET", "/admin/users/1", {}),
        ("POST", "/admin/users/1/credits/adjust", {"json": {"delta": 5, "note": "bonus", "idempotency_key": "k1"}}),
    ):
        resp = client.request(method, path, **kwargs)
        assert resp.status_code == 403
        assert resp.json()["code"] == "ADMIN_REQUIRED"


def test_account_me_returns_admin_flag(client: TestClient, db_session):
    _set_default_user_admin(db_session, True)
    try:
        resp = client.get("/account/me")
        assert resp.status_code == 200
        body = resp.json()
        assert body["id"] == 1
        assert body["is_admin"] is True
        assert "email" in body
        assert "created_at" in body
        assert "hashed_password" not in body
    finally:
        _set_default_user_admin(db_session, False)


def test_admin_overview_metrics_accuracy(client: TestClient, db_session):
    _set_default_user_admin(db_session, True)
    try:
        now = _naive_now()
        old_dt = now - timedelta(days=45)
        u1 = _make_user(db_session, verified=True, credit_balance=10, pass_credits=20, pass_expires_at=now + timedelta(days=10), created_at=now - timedelta(days=2))
        u2 = _make_user(db_session, verified=False, credit_balance=5, created_at=old_dt)

        with db_session() as db:
            goal = Goal(user_id=u1, title="Test Goal")
            db.add(goal)
            db.flush()

            p_ready = Plan(user_id=u1, goal_id=goal.id, title="Ready Plan", status=PlanStatus.READY)
            p_failed = Plan(user_id=u1, goal_id=goal.id, title="Failed Plan", status=PlanStatus.FAILED)
            p_old = Plan(user_id=u2, goal_id=goal.id, title="Old Plan", status=PlanStatus.PROCESSING)
            p_old.created_at = old_dt
            db.add_all([p_ready, p_failed, p_old])
            db.flush()

            db.add_all([
                LLMUsageRecord(user_id=u1, plan_id=p_ready.id, session_id=None, kind="topic_analysis", provider="anthropic", model="claude-haiku", input_tokens=100, output_tokens=50, cached_input_tokens=20, cost_usd=Decimal("0.010000"), latency_ms=100, success=True, created_at=now - timedelta(days=1)),
                LLMUsageRecord(user_id=u1, plan_id=p_ready.id, session_id=None, kind="session_content", provider="anthropic", model="claude-haiku", input_tokens=200, output_tokens=100, cached_input_tokens=0, cost_usd=Decimal("0.020000"), latency_ms=120, success=True, created_at=now - timedelta(days=1)),
                LLMUsageRecord(user_id=u1, plan_id=p_ready.id, session_id=99, kind="session_content", provider="openai", model="gpt-4o-mini", input_tokens=50, output_tokens=25, cached_input_tokens=0, cost_usd=Decimal("0.005000"), latency_ms=80, success=True, created_at=now - timedelta(days=1)),
                LLMUsageRecord(user_id=u2, plan_id=p_old.id, session_id=None, kind="topic_analysis", provider="ollama", model="llama3", input_tokens=300, output_tokens=100, cached_input_tokens=0, cost_usd=None, latency_ms=200, success=False, error_code="TIMEOUT", created_at=old_dt),
            ])

            prod = db.scalar(select(Product).where(Product.code == "pack_10"))
            if prod is None:
                prod = Product(code="pack_10", name="Pack 10", kind=ProductKind.PACK, price_cents=490, currency="PEN", credits=10)
                db.add(prod)
                db.flush()

            db.add_all([
                Order(user_id=u1, product_id=prod.id, status=OrderStatus.PAID, amount_cents=490, currency="PEN", gateway=PaymentGatewayName.FAKE, idempotency_key=f"ord1-{uuid.uuid4().hex}"),
                Order(user_id=u2, product_id=prod.id, status=OrderStatus.PENDING, amount_cents=490, currency="PEN", gateway=PaymentGatewayName.FAKE, idempotency_key=f"ord2-{uuid.uuid4().hex}"),
                Order(user_id=u2, product_id=prod.id, status=OrderStatus.FAILED, amount_cents=490, currency="PEN", gateway=PaymentGatewayName.FAKE, idempotency_key=f"ord3-{uuid.uuid4().hex}"),
            ])

            db.add_all([
                CreditLedger(user_id=u1, delta=10, reason=CreditReason.PURCHASE, source=CreditSource.PURCHASED, balance_after=10, idempotency_key=f"cl1-{uuid.uuid4().hex}"),
                CreditLedger(user_id=u1, delta=-1, reason=CreditReason.PLAN, source=CreditSource.PURCHASED, balance_after=9, idempotency_key=f"cl2-{uuid.uuid4().hex}"),
                CreditLedger(user_id=u1, delta=5, reason=CreditReason.ADMIN_ADJUSTMENT, source=CreditSource.PURCHASED, balance_after=14, idempotency_key=f"cl3-{uuid.uuid4().hex}", actor_user_id=1, note="test"),
            ])
            db.commit()

        resp_7 = client.get("/admin/overview?days=7")
        assert resp_7.status_code == 200
        d7 = resp_7.json()
        assert d7["days"] == 7
        assert d7["users"]["total"] >= 3
        assert d7["users"]["verified"] >= 1
        assert d7["users"]["active_pass"] >= 1
        assert d7["users"]["paid_users"] >= 1
        assert d7["plans"]["ready"] >= 1
        assert d7["plans"]["failed"] >= 1
        assert d7["llm_usage"]["calls"] >= 3
        assert d7["llm_usage"]["cost_usd"] == pytest.approx(0.035, rel=1e-4)
        assert d7["llm_usage"]["avg_cost_per_plan_usd"] == pytest.approx(0.03, rel=1e-4)
        assert d7["llm_usage"]["avg_cost_per_reinforcement_usd"] == pytest.approx(0.005, rel=1e-4)
        assert d7["orders"]["paid_count"] >= 1
        assert d7["orders"]["revenue_cents"] >= 490
        assert d7["credits"]["granted_in_period"] >= 10
        assert d7["credits"]["spent_in_period"] >= 1
        assert d7["credits"]["admin_adjusted_in_period"] >= 5

        resp_0 = client.get("/admin/overview?days=0")
        assert resp_0.status_code == 200
        d0 = resp_0.json()
        assert d0["llm_usage"]["calls"] > d7["llm_usage"]["calls"]
        assert d0["llm_usage"]["failed_calls"] >= 1
        assert any(row["model"] == "llama3" and row["cost_usd"] == 0.0 for row in d0["llm_usage"]["by_model"])

        assert client.get("/admin/overview?days=15").status_code == 422
    finally:
        _set_default_user_admin(db_session, False)


def test_admin_users_search_ilike_escape_and_pagination(client: TestClient, db_session):
    _set_default_user_admin(db_session, True)
    try:
        tag = uuid.uuid4().hex[:6]
        u_pct = _make_user(db_session, email=f"user%special_{tag}@example.com")
        _make_user(db_session, email=f"normal_{tag}@example.com")

        resp_pct = client.get(f"/admin/users?q=%25special_{tag}")
        assert resp_pct.status_code == 200
        items = resp_pct.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == u_pct

        resp_all_pct = client.get("/admin/users?q=%25")
        assert resp_all_pct.status_code == 200
        assert all("%" in row["email"] for row in resp_all_pct.json()["items"])

        resp_id = client.get(f"/admin/users?q={u_pct}")
        assert resp_id.status_code == 200
        assert any(row["id"] == u_pct for row in resp_id.json()["items"])

        resp_page = client.get("/admin/users?limit=1&offset=1")
        assert resp_page.status_code == 200
        page = resp_page.json()
        assert len(page["items"]) == 1
        assert page["limit"] == 1
        assert page["offset"] == 1
        assert page["total"] >= 2
    finally:
        _set_default_user_admin(db_session, False)


def test_admin_user_detail_and_privacy_minimization(client: TestClient, db_session):
    _set_default_user_admin(db_session, True)
    try:
        target_id = _make_user(db_session, email=f"detail_{uuid.uuid4().hex[:8]}@example.com", credit_balance=3)
        with db_session() as db:
            goal = Goal(user_id=target_id, title="Private Goal")
            db.add(goal)
            db.flush()
            db.add(Plan(user_id=target_id, goal_id=goal.id, title="Study Plan A", status=PlanStatus.READY))
            db.add(Document(user_id=target_id, filename="secret.pdf", file_type="pdf", storage_path="/tmp/secret.pdf", status=DocumentStatus.INDEXED))
            db.add(LLMCredential(user_id=target_id, provider=LLMProviderName.OPENAI, encrypted_api_key="ENCRYPTED_KEY_SECRET", model="gpt-4o"))
            db.add(Complaint(year=2026, number=999, name="Juan Perez", document_id="12345678", email="juan@example.com", phone="999888777", address="Av Secret 123", kind="reclamo", detail="PRIVATE_COMPLAINT_DETAIL", request="Refund"))
            db.commit()

        resp = client.get(f"/admin/users/{target_id}")
        assert resp.status_code == 200
        raw_text = json.dumps(resp.json())
        assert "secret-hashed-password-never-expose" not in raw_text
        assert "ENCRYPTED_KEY_SECRET" not in raw_text
        assert "secret.pdf" not in raw_text
        assert "PRIVATE_COMPLAINT_DETAIL" not in raw_text
        assert "12345678" not in raw_text
        assert "Av Secret 123" not in raw_text
        assert resp.json()["plans"][0]["title"] == "Study Plan A"

        assert client.get("/admin/users/9999999").status_code == 404
    finally:
        _set_default_user_admin(db_session, False)


def test_admin_credit_adjust_and_student_history_non_leakage(client: TestClient, db_session):
    _set_default_user_admin(db_session, True)
    try:
        target_id = _make_user(db_session, credit_balance=5)
        grant_resp = client.post(
            f"/admin/users/{target_id}/credits/adjust",
            json={"delta": 10, "note": "Bono soporte", "idempotency_key": "adj-grant-1"},
        )
        assert grant_resp.status_code == 200
        grant_data = grant_resp.json()
        assert grant_data["credit_balance"] == 15
        assert grant_data["total_credits"] == 15
        assert grant_data["ledger_entry"]["delta"] == 10
        assert grant_data["ledger_entry"]["actor_user_id"] == 1
        assert grant_data["ledger_entry"]["note"] == "Bono soporte"

        replay_resp = client.post(
            f"/admin/users/{target_id}/credits/adjust",
            json={"delta": 10, "note": "Bono soporte", "idempotency_key": "adj-grant-1"},
        )
        assert replay_resp.status_code == 200
        assert replay_resp.json()["ledger_entry"]["id"] == grant_data["ledger_entry"]["id"]
        assert replay_resp.json()["credit_balance"] == 15

        deduct_resp = client.post(
            f"/admin/users/{target_id}/credits/adjust",
            json={"delta": -4, "note": "Corrección", "idempotency_key": "adj-deduct-1"},
        )
        assert deduct_resp.status_code == 200
        assert deduct_resp.json()["credit_balance"] == 11

        insufficient = client.post(
            f"/admin/users/{target_id}/credits/adjust",
            json={"delta": -100, "note": "Demasiado", "idempotency_key": "adj-fail-1"},
        )
        assert insufficient.status_code == 400

        assert client.post(
            f"/admin/users/{target_id}/credits/adjust",
            json={"delta": 0, "note": "Cero", "idempotency_key": "adj-zero"},
        ).status_code == 422

        assert client.post(
            f"/admin/users/{target_id}/credits/adjust",
            json={"delta": 1, "note": "ab", "idempotency_key": "adj-short-note"},
        ).status_code == 422

        assert client.post(
            "/admin/users/9999999/credits/adjust",
            json={"delta": 1, "note": "No existe", "idempotency_key": "adj-404"},
        ).status_code == 404

        self_adjust = client.post(
            "/admin/users/1/credits/adjust",
            json={"delta": 3, "note": "Nota privada admin", "idempotency_key": f"self-{uuid.uuid4().hex}"},
        )
        assert self_adjust.status_code == 200
        hist_resp = client.get("/account/credits/history")
        assert hist_resp.status_code == 200
        for entry in hist_resp.json():
            assert "note" not in entry
            assert "actor_user_id" not in entry
    finally:
        _set_default_user_admin(db_session, False)


def test_cli_set_admin_grant_revoke_and_missing_user(tmp_path, monkeypatch: pytest.MonkeyPatch):
    from scripts import set_admin

    engine = create_engine(f"sqlite:///{tmp_path / 'set_admin.db'}")
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(set_admin, "get_session_factory", lambda: TestSession)

    with TestSession() as db:
        db.add(User(email="alice@example.com", is_admin=False))
        db.commit()

    assert set_admin.main(["--email", "  ALICE@Example.com ", "--grant"]) == 0
    with TestSession() as db:
        assert db.scalar(select(User).where(User.email == "alice@example.com")).is_admin is True

    assert set_admin.main(["--email", "alice@example.com", "--revoke"]) == 0
    with TestSession() as db:
        assert db.scalar(select(User).where(User.email == "alice@example.com")).is_admin is False

    assert set_admin.main(["--email", "missing@example.com", "--grant"]) != 0
    with TestSession() as db:
        assert db.scalar(select(User).where(User.email == "missing@example.com")) is None

    engine.dispose()
