from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0005_byok_five_providers"
down_revision: str | None = "0004_admin_role_and_ledger_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RETIRED_PROVIDERS = (
    "GLM",
    "HUGGINGFACE",
    "OPENROUTER",
    "NVIDIA",
    "OLLAMA",
    "CLAUDE_CODE",
    "OPENCODE",
    "PI",
    "CODEX",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE llmprovidername ADD VALUE IF NOT EXISTS 'XAI'")

    bind.execute(
        sa.text(
            "DELETE FROM llm_credentials WHERE CAST(provider AS TEXT) IN :providers"
        ).bindparams(sa.bindparam("providers", expanding=True)),
        {"providers": list(_RETIRED_PROVIDERS)},
    )


def downgrade() -> None:
    pass
