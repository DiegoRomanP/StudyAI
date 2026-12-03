import pytest

from app.core.config import Settings


def test_defaults_are_self_hosted_demo(monkeypatch):
    for k in (
        "DEPLOYMENT_MODE", "AUTH_MODE", "STORAGE_BACKEND", "PAYMENT_GATEWAY", "APP_ENV",
        "SIGNUP_BONUS_CREDITS", "NEW_ACCOUNTS_PER_IP_PER_DAY",
    ):
        monkeypatch.delenv(k, raising=False)
    s = Settings(_env_file=None)
    assert (s.DEPLOYMENT_MODE, s.AUTH_MODE, s.STORAGE_BACKEND, s.PAYMENT_GATEWAY) == (
        "self_hosted", "demo", "local", "fake",
    )
    assert s.APP_ENV == "production" and s.S3_REGION == "auto"
    assert (s.SIGNUP_BONUS_CREDITS, s.NEW_ACCOUNTS_PER_IP_PER_DAY) == (5, 20)
    assert s.billing_enabled is False
    assert not (s.SUPABASE_URL or s.S3_BUCKET or s.MP_ACCESS_TOKEN or s.MP_WEBHOOK_SECRET)
    assert s.PUBLIC_APP_URL == "http://localhost:5173" and s.PUBLIC_API_URL == "http://localhost:8001"


_SAAS_FAKE = dict(DEPLOYMENT_MODE="saas", AUTH_MODE="supabase", PAYMENT_GATEWAY="fake")


@pytest.mark.parametrize("app_env", [None, "staging", "prod", "Production"])
def test_saas_outside_the_dev_whitelist_fails_closed(monkeypatch, app_env):
    monkeypatch.delenv("APP_ENV", raising=False)
    extra = {} if app_env is None else {"APP_ENV": app_env}
    with pytest.raises(ValueError, match="PAYMENT_GATEWAY=fake"):
        Settings(_env_file=None, **_SAAS_FAKE, **extra)


@pytest.mark.parametrize("app_env", ["development", "test", "qa", " QA "])
def test_saas_dev_whitelist_keeps_the_fallbacks(app_env):
    s = Settings(_env_file=None, **_SAAS_FAKE, APP_ENV=app_env)
    assert s.allows_dev_fallbacks and not s.is_saas_production


def test_self_hosted_always_allows_dev_fallbacks():
    assert Settings(_env_file=None, APP_ENV="staging").allows_dev_fallbacks


def test_saas_production_rejects_a_short_secret_key():
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None, **_SAAS_FAKE, APP_ENV="production", SECRET_KEY="x" * 31)


@pytest.mark.parametrize(
    ("mode", "gateway", "expected"),
    [
        ("self_hosted", "none", False),
        ("self_hosted", "fake", False),
        ("self_hosted", "mercadopago", False),
        ("saas", "none", False),
        ("saas", "fake", True),
        ("saas", "mercadopago", True),
    ],
)
def test_billing_enabled_property(mode, gateway, expected):
    extra = {"AUTH_MODE": "supabase", "APP_ENV": "development"} if mode == "saas" else {}
    s = Settings(_env_file=None, DEPLOYMENT_MODE=mode, PAYMENT_GATEWAY=gateway, **extra)
    assert s.billing_enabled is expected


def test_beta_tunables_allow_zero_and_reject_negative():
    s = Settings(_env_file=None, SIGNUP_BONUS_CREDITS=0, NEW_ACCOUNTS_PER_IP_PER_DAY=0)
    assert (s.SIGNUP_BONUS_CREDITS, s.NEW_ACCOUNTS_PER_IP_PER_DAY) == (0, 0)
    with pytest.raises(ValueError):
        Settings(_env_file=None, SIGNUP_BONUS_CREDITS=-1)
    with pytest.raises(ValueError):
        Settings(_env_file=None, NEW_ACCOUNTS_PER_IP_PER_DAY=-1)
