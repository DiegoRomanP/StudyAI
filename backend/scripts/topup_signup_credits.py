from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.disposable_domains import is_disposable_email, normalize_email
from app.models.credit_ledger import CreditLedger, CreditReason, CreditSource
from app.models.user import User
from app.repositories.credit_repository import CreditRepository
from app.services.credit_service import CreditService

TARGET = 10


def topup_signup_credits(db: Session, *, dry_run: bool) -> list[tuple[int, int]]:
    users = db.execute(
        select(User.id, User.email, User.credit_balance)
        .where(User.supabase_user_id.is_not(None))
        .order_by(User.id)
        .with_for_update()
    ).all()
    signup_rows = {
        key: (user_id, reason)
        for key, user_id, reason in db.execute(
            select(CreditLedger.idempotency_key, CreditLedger.user_id, CreditLedger.reason)
            .where(CreditLedger.idempotency_key.startswith("signup_bonus:"))
        )
    }
    beneficiaries = {}
    for user in users:
        inbox = normalize_email(user.email)
        if inbox not in beneficiaries or signup_rows.get(f"signup_bonus:{inbox}", (None,))[0] == user.id:
            beneficiaries[inbox] = user
    changes: list[tuple[int, int]] = []
    for inbox, (user_id, email, balance) in beneficiaries.items():
        signup_key, topup_key = f"signup_bonus:{inbox}", f"signup_topup:{inbox}:{TARGET}"
        signup = signup_rows.get(signup_key)
        if (
            balance >= TARGET
            or is_disposable_email(email)
            or (signup is not None and signup[1] is CreditReason.ADMIN_ADJUSTMENT)
            or CreditRepository(db).find_id_by_key(topup_key) is not None
        ):
            continue
        if not dry_run:
            CreditService(db).grant(
                user_id, delta=TARGET - balance, reason=CreditReason.ADMIN_ADJUSTMENT,
                source=CreditSource.PURCHASED, idempotency_key=topup_key if signup else signup_key,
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
