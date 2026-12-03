"""Supabase JWT verification (asymmetric only) and just-in-time users."""

import base64
import hashlib
import hmac
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import select

import main
from app.api.deps import get_token_verifier
from app.core.auth import AuthClaims, SupabaseTokenVerifier
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, RateLimitError
from app.core.rate_limit import limiter
from app.db.session import SessionLocal
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.user_service import get_or_create_supabase_user

ISSUER = "https://proj.supabase.co/auth/v1"
KEY = ec.generate_private_key(ec.SECP256R1())


class FakeJwkClient:
    def __init__(self) -> None:
        self.refetches = 0

    def get_signing_keys(self, refresh: bool = False):
        self.refetches += refresh
        return [SimpleNamespace(key_id="k1", key=KEY.public_key())]


def make_token(*, key=KEY, kid="k1", **overrides) -> str:
    claims = {
        "sub": str(uuid.uuid4()), "email": f"{uuid.uuid4().hex[:8]}@example.com", "aud": "authenticated",
        "iss": ISSUER, "exp": int(time.time()) + 600,
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="ES256", headers={"kid": kid})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(), "AUTH_MODE", "supabase")
    verifier = SupabaseTokenVerifier(
        jwks_url="https://x/jwks", issuer=ISSUER, audience="authenticated", jwk_client=FakeJwkClient()
    )
    main.app.dependency_overrides[get_token_verifier] = lambda: verifier
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def count_users(email: str) -> int:
    with SessionLocal() as db:
        return len(db.execute(select(User).where(User.email == email)).scalars().all())


def test_valid_token_creates_user_once(client):
    token = make_token(sub="sub-once", email="once@example.com")
    assert client.get("/goals", headers=auth(token)).status_code == 200
    assert client.get("/goals", headers=auth(token)).status_code == 200
    assert count_users("once@example.com") == 1
    with SessionLocal() as db:
        user = db.execute(select(User).where(User.supabase_user_id == "sub-once")).scalar_one()
        assert user.email == "once@example.com"


@pytest.mark.parametrize(
    "overrides",
    [{"exp": int(time.time()) - 10}, {"aud": "other"}, {"iss": "https://evil/auth/v1"}, {"is_anonymous": True}],
    ids=["expired", "wrong_audience", "wrong_issuer", "anonymous"],
)
def test_bad_claims_401(client, overrides):
    r = client.get("/goals", headers=auth(make_token(**overrides)))
    assert r.status_code == 401 and r.json()["code"] == "AUTH_INVALID_TOKEN"


def test_bad_signature_401(client):
    other = ec.generate_private_key(ec.SECP256R1())
    r = client.get("/goals", headers=auth(make_token(key=other)))
    assert r.status_code == 401 and r.json()["code"] == "AUTH_INVALID_TOKEN"


def test_hs256_token_rejected(client):
    """Classic algorithm confusion: HS256 signed with the public key as the secret."""
    pub = KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )

    def b64(data: bytes) -> bytes:
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    head = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps({
        "sub": "x", "email": "h@example.com", "aud": "authenticated", "iss": ISSUER,
        "exp": int(time.time()) + 600,
    }).encode())
    sig = b64(hmac.new(pub, head + b"." + body, hashlib.sha256).digest())
    r = client.get("/goals", headers=auth((head + b"." + body + b"." + sig).decode()))
    assert r.status_code == 401 and r.json()["code"] == "AUTH_INVALID_TOKEN"


def test_missing_header_401_auth_required(client):
    r = client.get("/goals")
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"


def test_email_of_another_sub_is_409(client):
    assert client.get("/goals", headers=auth(make_token(sub="a-1", email="dup@example.com"))).status_code == 200
    r = client.get("/goals", headers=auth(make_token(sub="a-2", email="dup@example.com")))
    assert r.status_code == 409 and r.json()["code"] == "AUTH_EMAIL_CONFLICT"


def test_concurrent_first_requests_create_one_user(client):
    token = make_token(sub="sub-race", email="race@example.com")
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda _: client.get("/goals", headers=auth(token)).status_code, range(2)))
    assert codes == [200, 200]
    assert count_users("race@example.com") == 1


def test_a_row_created_between_the_two_lookups_is_reused(monkeypatch):
    claims = AuthClaims(sub=f"sub-{uuid.uuid4().hex}", email=f"{uuid.uuid4().hex[:8]}@example.com")
    with SessionLocal() as db:
        winner = get_or_create_supabase_user(db, claims).id
    real = UserRepository.find_by_supabase_id
    misses = [None]
    monkeypatch.setattr(
        UserRepository, "find_by_supabase_id",
        lambda self, sub: misses.pop() if misses else real(self, sub),
    )

    with SessionLocal() as db:
        assert get_or_create_supabase_user(db, claims).id == winner


def test_demo_mode_unchanged():
    with TestClient(main.app) as c:
        assert get_settings().AUTH_MODE == "demo"
        assert c.get("/goals").status_code == 200
        assert c.get("/config").json()["auth_mode"] == "demo"


