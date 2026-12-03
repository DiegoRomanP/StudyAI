from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.user_repository import UserRepository


def get_session_factory():
    from app.db.session import SessionLocal

    return SessionLocal


def set_admin_role(db: Session, *, email: str, is_admin: bool) -> User:
    normalized = email.strip().lower()
    user = UserRepository(db).find_by_email(normalized)
    if user is None:
        raise ValueError(f"Usuario no encontrado: {normalized}")
    user.is_admin = is_admin
    db.commit()
    db.refresh(user)
    return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Grant or revoke admin role for an existing user.")
    parser.add_argument("--email", required=True, help="User email address")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--grant", dest="is_admin", action="store_true")
    mode.add_argument("--revoke", dest="is_admin", action="store_false")
    args = parser.parse_args(argv)

    session_factory = get_session_factory()
    with session_factory() as db:
        try:
            user = set_admin_role(db, email=args.email, is_admin=args.is_admin)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1

    action = "granted" if args.is_admin else "revoked"
    print(f"Admin role {action} for user_id={user.id} email={user.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
