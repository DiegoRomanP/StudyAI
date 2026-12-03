"""Application configuration loaded from environment variables.

Centralises every tunable so the rest of the codebase never reads ``os.environ``
directly (Twelve-Factor config). Values are validated once at import time.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
import math
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Repository layout anchors so paths in .env can stay relative and portable.
BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
STORAGE_DIR = BACKEND_DIR / "storage"
DEFAULT_SECRET_KEY = "change-me-in-production"
DEV_APP_ENVS = frozenset({"development", "test", "qa"})


@dataclass(frozen=True)
class LLMCallPolicy:
    """Configuration for the bounded lifetime of one provider operation."""

    connect_timeout_seconds: float
    read_timeout_seconds: float
    total_budget_seconds: float
    max_attempts: int
    max_rate_limit_retries: int

    def __post_init__(self) -> None:
        for value in (
            self.connect_timeout_seconds,
            self.read_timeout_seconds,
            self.total_budget_seconds,
        ):
            if not math.isfinite(value) or value <= 0:
                raise ValueError("Los límites temporales de LLM deben ser finitos y positivos.")
        if self.max_attempts < 1 or self.max_rate_limit_retries < 0:
            raise ValueError("Los límites de reintento de LLM no son válidos.")


class Settings(BaseSettings):
    """Strongly-typed view over the process environment.

    The defaults are chosen so the project boots and runs end-to-end with *no*
    ``.env`` file: SQLite on disk, a local Chroma directory, and the mock LLM
    (used automatically whenever ``ANTHROPIC_API_KEY`` is empty).
    """

    model_config = SettingsConfigDict(
        # The repo-root .env holds the operator's free-AI key; backend/.env (cwd) wins on conflicts.
        env_file=(REPO_DIR / ".env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        # A boot error must not echo the env (keys, tokens) into the container logs.
        hide_input_in_errors=True,
    )

    # --- LLM -----------------------------------------------------------------
    # When empty, and no verified user credential is active, the app falls back
    # to the deterministic MockLLMProvider so the MVP remains runnable offline.
    # CLAUDE_API_KEY is accepted as an alias (ANTHROPIC_API_KEY wins when both are set).
    ANTHROPIC_API_KEY: str = Field(default="", validation_alias=AliasChoices("ANTHROPIC_API_KEY", "CLAUDE_API_KEY"))
    # Defaults follow Anthropic's guidance (Opus 4.8 is the current flagship).
    # Cheaper alternatives you may set here: claude-sonnet-5, claude-haiku-4-5.
    LLM_MODEL_PLAN: str = "claude-opus-4-8"
    LLM_MODEL_QUIZ: str = "claude-haiku-4-5"
    SAAS_LLM_PROVIDER: Literal["gemini", "anthropic"] = "gemini"
    SAAS_LLM_MODEL: str = "gemini-4-hydrogen"
    SAAS_LLM_FAST_MODEL: str = "gemini-3.8-flash"
    GEMINI_API_KEY: str = ""
    # USD per million tokens, JSON: {"<model>": [input, output, cached_input]}. Unlisted models have no cost.
    LLM_PRICES_USD_PER_MTOK: dict[str, list[float]] = {}
    LLM_MAX_RETRIES: int = Field(default=3, ge=1)
    LLM_MAX_RATE_LIMIT_RETRIES: int = Field(default=6, ge=0)
    # 4096-token generations on a large hosted model (NVIDIA NIM's 70B/405B
    # models, free-tier OpenRouter models under load, etc.) can legitimately
    # take well over a minute; plan generation runs as a background task, so
    # a generous timeout costs nothing and avoids spurious "generation failed"
    # results from calls that were simply still working.
    LLM_TIMEOUT_SECONDS: float = Field(default=180.0, gt=0, allow_inf_nan=False)
    # A generation may make several attempts, but no individual provider call
    # should occupy a worker indefinitely.
    LLM_TOTAL_BUDGET_SECONDS: float = Field(default=600.0, gt=0, allow_inf_nan=False)
    # Credential tests need prompt feedback rather than generation-sized waits.
    # ``MAX_RETRIES`` counts retries after the first attempt.
    LLM_TEST_CONNECT_TIMEOUT_SECONDS: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    LLM_TEST_READ_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0, allow_inf_nan=False)
    LLM_TEST_TOTAL_BUDGET_SECONDS: float = Field(default=45.0, gt=0, allow_inf_nan=False)
    LLM_TEST_MAX_RETRIES: int = Field(default=1, ge=0)
    LLM_TEST_MAX_RATE_LIMIT_RETRIES: int = Field(default=1, ge=0)
    # Proactive pacing between successive LLM calls within a single plan
    # generation (topic analysis, session planning, then one call per
    # session) — a free-tier RPM limit (OpenRouter's ~8 req/min, etc.) can be
    # exceeded by the pipeline's own normal call volume alone, before any
    # single call even needs to retry. Skipped entirely for MockLLMProvider so
    # local dev/tests stay instant. Raise this in `.env` for very tight tiers.
    LLM_REQUEST_PACING_SECONDS: float = Field(default=2.0, ge=0, allow_inf_nan=False)
    # Operator-provided free-tier AI (DeepSeek) for learners who have not connected their own.
    # The key lives only in the environment.
    DEEPSEEK_API_KEY: str = ""
    DEFAULT_DEEPSEEK_MODEL: str = "deepseek-flash"
    # Plan generations per learner and day on the included AI; their own key has no limit.
    FREE_AI_DAILY_LIMIT: int = Field(default=3, ge=1)
    # Study assistant messages per user and UTC day on the free AI (separate from plan uses).
    FREE_AI_ASSISTANT_DAILY_LIMIT: int = Field(default=20, ge=1)
    FREE_AI_GRADING_DAILY_LIMIT: int = Field(default=30, ge=0)
    # The free tier gets a short leash so a stalled provider fails fast.
    DEFAULT_AI_READ_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0, allow_inf_nan=False)
    DEFAULT_AI_TOTAL_BUDGET_SECONDS: float = Field(default=120.0, gt=0, allow_inf_nan=False)
    # Ollama runs on the backend host, not in the browser. This URL is operator
    # configuration rather than a user-provided override, so it cannot turn the
    # settings API into an internal-network proxy.
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_TIMEOUT_SECONDS: float = Field(default=600.0, gt=0, allow_inf_nan=False)
    OLLAMA_TOTAL_BUDGET_SECONDS: float = Field(default=600.0, gt=0, allow_inf_nan=False)
    OLLAMA_MAX_RETRIES: int = Field(default=1, ge=1)
    # Agent CLIs (Claude Code, OpenCode, Pi, Codex) launched on the backend host
    # with the operator's own login. A name is looked up on PATH; an absolute path also works.
    CLAUDE_CODE_BIN: str = "claude"
    OPENCODE_BIN: str = "opencode"
    PI_BIN: str = "pi"
    CODEX_BIN: str = "codex"
    HARNESS_TIMEOUT_SECONDS: float = Field(default=600.0, gt=0, allow_inf_nan=False)
    HARNESS_TEST_TIMEOUT_SECONDS: float = Field(default=90.0, gt=0, allow_inf_nan=False)
    HARNESS_DISCOVERY_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0, allow_inf_nan=False)

    # --- Persistence ---------------------------------------------------------
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'studyai.db').as_posix()}"
    CHROMA_PERSIST_DIR: str = (STORAGE_DIR / "chroma").as_posix()
    # "pgvector" keeps chunk embeddings in the Postgres DATABASE_URL (SaaS); "auto" = ChromaDB or in-memory.
    VECTOR_BACKEND: Literal["auto", "pgvector"] = "auto"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # --- Storage / uploads ---------------------------------------------------
    UPLOAD_DIR: str = (STORAGE_DIR / "uploads").as_posix()
    MAX_UPLOAD_MB: int = 25
    # Figures kept (and described by a vision-capable AI) per PDF; the rest are dropped.
    PDF_MAX_IMAGES: int = Field(default=20, ge=0)
    # Uploads with more pages are refused (parsing and embedding cost grow with every page).
    MAX_PDF_PAGES: int = Field(default=200, ge=1)
    PDF_PARSE_TIMEOUT_SECONDS: float = Field(default=120, gt=0)
    VISUALS_PER_PLAN: int = Field(default=4, ge=0, le=12)

    # --- App -----------------------------------------------------------------
    # Free-form label; in saas only DEV_APP_ENVS skip the production checks, so a missing or mistyped value fails closed.
    APP_ENV: str = "production"
    PUBLIC_APP_URL: str = "http://localhost:5173"
    PUBLIC_API_URL: str = "http://localhost:8001"
    # self_hosted: today's behaviour (demo user, own key, Ollama, mock allowed).
    # saas: server-side SAAS_LLM_PROVIDER key only; never the mock, never a learner's own key.
    DEPLOYMENT_MODE: Literal["self_hosted", "saas"] = "self_hosted"
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    # NoDecode: pydantic-settings otherwise tries to json.loads() env values for
    # list-typed fields *before* the CSV validator below runs, so a plain
    # comma-separated ".env" value (our documented format) would crash on boot.
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    # --- Auth (demo = single demo user; supabase = verify Supabase JWTs) -------
    AUTH_MODE: Literal["demo", "supabase"] = "demo"
    SUPABASE_URL: str = ""
    SUPABASE_JWKS_URL: str = ""
    SUPABASE_JWT_AUDIENCE: str = "authenticated"
    SUPABASE_PUBLISHABLE_KEY: str = ""

    # --- File storage (local = UPLOAD_DIR; s3 = S3-compatible, e.g. Cloudflare R2) ---
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    S3_ENDPOINT_URL: str = ""
    S3_BUCKET: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_REGION: str = "auto"

    # --- Payments (fake = no charges; mercadopago = real) ----------------------
    PAYMENT_GATEWAY: Literal["none", "fake", "mercadopago"] = "fake"
    MP_ACCESS_TOKEN: str = ""
    MP_WEBHOOK_SECRET: str = ""
    SIGNUP_BONUS_CREDITS: int = Field(default=5, ge=0)
    # Naive UTC: orders created before it may still be paid with a bare numeric reference. Set it to the deploy time.
    MP_LEGACY_REFERENCE_CUTOFF: datetime = datetime(2026, 12, 3)

    # --- Study session tuning ------------------------------------------------
    # Ebbinghaus-inspired review offsets (days) used when scheduling sessions.
    REVIEW_INTERVALS_DAYS: Annotated[list[int], NoDecode] = Field(
        default_factory=lambda: [1, 3, 7, 14, 30]
    )
    SESSION_DURATION_MINUTES: int = 25

    # --- Abuse limits (saas only; see app/core/rate_limit.py) ------------------
    # Off in tests (conftest) so suites that loop over expensive endpoints are not throttled.
    RATE_LIMIT_ENABLED: bool = True
    NEW_ACCOUNTS_PER_IP_PER_DAY: int = Field(default=20, ge=0)
    # Background tasks (indexing, plan, reinforcement) wait for a slot; see app/core/task_slots.py.
    BACKGROUND_TASK_SLOTS: int = Field(default=8, ge=1)
    BACKGROUND_TASK_SLOTS_PER_USER: int = Field(default=2, ge=1)

    @field_validator("CORS_ORIGINS", "REVIEW_INTERVALS_DAYS", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Allow list-valued settings to be provided as comma-separated strings."""
        if isinstance(value, str):
            items = [item.strip() for item in value.split(",") if item.strip()]
            return items
        return value

    @field_validator("APP_ENV")
    @classmethod
    def _normalize_app_env(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("LLM_MODEL_PLAN", "LLM_MODEL_QUIZ", "SAAS_LLM_MODEL")
    @classmethod
    def _require_nonempty_llm_model(cls, value: str) -> str:
        model = value.strip()
        if not model:
            raise ValueError("Los modelos de IA del servidor no pueden estar vacíos.")
        return model

    @model_validator(mode="after")
    def _saas_requires_supabase_auth(self) -> "Settings":
        if self.DEPLOYMENT_MODE == "saas" and self.AUTH_MODE != "supabase":
            raise ValueError("DEPLOYMENT_MODE=saas exige AUTH_MODE=supabase.")
        return self

    @model_validator(mode="after")
    def _saas_production_is_fully_configured(self) -> "Settings":
        """Refuse to boot a public deployment that would silently run on demo/dev fallbacks."""
        if self.allows_dev_fallbacks:
            return self
        problems = []
        if self.PAYMENT_GATEWAY == "fake":
            problems.append("PAYMENT_GATEWAY=fake regala créditos: usa mercadopago o none")
        elif self.PAYMENT_GATEWAY == "mercadopago" and not (
            self.MP_ACCESS_TOKEN.strip() and self.MP_WEBHOOK_SECRET.strip()
        ):
            problems.append("PAYMENT_GATEWAY=mercadopago exige MP_ACCESS_TOKEN y MP_WEBHOOK_SECRET")
        if not (self.SUPABASE_URL.strip() and self.SUPABASE_JWKS_URL.strip()):
            problems.append("AUTH_MODE=supabase exige SUPABASE_URL y SUPABASE_JWKS_URL")
        if self.STORAGE_BACKEND != "s3":
            problems.append("STORAGE_BACKEND debe ser s3 (el disco del contenedor no persiste)")
        elif not all(
            v.strip() for v in (self.S3_ENDPOINT_URL, self.S3_BUCKET, self.S3_ACCESS_KEY_ID, self.S3_SECRET_ACCESS_KEY)
        ):
            problems.append("STORAGE_BACKEND=s3 exige S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY_ID y S3_SECRET_ACCESS_KEY")
        if self.DATABASE_URL.strip().lower().startswith("sqlite"):
            problems.append("DATABASE_URL no puede ser SQLite en producción (usa Postgres)")
        if self.SECRET_KEY == DEFAULT_SECRET_KEY or len(self.SECRET_KEY.strip()) < 32:
            problems.append("SECRET_KEY debe ser un valor aleatorio propio de al menos 32 caracteres")
        if not self.saas_llm_key:
            variable = f"{self.SAAS_LLM_PROVIDER.upper()}_API_KEY"
            problems.append(f"SAAS_LLM_PROVIDER={self.SAAS_LLM_PROVIDER} exige {variable}")
        if any(o == "*" or "localhost" in o or "127.0.0.1" in o for o in self.CORS_ORIGINS):
            problems.append("CORS_ORIGINS no admite '*' ni localhost en producción")
        for variable in ("PUBLIC_APP_URL", "PUBLIC_API_URL"):
            url = getattr(self, variable).strip().lower()
            if not url.startswith("https://") or "localhost" in url or "127.0.0.1" in url:
                problems.append(f"{variable} debe ser la URL pública https")
        if problems:
            raise ValueError("Configuración de producción incompleta: " + "; ".join(problems) + ".")
        return self

    @property
    def is_saas(self) -> bool:
        return self.DEPLOYMENT_MODE == "saas"

    @property
    def billing_enabled(self) -> bool:
        return self.is_saas and self.PAYMENT_GATEWAY != "none"

    @property
    def allows_dev_fallbacks(self) -> bool:
        return not self.is_saas or self.APP_ENV in DEV_APP_ENVS

    @property
    def is_saas_production(self) -> bool:
        return self.is_saas and not self.allows_dev_fallbacks

    @property
    def has_llm_key(self) -> bool:
        return bool(self.ANTHROPIC_API_KEY.strip())

    @property
    def saas_llm_key(self) -> str:
        keys = {"gemini": self.GEMINI_API_KEY, "anthropic": self.ANTHROPIC_API_KEY}
        return keys[self.SAAS_LLM_PROVIDER].strip()

    @property
    def saas_llm_fast_model(self) -> str:
        return self.SAAS_LLM_FAST_MODEL.strip() or self.SAAS_LLM_MODEL

    @property
    def has_free_ai(self) -> bool:
        return bool(self.DEEPSEEK_API_KEY.strip())

    @property
    def default_ai_policy(self) -> LLMCallPolicy:
        return LLMCallPolicy(
            connect_timeout_seconds=min(10.0, self.DEFAULT_AI_READ_TIMEOUT_SECONDS),
            read_timeout_seconds=self.DEFAULT_AI_READ_TIMEOUT_SECONDS,
            total_budget_seconds=self.DEFAULT_AI_TOTAL_BUDGET_SECONDS,
            max_attempts=2,
            max_rate_limit_retries=1,
        )

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def external_generation_policy(self) -> LLMCallPolicy:
        return LLMCallPolicy(
            connect_timeout_seconds=self.LLM_TIMEOUT_SECONDS,
            read_timeout_seconds=self.LLM_TIMEOUT_SECONDS,
            total_budget_seconds=self.LLM_TOTAL_BUDGET_SECONDS,
            max_attempts=self.LLM_MAX_RETRIES,
            max_rate_limit_retries=self.LLM_MAX_RATE_LIMIT_RETRIES,
        )

    @property
    def external_test_policy(self) -> LLMCallPolicy:
        return LLMCallPolicy(
            connect_timeout_seconds=self.LLM_TEST_CONNECT_TIMEOUT_SECONDS,
            read_timeout_seconds=self.LLM_TEST_READ_TIMEOUT_SECONDS,
            total_budget_seconds=self.LLM_TEST_TOTAL_BUDGET_SECONDS,
            max_attempts=1 + self.LLM_TEST_MAX_RETRIES,
            max_rate_limit_retries=self.LLM_TEST_MAX_RATE_LIMIT_RETRIES,
        )

    @property
    def ollama_policy(self) -> LLMCallPolicy:
        return LLMCallPolicy(
            connect_timeout_seconds=self.OLLAMA_TIMEOUT_SECONDS,
            read_timeout_seconds=self.OLLAMA_TIMEOUT_SECONDS,
            total_budget_seconds=self.OLLAMA_TOTAL_BUDGET_SECONDS,
            max_attempts=self.OLLAMA_MAX_RETRIES,
            max_rate_limit_retries=0,
        )

    @property
    def interactive_grading_policy(self) -> LLMCallPolicy:
        return LLMCallPolicy(
            connect_timeout_seconds=5.0,
            read_timeout_seconds=25.0,
            total_budget_seconds=40.0,
            max_attempts=2,
            max_rate_limit_retries=1,
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached singleton so env parsing happens exactly once."""
    return Settings()
