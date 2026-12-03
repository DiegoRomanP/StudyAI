from __future__ import annotations

import enum

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import (
    AdminCreditAdjustRequest,
    AdminCreditAdjustResponse,
    AdminOverviewResponse,
    AdminUserDetailResponse,
    AdminUsersPageResponse,
)
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

ADMIN_READ_LIMIT = rate_limit("admin_read", limit=60, window_seconds=60)
ADMIN_CREDIT_ADJUST_LIMIT = rate_limit("admin_credit_adjust", limit=30, window_seconds=60)


class OverviewDays(int, enum.Enum):
    ALL = 0
    DAYS_7 = 7
    DAYS_30 = 30
    DAYS_90 = 90


@router.get("/overview", response_model=AdminOverviewResponse, dependencies=[Depends(ADMIN_READ_LIMIT)])
def get_overview(
    days: OverviewDays = Query(default=OverviewDays.DAYS_30),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    return AdminService(db).overview(days.value)


@router.get("/users", response_model=AdminUsersPageResponse, dependencies=[Depends(ADMIN_READ_LIMIT)])
def list_users(
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AdminUsersPageResponse:
    return AdminService(db).list_users(q=q, limit=limit, offset=offset)


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse, dependencies=[Depends(ADMIN_READ_LIMIT)])
def get_user_detail(
    user_id: int,
    db: Session = Depends(get_db),
) -> AdminUserDetailResponse:
    return AdminService(db).get_user_detail(user_id)


@router.post(
    "/users/{user_id}/credits/adjust",
    response_model=AdminCreditAdjustResponse,
    dependencies=[Depends(ADMIN_CREDIT_ADJUST_LIMIT)],
)
def adjust_user_credits(
    user_id: int,
    body: AdminCreditAdjustRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> AdminCreditAdjustResponse:
    return AdminService(db).adjust_credits(
        user_id,
        delta=body.delta,
        note=body.note,
        idempotency_key=body.idempotency_key,
        actor_user_id=admin.id,
    )
