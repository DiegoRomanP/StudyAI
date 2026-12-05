"""Database bootstrap.

self_hosted (SQLite/demo): tables come from ``create_all`` plus additive backfills, zero migration steps.
saas: the schema is Alembic's (``alembic upgrade head`` runs before the API); startup only seeds data.
"""

from __future__ import annotations

from sqlalchemy import Index, bindparam, inspect, text

from app.api.deps import DEFAULT_USER_EMAIL, DEFAULT_USER_ID
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.llm.credential_state import verification_fingerprint
from app.models.llm_credential import LLMCredential, LLMProviderName, RETIRED_PROVIDER_NAMES
from app.models.billing import Product, ProductKind
from app.models.plan import Plan
from app.models.user import User

logger = get_logger(__name__)

# Providers registered after the native PostgreSQL enum type was first created.
_BACKFILLED_PROVIDER_NAMES = (
    LLMProviderName.GEMINI,
    LLMProviderName.DEEPSEEK,
    LLMProviderName.XAI,
)


def _ensure_provider_enum_values() -> None:
    """Add later providers to existing PostgreSQL provider enums after table creation.

    SQLAlchemy creates a missing native enum type but does not alter an existing
    type when the Python enum grows. Keep this additive backfill PostgreSQL-only;
    SQLite stores provider names as strings and needs no schema change.
    """
    if engine.dialect.name != "postgresql":
        return

    provider_enum = LLMCredential.__table__.c.provider.type
    if not provider_enum.name:
        raise RuntimeError("The LLM provider enum must have a database type name.")

    preparer = engine.dialect.identifier_preparer
    type_name = preparer.quote(provider_enum.name)
    if provider_enum.schema:
        type_name = f"{preparer.quote_schema(provider_enum.schema)}.{type_name}"
    with engine.begin() as conn:
        for provider in _BACKFILLED_PROVIDER_NAMES:
            enum_value = provider.value.replace("'", "''")
            conn.exec_driver_sql(f"ALTER TYPE {type_name} ADD VALUE IF NOT EXISTS '{enum_value}'")
    logger.info(
        "Migrated llm_credentials provider enum: ensured %s labels",
        ", ".join(provider.value for provider in _BACKFILLED_PROVIDER_NAMES),
    )


def _purge_retired_provider_credentials() -> None:
    """Delete credentials of removed providers before anything loads them.

    The ORM enum no longer knows those names, so a leftover row would raise
    ``LookupError`` on every credential listing and provider resolution.
    """
    if "llm_credentials" not in inspect(engine).get_table_names():
        return
    with engine.begin() as conn:
        result = conn.execute(
            # CAST: PostgreSQL stores a native enum that won't compare to text params.
            text("DELETE FROM llm_credentials WHERE CAST(provider AS TEXT) IN :providers").bindparams(
                bindparam("providers", expanding=True)
            ),
            {"providers": list(RETIRED_PROVIDER_NAMES)},
        )
    if result.rowcount:
        logger.info("Removed %d credential(s) of retired LLM providers", result.rowcount)


def init_db() -> None:
    """Prepare the schema (self_hosted only) and seed the data every mode needs."""
    if get_settings().is_saas:
        _purge_retired_provider_credentials()
    else:
        _create_schema()
    _seed_default_user()
    _seed_products()
    sync_id_sequences()
    _enable_row_level_security()


def _create_schema() -> None:
    """create_all plus additive backfills for SQLite files older than a column; saas uses Alembic."""
    Base.metadata.create_all(bind=engine)
    _ensure_provider_enum_values()
    _ensure_document_error_message_column()
    _ensure_plan_error_message_column()
    _ensure_plan_idempotency_columns()
    _ensure_plan_generation_columns()
    _ensure_free_ai_assistant_column()
    _ensure_free_ai_grading_column()
    _ensure_user_auth_columns()
    _ensure_admin_and_ledger_audit_columns()
    _ensure_credit_columns()
    _ensure_goal_deleted_at_column()
    _ensure_goal_exam_date_column()
    _purge_retired_provider_credentials()  # before the verification backfill loads credential rows
    _ensure_llm_verification_columns()
    _ensure_adaptive_route_columns()
    _ensure_adaptive_content_columns()
    _ensure_activity_columns()


