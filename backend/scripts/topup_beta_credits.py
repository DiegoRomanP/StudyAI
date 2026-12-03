from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DEFAULT_USER_EMAIL
from app.core.disposable_domains import is_disposable_email
from app.models.credit_ledger import CreditReason, CreditSource
from app.models.user import User
from app.repositories.credit_repository import CreditRepository
from app.services.credit_service import CreditService


def get_session_factory():
    from app.db.session import SessionLocal

    return SessionLocal


def topup_beta_credits(db: Session, *, target: int = 5, apply: bool = False) -> list[dict[str, int]]:
    if target <= 0:
        return []
    credit_repo = CreditRepository(db)
    credit_service = CreditService(db)
    users = db.scalars(select(User).where(User.credit_balance < target).order_by(User.id)).all()
    changes: list[dict[str, int]] = []
    for user in users:
        if user.email == DEFAULT_USER_EMAIL or is_disposable_email(user.email):
            continue
        key = f"beta_bonus_topup:{user.id}:{target}"
        if credit_repo.find_id_by_key(key) is not None:
            continue
        before = user.credit_balance
        delta = target - before
        if delta <= 0:
            continue
        if apply:
            credit_service.grant(
                user.id,
                delta=delta,
                reason=CreditReason.ADMIN_ADJUSTMENT,
                source=CreditSource.PURCHASED,
                idempotency_key=key,
            )
        changes.append({"user_id": user.id, "before": before, "delta": delta, "after": before + delta})
    return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Top up SaaS user credit balances to the beta target.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", dest="apply", action="store_false")
    mode.add_argument("--apply", dest="apply", action="store_true")
    parser.add_argument("--target", type=int, default=5)
    parser.set_defaults(apply=False)
    args = parser.parse_args(argv)
    if args.target < 0:
        parser.error("--target debe ser >= 0")

    session_factory = get_session_factory()
    with session_factory() as db:
        changes = topup_beta_credits(db, target=args.target, apply=args.apply)

    label = "APPLIED" if args.apply else "DRY-RUN"
    print(f"[{label}] target={args.target} users={len(changes)}")
    for item in changes:
        print(f"  user_id={item['user_id']} {item['before']} -> {item['after']} (+{item['delta']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
