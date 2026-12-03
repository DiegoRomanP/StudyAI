"""Admin DTOs (contract: docs/api_contract.yaml, /admin/*)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.models.billing import OrderStatus, PaymentGatewayName
from app.models.credit_ledger import CreditReason, CreditSource
from app.models.plan import PlanStatus


class AdminOverviewUsers(BaseModel):
    total: int
    new: int
    verified: int
    active_pass: int
    paid_users: int


class AdminOverviewPlans(BaseModel):
    total: int
    processing: int
    ready: int
    failed: int
    failure_rate: float


class AdminOverviewLLMModelRow(BaseModel):
    provider: str
    model: str
    calls: int
    failed_calls: int
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    cost_usd: float


class AdminOverviewDailyPoint(BaseModel):
    date: str
    calls: int
    failed_calls: int
    cost_usd: float
    new_users: int
    plans_created: int


class AdminOverviewLLM(BaseModel):
    calls: int
    failed_calls: int
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    cost_usd: float
    avg_cost_per_plan_usd: float
    avg_cost_per_reinforcement_usd: float
    by_model: list[AdminOverviewLLMModelRow]
    daily: list[AdminOverviewDailyPoint]


class AdminOverviewCredits(BaseModel):
    total_purchased_balance: int
    total_pass_balance: int
    granted_in_period: int
    spent_in_period: int
    admin_adjusted_in_period: int


class AdminOverviewOrders(BaseModel):
    paid_count: int
    pending_count: int
    failed_count: int
    revenue_cents: int
    currency: str


class AdminOverviewResponse(BaseModel):
    days: int
    users: AdminOverviewUsers
    plans: AdminOverviewPlans
    llm_usage: AdminOverviewLLM
    credits: AdminOverviewCredits
    orders: AdminOverviewOrders


class AdminUserRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    is_admin: bool
    email_verified_at: datetime | None
    created_at: datetime
    credit_balance: int
    pass_credits: int
    pass_expires_at: datetime | None
    tier: Literal["free", "credits", "pass"]
    plans_ready: int
    plans_failed: int
    llm_cost_usd: float
    paid_orders_count: int
    total_spent_cents: int


class AdminUsersPageResponse(BaseModel):
    items: list[AdminUserRow]
    total: int
    limit: int
    offset: int


class AdminCreditLedgerEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delta: int
    reason: CreditReason
    source: CreditSource
    reference_type: str | None
    reference_id: int | None
    balance_after: int
    actor_user_id: int | None
    note: str | None
    created_at: datetime


class AdminUserOrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_code: str
    status: OrderStatus
    amount_cents: int
    currency: str
    gateway: PaymentGatewayName
    created_at: datetime
    paid_at: datetime | None


class AdminUserPlanSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: PlanStatus
    created_at: datetime


class AdminUserLLMTotals(BaseModel):
    calls: int
    failed_calls: int
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    cost_usd: float


class AdminUserDetailResponse(BaseModel):
    user: AdminUserRow
    ledger: list[AdminCreditLedgerEntryResponse]
    orders: list[AdminUserOrderSummary]
    plans: list[AdminUserPlanSummary]
    llm_totals: AdminUserLLMTotals


class AdminCreditAdjustRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delta: int
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)]
    idempotency_key: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

    @field_validator("delta")
    @classmethod
    def _delta_nonzero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("delta debe ser distinto de cero.")
        return value


class AdminCreditAdjustResponse(BaseModel):
    ledger_entry: AdminCreditLedgerEntryResponse
    credit_balance: int
    pass_credits: int
    total_credits: int