def _enable_row_level_security() -> None:
    """Close Supabase's REST API over our tables: RLS with no policies denies its anon and
    authenticated roles, while the backend connects as the owner and is unaffected."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table in inspect(engine).get_table_names():
            conn.execute(text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))


def sync_id_sequences() -> None:
    """Move each Postgres ``id`` sequence past the largest stored id.

    Rows inserted with an explicit id (the seeded demo user, copied data) don't advance
    the sequence, so the next autoincrement insert would collide with them. SQLite needs nothing.
    """
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if "id" not in table.c or not table.c.id.autoincrement:
                continue
            sequence = conn.execute(text("SELECT pg_get_serial_sequence(:t, 'id')"), {"t": table.name}).scalar()
            if sequence:
                conn.execute(
                    text(f"SELECT setval(:s, COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table.name}"),
                    {"s": sequence},
                )


def _ensure_document_error_message_column() -> None:
    """Additive backfill for DBs created before ``Document.error_message`` existed.

    ``create_all`` only creates missing tables, never alters existing ones, so a
    pre-existing SQLite file needs this column added by hand. No-op once present.
    """
    columns = {c["name"] for c in inspect(engine).get_columns("documents")}
    if "error_message" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE documents ADD COLUMN error_message VARCHAR(1024) DEFAULT ''"))
        logger.info("Migrated documents table: added error_message column")


def _ensure_plan_error_message_column() -> None:
    """Additive backfill for plans created before failure messages existed."""
    columns = {column["name"] for column in inspect(engine).get_columns("plans")}
    if "error_message" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE plans ADD COLUMN error_message VARCHAR(1024) DEFAULT ''"))
        logger.info("Migrated plans table: added error_message column")


def _ensure_plan_idempotency_columns() -> None:
    """Add the idempotency fields and uniqueness boundary to existing plans."""
    columns = {column["name"] for column in inspect(engine).get_columns("plans")}
    additions = {
        "idempotency_key": "VARCHAR(255)",
        "idempotency_request_hash": "VARCHAR(64)",
    }
    with engine.begin() as conn:
        for name, definition in additions.items():
            if name not in columns:
                conn.execute(text(f"ALTER TABLE plans ADD COLUMN {name} {definition}"))
                logger.info("Migrated plans table: added %s column", name)

    expected_columns = {"user_id", "idempotency_key"}
    inspector = inspect(engine)
    has_unique_boundary = any(
        set(constraint.get("column_names") or []) == expected_columns
        for constraint in inspector.get_unique_constraints("plans")
    ) or any(
        index.get("unique")
        and set(index.get("column_names") or []) == expected_columns
        for index in inspector.get_indexes("plans")
    )
    if not has_unique_boundary:
        Index(
            "uq_plans_user_idempotency_key",
            Plan.user_id,
            Plan.idempotency_key,
            unique=True,
        ).create(bind=engine, checkfirst=True)
        logger.info("Migrated plans table: added idempotency unique index")


def _add_missing_columns(table: str, definitions: dict[str, str]) -> None:
    """Add each column that an older database lacks (portable DDL, no-op once present)."""
    if table not in inspect(engine).get_table_names():
        return
    columns = {column["name"] for column in inspect(engine).get_columns(table)}
    with engine.begin() as conn:
        for name, definition in definitions.items():
            if name not in columns:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
                logger.info("Migrated %s table: added %s column", table, name)


def _ensure_user_auth_columns() -> None:
    _add_missing_columns("users", {"supabase_user_id": "VARCHAR(64)", "email_verified_at": "TIMESTAMP"})
    if "users" in inspect(engine).get_table_names():
        with engine.begin() as conn:
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_user_id ON users (supabase_user_id)"))


def _ensure_admin_and_ledger_audit_columns() -> None:
    _add_missing_columns("users", {"is_admin": "BOOLEAN NOT NULL DEFAULT FALSE"})
    _add_missing_columns("credit_ledger", {"actor_user_id": "INTEGER", "note": "VARCHAR(255)"})


def _ensure_credit_columns() -> None:
    """Credit caches on users and the charge links on plans (F1/F2/F3)."""
    _add_missing_columns(
        "users",
        {
            "credit_balance": "INTEGER NOT NULL DEFAULT 0",
            "pass_credits": "INTEGER NOT NULL DEFAULT 0",
            "pass_expires_at": "TIMESTAMP",
        },
    )
    _add_missing_columns("plans", {"charge_ledger_id": "INTEGER"})
    _add_missing_columns("goals", {"archived_at": "TIMESTAMP"})


def _ensure_goal_deleted_at_column() -> None:
    _add_missing_columns("goals", {"deleted_at": "TIMESTAMP"})


def _ensure_goal_exam_date_column() -> None:
    _add_missing_columns("goals", {"exam_date": "DATE"})


def _ensure_free_ai_assistant_column() -> None:
    _add_missing_columns("free_ai_usage", {"assistant_uses": "INTEGER NOT NULL DEFAULT 0"})


def _ensure_free_ai_grading_column() -> None:
    _add_missing_columns("free_ai_usage", {"grading_uses": "INTEGER NOT NULL DEFAULT 0"})


def _ensure_plan_generation_columns() -> None:
    """Additive backfill for resumable generation progress and the spent free-AI day."""
    _add_missing_columns(
        "plans",
        {
            "progress_stage": "VARCHAR(16)",
            "progress_done": "INTEGER NOT NULL DEFAULT 0",
            "progress_total": "INTEGER NOT NULL DEFAULT 0",
            "free_ai_use_date": "DATE",
        },
    )


def _ensure_adaptive_route_columns() -> None:
    """Additive backfill for the adaptive route (session kind/date, topic mastery)."""
    _add_missing_columns(
        "sessions",
        {
            "kind": "VARCHAR(16) NOT NULL DEFAULT 'NEW'",
            "topic_id": "INTEGER",
            "scheduled_date": "DATE",
            "review_points": "JSON",
            "reinforcement_status": "VARCHAR(16) NOT NULL DEFAULT 'NONE'",
            "reinforcement_error": "VARCHAR(1024) NOT NULL DEFAULT ''",
            "reinforcement_run_token": "VARCHAR(32)",
            "reinforcement_charge_ledger_id": "INTEGER",
        },
    )
    _add_missing_columns("plan_topics", {"mastery": "FLOAT", "review_box": "INTEGER NOT NULL DEFAULT 0"})
    _add_missing_columns("quiz_questions", {"source_question_id": "INTEGER"})
    if "sessions" in inspect(engine).get_table_names():
        with engine.begin() as conn:
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sessions_topic_id ON sessions (topic_id)"))


def _ensure_adaptive_content_columns() -> None:
    """Add v2 pedagogy columns without rewriting existing v1 rows."""
    _add_missing_columns(
        "plans",
        {
            "content_version": "INTEGER NOT NULL DEFAULT 1",
            "subject_hint": "VARCHAR(16)",
            "profile_hint": "VARCHAR(32)",
            "generation_goal_type": "VARCHAR(16)",
        },
    )
    _add_missing_columns("plan_topics", {"pedagogy_snapshot": "JSON"})
    _add_missing_columns(
        "session_materials",
        {
            "pedagogy_snapshot": "JSON",
            "lesson_blocks": "JSON",
        },
    )
    _add_missing_columns(
        "quizzes",
        {
            "adaptive_assessment": "JSON",
            "assessment_revision": "VARCHAR(255)",
            "assessment_state": "VARCHAR(16)",
        },
    )


def _ensure_activity_columns() -> None:
    for table in ("documents", "plans", "sessions", "quizzes"):
        _add_missing_columns(table, {"updated_at": "TIMESTAMP"})


def _ensure_llm_verification_columns() -> None:
    """Backfill verification state for installations created before IA-01.

    A historical model name is not evidence that its current key/model/URL was
    successfully tested, so legacy active credentials are made inactive once.
    """
    tables = inspect(engine).get_table_names()
    if "llm_credentials" not in tables:
        return

    columns = {column["name"] for column in inspect(engine).get_columns("llm_credentials")}
    additions = {
        "config_revision": "INTEGER NOT NULL DEFAULT 1",
        "verified_revision": "INTEGER",
        "verified_at": "DATETIME",
        "verified_fingerprint": "VARCHAR(64)",
    }
    with engine.begin() as conn:
        for name, definition in additions.items():
            if name not in columns:
                conn.execute(text(f"ALTER TABLE llm_credentials ADD COLUMN {name} {definition}"))
                logger.info("Migrated llm_credentials table: added %s column", name)
        conn.execute(text("UPDATE llm_credentials SET config_revision = 1 WHERE config_revision IS NULL OR config_revision < 1"))
        rows = conn.execute(
            text("SELECT id, provider, model, base_url, config_revision, verified_revision, verified_at, verified_fingerprint, is_active FROM llm_credentials")
        ).mappings()
        invalid_ids = []
        for row in rows:
            try:
                credential = LLMCredential(
                    provider=LLMProviderName(row["provider"]),
                    model=row["model"] or "",
                    base_url=row["base_url"] or "",
                    config_revision=row["config_revision"],
                )
                valid = bool(
                    credential.model
                    and row["verified_at"] is not None
                    and row["verified_revision"] == credential.config_revision
                    and row["verified_fingerprint"] == verification_fingerprint(credential)
                )
            except (KeyError, ValueError):
                valid = False
            if not valid:
                invalid_ids.append(row["id"])
        if invalid_ids:
            for credential_id in invalid_ids:
                conn.execute(
                    text(
                        "UPDATE llm_credentials "
                        "SET is_active = FALSE, verified_revision = NULL, verified_at = NULL, "
                        "verified_fingerprint = NULL WHERE id = :credential_id"
                    ),
                    {"credential_id": credential_id},
                )
        conn.execute(
            text(
                "UPDATE llm_credentials SET is_active = FALSE WHERE is_active = TRUE AND id NOT IN "
                "(SELECT MAX(id) FROM llm_credentials WHERE is_active = TRUE GROUP BY user_id)"
            )
        )
        if engine.dialect.name == "sqlite":
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_llm_credential_active_user ON llm_credentials (user_id) WHERE is_active = 1"))


# D12 (provisional prices, céntimos de sol). Seeded only into an empty table: edit them in the database.
SEED_PRODUCTS = (
    dict(code="pack_10", name="Paquete de 10 créditos", kind=ProductKind.PACK, price_cents=490, credits=10),
    dict(code="pack_60", name="Paquete de 60 créditos", kind=ProductKind.PACK, price_cents=1990, credits=60),
    dict(code="pass_30d", name="Pase de 30 días", kind=ProductKind.PASS, price_cents=3490, credits=150, pass_days=30),
)


def _seed_products() -> None:
    with SessionLocal() as db:
        if db.query(Product.id).first() is None:
            db.add_all(Product(currency="PEN", **p) for p in SEED_PRODUCTS)
            db.commit()
            logger.info("Seeded %s products", len(SEED_PRODUCTS))


def _seed_default_user() -> None:
    db = SessionLocal()
    try:
        if db.get(User, DEFAULT_USER_ID) is None:
            db.add(User(id=DEFAULT_USER_ID, email=DEFAULT_USER_EMAIL))
            db.commit()
            logger.info("Seeded default user id=%s", DEFAULT_USER_ID)
    finally:
        db.close()
