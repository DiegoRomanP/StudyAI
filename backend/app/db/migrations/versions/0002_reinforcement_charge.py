"""Remember the credit of a reinforcement so a restart can refund it.

Revision ID: 0002_reinforcement_charge
Revises: 0001_baseline
Create Date: 2026-12-01
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0002_reinforcement_charge"
down_revision: str | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("reinforcement_charge_ledger_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "reinforcement_charge_ledger_id")
