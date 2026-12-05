"""Just-in-time user provisioning for verified Supabase identities."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import AuthClaims
from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.models.user import User
from app.repositories.user_repository import UserRepository


def get_or_create_supabase_user(db: Session, claims: AuthClaims, client_host: str | None = None) -> User:
    repo = UserRepository(db)
    user = repo.find_by_supabase_id(claims.sub)
    if user is not None:
        return user
    owner = repo.find_by_email(claims.email)
    if owner is not None:
        if owner.supabase_user_id == claims.sub:  # a concurrent first request created it just now
            return owner
        raise ConflictError("Ese correo ya pertenece a otra cuenta.", "AUTH_EMAIL_CONFLICT")
    limit_per_day = get_settings().NEW_ACCOUNTS_PER_IP_PER_DAY
    if limit_per_day > 0:
        from app.core.rate_limit import limit_ip

        limit_ip("new_account", client_host, limit_per_day, 86400)
    user = User(email=claims.email, supabase_user_id=claims.sub, email_verified_at=datetime.now(timezone.utc))
    try:
        repo.save(user)
    except IntegrityError:
        # A concurrent first request won the race: reuse its row, or report the email clash.
        db.rollback()
        user = repo.find_by_supabase_id(claims.sub)
        if user is None:
            raise ConflictError("Ese correo ya pertenece a otra cuenta.", "AUTH_EMAIL_CONFLICT") from None
        return user
    return user
