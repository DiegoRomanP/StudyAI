from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.disposable_domains import is_disposable_email
from app.models.credit_ledger import CreditReason, CreditSource
from app.models.user import User
from app.repositories.credit_repository import CreditRepository
from app.services.credit_service import CreditService

TARGET = 10


def topup_signup_credits(db: Session, *, dry_run: bool) -> list[tuple[int, int]]:
    users = db.execute(
        select(User.id, User.email, User.credit_balance)
        .where(User.supabase_user_id.is_not(None), User.credit_balance < TARGET)
        .order_by(User.id)
        .with_for_update()
    ).all()
    changes: list[tuple[int, int]] = []
    for user_id, email, balance in users:
        key = f"signup_topup:{user_id}:{TARGET}"
        if is_disposable_email(email) or CreditRepository(db).find_id_by_key(key) is not None:
            continue
        if not dry_run:
            CreditService(db).grant(
                user_id, delta=TARGET - balance, reason=CreditReason.ADMIN_ADJUSTMENT,
                source=CreditSource.PURCHASED, idempotency_key=key,
                note=f"Saldo de créditos gratis completado a {TARGET}", commit=False,
            )
        changes.append((user_id, TARGET - balance))
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Complete registered users' free credits up to {TARGET}.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        changes = topup_signup_credits(db, dry_run=args.dry_run)

    print(f"[{'DRY-RUN' if args.dry_run else 'APPLIED'}] users={len(changes)} credits={sum(d for _, d in changes)}")
    for user_id, delta in changes:
        print(f"  user_id={user_id} +{delta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