def test_unknown_kid_refetches_the_jwks_at_most_once_per_30s():
    now = [1000.0]
    fake = FakeJwkClient()
    verifier = SupabaseTokenVerifier(
        jwks_url="https://x/jwks", issuer=ISSUER, audience="authenticated", jwk_client=fake, clock=lambda: now[0]
    )

    def rejected(kid: str) -> bool:
        with pytest.raises(AuthenticationError) as exc:
            verifier.verify(make_token(kid=kid))
        return exc.value.code == "AUTH_INVALID_TOKEN"

    assert rejected("x") and fake.refetches == 1
    for kid in ("y", "z", "x"):
        assert rejected(kid)
    assert fake.refetches == 1
    now[0] += 31
    assert rejected("x") and fake.refetches == 1
    assert rejected("w") and fake.refetches == 2
    assert verifier.verify(make_token(sub="ok", email="kid@example.com")).sub == "ok"


class FlakyJwkClient:
    def __init__(self, *, fail: bool) -> None:
        self.fail, self.calls = fail, 0

    def get_signing_keys(self, refresh: bool = False):
        self.calls += 1
        if self.fail:
            raise jwt.PyJWKClientError("Fail to fetch data from the url")
        return [SimpleNamespace(key_id="k1", key=KEY.public_key())]


def _verifier(fake, now):
    return SupabaseTokenVerifier(
        jwks_url="https://x/jwks", issuer=ISSUER, audience="authenticated", jwk_client=fake, clock=lambda: now[0]
    )


def test_jwks_fetch_failure_backs_off_for_30s():
    now = [1000.0]
    fake = FlakyJwkClient(fail=True)
    verifier = _verifier(fake, now)
    for _ in range(5):
        with pytest.raises(AuthenticationError) as exc:
            verifier.verify(make_token())
        assert exc.value.code == "AUTH_INVALID_TOKEN"
    assert fake.calls == 1
    now[0] += 31
    fake.fail = False
    assert verifier.verify(make_token(sub="back")).sub == "back"


def test_jwks_fetch_failure_keeps_serving_the_cached_keys():
    now = [1000.0]
    fake = FlakyJwkClient(fail=False)
    verifier = _verifier(fake, now)
    assert verifier.verify(make_token(sub="a")).sub == "a"
    fake.fail = True
    for _ in range(3):
        assert verifier.verify(make_token(sub="b")).sub == "b"
    assert fake.calls == 2


@pytest.fixture
def saas_limited(monkeypatch):
    monkeypatch.setattr(get_settings(), "DEPLOYMENT_MODE", "saas")
    monkeypatch.setattr(get_settings(), "RATE_LIMIT_ENABLED", True)
    limiter.clear()
    yield
    limiter.clear()


def test_fourth_new_account_from_one_ip_is_429_but_existing_users_still_sign_in(client, saas_limited, monkeypatch):
    monkeypatch.setattr(get_settings(), "NEW_ACCOUNTS_PER_IP_PER_DAY", 3)
    first = make_token()
    assert client.get("/goals", headers=auth(first)).status_code == 200
    for _ in range(2):
        assert client.get("/goals", headers=auth(make_token())).status_code == 200
    r = client.get("/goals", headers=auth(make_token()))
    assert r.status_code == 429 and r.json()["code"] == "RATE_LIMITED"
    assert client.get("/goals", headers=auth(first)).status_code == 200


def test_new_accounts_from_the_same_ipv6_64_share_the_quota(saas_limited, monkeypatch):
    monkeypatch.setattr(get_settings(), "NEW_ACCOUNTS_PER_IP_PER_DAY", 3)

    def claims() -> AuthClaims:
        return AuthClaims(sub=f"sub-{uuid.uuid4().hex}", email=f"{uuid.uuid4().hex[:8]}@example.com")

    with SessionLocal() as db:
        for host in ("2001:db8:1:2::1", "2001:db8:1:2::2", "2001:db8:1:2:ffff::3"):
            get_or_create_supabase_user(db, claims(), client_host=host)
        with pytest.raises(RateLimitError):
            get_or_create_supabase_user(db, claims(), client_host="2001:db8:1:2:abcd::9")
        assert get_or_create_supabase_user(db, claims(), client_host="2001:db8:1:3::1").id


def test_default_ip_limit_allows_20_and_blocks_21st(saas_limited):
    def claims() -> AuthClaims:
        return AuthClaims(sub=f"sub-{uuid.uuid4().hex}", email=f"{uuid.uuid4().hex[:8]}@example.com")

    with SessionLocal() as db:
        for _ in range(20):
            assert get_or_create_supabase_user(db, claims(), client_host="198.51.100.10").id
        with pytest.raises(RateLimitError):
            get_or_create_supabase_user(db, claims(), client_host="198.51.100.10")


def test_zero_ip_limit_disables_new_account_throttling(saas_limited, monkeypatch):
    monkeypatch.setattr(get_settings(), "NEW_ACCOUNTS_PER_IP_PER_DAY", 0)

    def claims() -> AuthClaims:
        return AuthClaims(sub=f"sub-{uuid.uuid4().hex}", email=f"{uuid.uuid4().hex[:8]}@example.com")

    with SessionLocal() as db:
        for _ in range(5):
            assert get_or_create_supabase_user(db, claims(), client_host="198.51.100.11").id
