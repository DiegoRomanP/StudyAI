import pytest

from app.core.config import Settings


def test_defaults_are_self_hosted_demo(monkeypatch):
    for k in (
        "DEPLOYMENT_MODE", "AUTH_MODE", "STORAGE_BACKEND", "APP_ENV", "NEW_ACCOUNTS_PER_IP_PER_DAY",
    ):
        monkeypatch.delenv(k, raising=False)
    s = Settings(_env_file=None)
    assert (s.DEPLOYMENT_MODE, s.AUTH_MODE, s.STORAGE_BACKEND) == ("self_hosted", "demo", "local")
    assert s.APP_ENV == "production" and s.S3_REGION == "auto"
    assert (s.NEW_ACCOUNTS_PER_IP_PER_DAY, s.FREE_MAX_DOCUMENTS_PER_USER, s.FREE_MAX_ACTIVE_GOALS_PER_USER) == (20, 15, 10)
    assert not (s.SUPABASE_URL or s.S3_BUCKET)
    assert s.PUBLIC_APP_URL == "http://localhost:5173" and s.PUBLIC_API_URL == "http://localhost:8001"


_SAAS_FAKE = dict(DEPLOYMENT_MODE="saas", AUTH_MODE="supabase")


@pytest.mark.parametrize("app_env", [None, "staging", "prod", "Production"])
def test_saas_outside_the_dev_whitelist_fails_closed(monkeypatch, app_env):
    monkeypatch.delenv("APP_ENV", raising=False)
    extra = {} if app_env is None else {"APP_ENV": app_env}
    with pytest.raises(ValueError, match="SECRET_KEY"):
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


def test_beta_tunables_allow_zero_and_reject_negative():
    assert Settings(_env_file=None, NEW_ACCOUNTS_PER_IP_PER_DAY=0).NEW_ACCOUNTS_PER_IP_PER_DAY == 0
    with pytest.raises(ValueError):
        Settings(_env_file=None, NEW_ACCOUNTS_PER_IP_PER_DAY=-1)
