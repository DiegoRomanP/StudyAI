from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0004_admin_role_and_ledger_audit"
down_revision: str | None = "0003_grading_quota"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "credit_ledger",
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "credit_ledger",
        sa.Column("note", sa.String(length=255), nullable=True),
    )
    op.create_foreign_key(
        "fk_credit_ledger_actor_user_id_users",
        "credit_ledger",
        "users",
        ["actor_user_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_credit_ledger_actor_user_id_users", "credit_ledger", type_="foreignkey")
    op.drop_column("credit_ledger", "note")
    op.drop_column("credit_ledger", "actor_user_id")
    op.drop_column("users", "is_admin")
