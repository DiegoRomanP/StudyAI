from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.repositories.admin_repository import AdminRepository
from app.schemas.admin import (
    AdminCreditAdjustResponse,
    AdminCreditLedgerEntryResponse,
    AdminOverviewResponse,
    AdminUserDetailResponse,
    AdminUsersPageResponse,
)
from app.services.credit_service import CreditService


class AdminService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AdminRepository(db)

    def overview(self, days: int) -> AdminOverviewResponse:
        return self.repo.overview(days)

    def list_users(self, *, q: str, limit: int, offset: int) -> AdminUsersPageResponse:
        return self.repo.list_users(q=q, limit=limit, offset=offset)

    def get_user_detail(self, user_id: int) -> AdminUserDetailResponse:
        detail = self.repo.get_user_detail(user_id)
        if detail is None:
            raise NotFoundError("Usuario no encontrado.")
        return detail

    def adjust_credits(
        self,
        user_id: int,
        *,
        delta: int,
        note: str,
        idempotency_key: str,
        actor_user_id: int,
    ) -> AdminCreditAdjustResponse:
        entry, bal = CreditService(self.db).adjust_credits(
            user_id,
            delta=delta,
            note=note,
            idempotency_key=idempotency_key,
            actor_user_id=actor_user_id,
        )
        return AdminCreditAdjustResponse(
            ledger_entry=AdminCreditLedgerEntryResponse.model_validate(entry),
            credit_balance=bal.purchased,
            pass_credits=bal.pass_credits,
            total_credits=bal.total,
        )
