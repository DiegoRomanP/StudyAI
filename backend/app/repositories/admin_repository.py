from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, case, distinct, func, or_, select
from sqlalchemy.orm import Session

from app.models.billing import Order, OrderStatus
from app.models.credit_ledger import CreditLedger, CreditReason
from app.models.llm_usage import LLMUsageRecord
from app.models.plan import Plan, PlanStatus
from app.models.user import User
from app.schemas.admin import (
    AdminCreditLedgerEntryResponse,
    AdminOverviewCredits,
    AdminOverviewDailyPoint,
    AdminOverviewLLM,
    AdminOverviewLLMModelRow,
    AdminOverviewOrders,
    AdminOverviewPlans,
    AdminOverviewResponse,
    AdminOverviewUsers,
    AdminUserDetailResponse,
    AdminUserLLMTotals,
    AdminUserOrderSummary,
    AdminUserPlanSummary,
    AdminUserRow,
    AdminUsersPageResponse,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class AdminRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def overview(self, days: int) -> AdminOverviewResponse:
        now = _now()
        cutoff = now - timedelta(days=days) if days > 0 else None

        user_new_expr = (
            func.count(User.id)
            if cutoff is None
            else func.coalesce(func.sum(case((User.created_at >= cutoff, 1), else_=0)), 0)
        )
        user_row = self.db.execute(
            select(
                func.count(User.id).label("total"),
                user_new_expr.label("new"),
                func.coalesce(func.sum(case((User.email_verified_at.is_not(None), 1), else_=0)), 0).label("verified"),
                func.coalesce(
                    func.sum(case((and_(User.pass_expires_at.is_not(None), User.pass_expires_at > now), 1), else_=0)),
                    0,
                ).label("active_pass"),
            )
        ).one()

        paid_users = (
            self.db.scalar(
                select(func.count(distinct(Order.user_id))).where(Order.status == OrderStatus.PAID)
            )
            or 0
        )

        users_dto = AdminOverviewUsers(
            total=int(user_row.total or 0),
            new=int(user_row.new or 0),
            verified=int(user_row.verified or 0),
            active_pass=int(user_row.active_pass or 0),
            paid_users=int(paid_users),
        )

        plan_stmt = select(
            func.count(Plan.id).label("total"),
            func.coalesce(func.sum(case((Plan.status == PlanStatus.PROCESSING, 1), else_=0)), 0).label("processing"),
            func.coalesce(func.sum(case((Plan.status == PlanStatus.READY, 1), else_=0)), 0).label("ready"),
            func.coalesce(func.sum(case((Plan.status == PlanStatus.FAILED, 1), else_=0)), 0).label("failed"),
        )
        if cutoff is not None:
            plan_stmt = plan_stmt.where(Plan.created_at >= cutoff)
        plan_row = self.db.execute(plan_stmt).one()
        plan_total = int(plan_row.total or 0)
        plan_failed = int(plan_row.failed or 0)
        plans_dto = AdminOverviewPlans(
            total=plan_total,
            processing=int(plan_row.processing or 0),
            ready=int(plan_row.ready or 0),
            failed=plan_failed,
            failure_rate=round(plan_failed / plan_total, 4) if plan_total > 0 else 0.0,
        )

        llm_stmt = select(
            func.count(LLMUsageRecord.id).label("calls"),
            func.coalesce(func.sum(case((LLMUsageRecord.success.is_(False), 1), else_=0)), 0).label("failed_calls"),
            func.coalesce(func.sum(LLMUsageRecord.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(LLMUsageRecord.output_tokens), 0).label("output_tokens"),
            func.coalesce(func.sum(LLMUsageRecord.cached_input_tokens), 0).label("cached_input_tokens"),
            func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("cost_usd"),
        )
        if cutoff is not None:
            llm_stmt = llm_stmt.where(LLMUsageRecord.created_at >= cutoff)
        llm_row = self.db.execute(llm_stmt).one()

        plan_cost_stmt = select(
            func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("total_cost"),
            func.count(distinct(LLMUsageRecord.plan_id)).label("entity_count"),
        ).where(LLMUsageRecord.plan_id.is_not(None), LLMUsageRecord.session_id.is_(None))
        if cutoff is not None:
            plan_cost_stmt = plan_cost_stmt.where(LLMUsageRecord.created_at >= cutoff)
        plan_cost_row = self.db.execute(plan_cost_stmt).one()
        avg_plan_cost = (
            float(plan_cost_row.total_cost) / int(plan_cost_row.entity_count)
            if int(plan_cost_row.entity_count or 0) > 0
            else 0.0
        )

        reinf_cost_stmt = select(
            func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("total_cost"),
            func.count(distinct(LLMUsageRecord.session_id)).label("entity_count"),
        ).where(LLMUsageRecord.session_id.is_not(None), LLMUsageRecord.kind == "session_content")
        if cutoff is not None:
            reinf_cost_stmt = reinf_cost_stmt.where(LLMUsageRecord.created_at >= cutoff)
        reinf_cost_row = self.db.execute(reinf_cost_stmt).one()
        avg_reinf_cost = (
            float(reinf_cost_row.total_cost) / int(reinf_cost_row.entity_count)
            if int(reinf_cost_row.entity_count or 0) > 0
            else 0.0
        )

        by_model_stmt = select(
            LLMUsageRecord.provider,
            LLMUsageRecord.model,
            func.count(LLMUsageRecord.id).label("calls"),
            func.coalesce(func.sum(case((LLMUsageRecord.success.is_(False), 1), else_=0)), 0).label("failed_calls"),
            func.coalesce(func.sum(LLMUsageRecord.input_tokens), 0).label("input_tokens"),
            func.coalesce(func.sum(LLMUsageRecord.output_tokens), 0).label("output_tokens"),
            func.coalesce(func.sum(LLMUsageRecord.cached_input_tokens), 0).label("cached_input_tokens"),
            func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("cost_usd"),
        ).group_by(LLMUsageRecord.provider, LLMUsageRecord.model).order_by(
            func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).desc(),
            func.count(LLMUsageRecord.id).desc(),
        )
        if cutoff is not None:
            by_model_stmt = by_model_stmt.where(LLMUsageRecord.created_at >= cutoff)
        by_model = [
            AdminOverviewLLMModelRow(
                provider=r.provider,
                model=r.model,
                calls=int(r.calls or 0),
                failed_calls=int(r.failed_calls or 0),
                input_tokens=int(r.input_tokens or 0),
                output_tokens=int(r.output_tokens or 0),
                cached_input_tokens=int(r.cached_input_tokens or 0),
                cost_usd=float(r.cost_usd or 0.0),
            )
            for r in self.db.execute(by_model_stmt).all()
        ]

        daily = self._daily_series(cutoff)

        llm_dto = AdminOverviewLLM(
            calls=int(llm_row.calls or 0),
            failed_calls=int(llm_row.failed_calls or 0),
            input_tokens=int(llm_row.input_tokens or 0),
            output_tokens=int(llm_row.output_tokens or 0),
            cached_input_tokens=int(llm_row.cached_input_tokens or 0),
            cost_usd=float(llm_row.cost_usd or 0.0),
            avg_cost_per_plan_usd=avg_plan_cost,
            avg_cost_per_reinforcement_usd=avg_reinf_cost,
            by_model=by_model,
            daily=daily,
        )

        bal_row = self.db.execute(
            select(
                func.coalesce(func.sum(User.credit_balance), 0).label("purchased"),
                func.coalesce(
                    func.sum(
                        case((and_(User.pass_expires_at.is_not(None), User.pass_expires_at > now), User.pass_credits), else_=0)
                    ),
                    0,
                ).label("pass_bal"),
            )
        ).one()

        ledger_stmt = select(
            func.coalesce(
                func.sum(
                    case(
                        (and_(CreditLedger.delta > 0, CreditLedger.reason != CreditReason.ADMIN_ADJUSTMENT), CreditLedger.delta),
                        else_=0,
                    )
                ),
                0,
            ).label("granted"),
            func.coalesce(
                func.sum(
                    case(
                        (and_(CreditLedger.delta < 0, CreditLedger.reason != CreditReason.ADMIN_ADJUSTMENT), -CreditLedger.delta),
                        else_=0,
                    )
                ),
                0,
            ).label("spent"),
            func.coalesce(
                func.sum(
                    case((CreditLedger.reason == CreditReason.ADMIN_ADJUSTMENT, CreditLedger.delta), else_=0)
                ),
                0,
            ).label("admin_adjusted"),
        )
        if cutoff is not None:
            ledger_stmt = ledger_stmt.where(CreditLedger.created_at >= cutoff)
        ledger_row = self.db.execute(ledger_stmt).one()

        credits_dto = AdminOverviewCredits(
            total_purchased_balance=int(bal_row.purchased or 0),
            total_pass_balance=int(bal_row.pass_bal or 0),
            granted_in_period=int(ledger_row.granted or 0),
            spent_in_period=int(ledger_row.spent or 0),
            admin_adjusted_in_period=int(ledger_row.admin_adjusted or 0),
        )

        order_stmt = select(
            func.coalesce(func.sum(case((Order.status == OrderStatus.PAID, 1), else_=0)), 0).label("paid_count"),
            func.coalesce(func.sum(case((Order.status == OrderStatus.PENDING, 1), else_=0)), 0).label("pending_count"),
            func.coalesce(func.sum(case((Order.status == OrderStatus.FAILED, 1), else_=0)), 0).label("failed_count"),
            func.coalesce(func.sum(case((Order.status == OrderStatus.PAID, Order.amount_cents), else_=0)), 0).label("revenue_cents"),
        )
        if cutoff is not None:
            order_stmt = order_stmt.where(Order.created_at >= cutoff)
        order_row = self.db.execute(order_stmt).one()

        orders_dto = AdminOverviewOrders(
            paid_count=int(order_row.paid_count or 0),
            pending_count=int(order_row.pending_count or 0),
            failed_count=int(order_row.failed_count or 0),
            revenue_cents=int(order_row.revenue_cents or 0),
            currency="PEN",
        )

        return AdminOverviewResponse(
            days=days,
            users=users_dto,
            plans=plans_dto,
            llm_usage=llm_dto,
            credits=credits_dto,
            orders=orders_dto,
        )

    def _daily_series(self, cutoff: datetime | None) -> list[AdminOverviewDailyPoint]:
        buckets: dict[str, dict[str, int | float]] = {}

        def _ensure(day_key: str) -> dict[str, int | float]:
            if day_key not in buckets:
                buckets[day_key] = {
                    "calls": 0,
                    "failed_calls": 0,
                    "cost_usd": 0.0,
                    "new_users": 0,
                    "plans_created": 0,
                }
            return buckets[day_key]

        llm_day = func.date(LLMUsageRecord.created_at).label("day")
        llm_stmt = select(
            llm_day,
            func.count(LLMUsageRecord.id).label("calls"),
            func.coalesce(func.sum(case((LLMUsageRecord.success.is_(False), 1), else_=0)), 0).label("failed_calls"),
            func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("cost_usd"),
        ).group_by(llm_day)
        if cutoff is not None:
            llm_stmt = llm_stmt.where(LLMUsageRecord.created_at >= cutoff)
        for r in self.db.execute(llm_stmt).all():
            if r.day is None:
                continue
            b = _ensure(str(r.day))
            b["calls"] = int(r.calls or 0)
            b["failed_calls"] = int(r.failed_calls or 0)
            b["cost_usd"] = float(r.cost_usd or 0.0)

        user_day = func.date(User.created_at).label("day")
        user_stmt = select(user_day, func.count(User.id).label("cnt")).group_by(user_day)
        if cutoff is not None:
            user_stmt = user_stmt.where(User.created_at >= cutoff)
        for r in self.db.execute(user_stmt).all():
            if r.day is None:
                continue
            _ensure(str(r.day))["new_users"] = int(r.cnt or 0)

        plan_day = func.date(Plan.created_at).label("day")
        plan_stmt = select(plan_day, func.count(Plan.id).label("cnt")).group_by(plan_day)
        if cutoff is not None:
            plan_stmt = plan_stmt.where(Plan.created_at >= cutoff)
        for r in self.db.execute(plan_stmt).all():
            if r.day is None:
                continue
            _ensure(str(r.day))["plans_created"] = int(r.cnt or 0)

        return [
            AdminOverviewDailyPoint(
                date=day,
                calls=int(vals["calls"]),
                failed_calls=int(vals["failed_calls"]),
                cost_usd=float(vals["cost_usd"]),
                new_users=int(vals["new_users"]),
                plans_created=int(vals["plans_created"]),
            )
            for day, vals in sorted(buckets.items())
        ]

    def _user_rows_stmt(self):
        plans_subq = (
            select(
                Plan.user_id.label("user_id"),
                func.coalesce(func.sum(case((Plan.status == PlanStatus.READY, 1), else_=0)), 0).label("plans_ready"),
                func.coalesce(func.sum(case((Plan.status == PlanStatus.FAILED, 1), else_=0)), 0).label("plans_failed"),
            )
            .group_by(Plan.user_id)
            .subquery()
        )
        llm_subq = (
            select(
                LLMUsageRecord.user_id.label("user_id"),
                func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("llm_cost_usd"),
            )
            .group_by(LLMUsageRecord.user_id)
            .subquery()
        )
        orders_subq = (
            select(
                Order.user_id.label("user_id"),
                func.count(Order.id).label("paid_orders_count"),
                func.coalesce(func.sum(Order.amount_cents), 0).label("total_spent_cents"),
            )
            .where(Order.status == OrderStatus.PAID)
            .group_by(Order.user_id)
            .subquery()
        )
        purchases_subq = (
            select(
                CreditLedger.user_id.label("user_id"),
                func.count(CreditLedger.id).label("purchase_count"),
            )
            .where(CreditLedger.reason == CreditReason.PURCHASE)
            .group_by(CreditLedger.user_id)
            .subquery()
        )
        return (
            select(
                User,
                func.coalesce(plans_subq.c.plans_ready, 0).label("plans_ready"),
                func.coalesce(plans_subq.c.plans_failed, 0).label("plans_failed"),
                func.coalesce(llm_subq.c.llm_cost_usd, 0).label("llm_cost_usd"),
                func.coalesce(orders_subq.c.paid_orders_count, 0).label("paid_orders_count"),
                func.coalesce(orders_subq.c.total_spent_cents, 0).label("total_spent_cents"),
                func.coalesce(purchases_subq.c.purchase_count, 0).label("purchase_count"),
            )
            .outerjoin(plans_subq, User.id == plans_subq.c.user_id)
            .outerjoin(llm_subq, User.id == llm_subq.c.user_id)
            .outerjoin(orders_subq, User.id == orders_subq.c.user_id)
            .outerjoin(purchases_subq, User.id == purchases_subq.c.user_id)
        )

    @staticmethod
    def _to_user_row(row, now: datetime) -> AdminUserRow:
        user: User = row[0]
        pass_valid = user.pass_expires_at is not None and user.pass_expires_at > now
        tier = "pass" if pass_valid else ("credits" if int(row.purchase_count or 0) > 0 else "free")
        return AdminUserRow(
            id=user.id,
            email=user.email,
            is_admin=user.is_admin,
            email_verified_at=user.email_verified_at,
            created_at=user.created_at,
            credit_balance=user.credit_balance,
            pass_credits=user.pass_credits if pass_valid else 0,
            pass_expires_at=user.pass_expires_at,
            tier=tier,
            plans_ready=int(row.plans_ready or 0),
            plans_failed=int(row.plans_failed or 0),
            llm_cost_usd=float(row.llm_cost_usd or 0.0),
            paid_orders_count=int(row.paid_orders_count or 0),
            total_spent_cents=int(row.total_spent_cents or 0),
        )

    def list_users(self, *, q: str = "", limit: int = 50, offset: int = 0) -> AdminUsersPageResponse:
        now = _now()
        term = q.strip()
        where_cond = None
        if term:
            escaped = _escape_like(term)
            email_cond = User.email.ilike(f"%{escaped}%", escape="\\")
            if term.isdigit():
                where_cond = or_(User.id == int(term), email_cond)
            else:
                where_cond = email_cond

        count_stmt = select(func.count(User.id))
        page_stmt = self._user_rows_stmt()
        if where_cond is not None:
            count_stmt = count_stmt.where(where_cond)
            page_stmt = page_stmt.where(where_cond)

        total = int(self.db.scalar(count_stmt) or 0)
        rows = self.db.execute(
            page_stmt.order_by(User.id.desc()).limit(limit).offset(offset)
        ).all()
        items = [self._to_user_row(row, now) for row in rows]
        return AdminUsersPageResponse(items=items, total=total, limit=limit, offset=offset)

    def get_user_detail(self, user_id: int) -> AdminUserDetailResponse | None:
        now = _now()
        row = self.db.execute(self._user_rows_stmt().where(User.id == user_id)).first()
        if row is None:
            return None
        user_dto = self._to_user_row(row, now)

        ledger_rows = self.db.scalars(
            select(CreditLedger).where(CreditLedger.user_id == user_id).order_by(CreditLedger.id.desc()).limit(50)
        ).all()
        ledger = [AdminCreditLedgerEntryResponse.model_validate(entry) for entry in ledger_rows]

        order_rows = self.db.scalars(
            select(Order).where(Order.user_id == user_id).order_by(Order.id.desc()).limit(50)
        ).all()
        orders = [AdminUserOrderSummary.model_validate(order) for order in order_rows]

        plan_rows = self.db.execute(
            select(Plan.id, Plan.title, Plan.status, Plan.created_at)
            .where(Plan.user_id == user_id)
            .order_by(Plan.id.desc())
            .limit(20)
        ).all()
        plans = [
            AdminUserPlanSummary(id=p.id, title=p.title, status=p.status, created_at=p.created_at)
            for p in plan_rows
        ]

        llm_row = self.db.execute(
            select(
                func.count(LLMUsageRecord.id).label("calls"),
                func.coalesce(func.sum(case((LLMUsageRecord.success.is_(False), 1), else_=0)), 0).label("failed_calls"),
                func.coalesce(func.sum(LLMUsageRecord.input_tokens), 0).label("input_tokens"),
                func.coalesce(func.sum(LLMUsageRecord.output_tokens), 0).label("output_tokens"),
                func.coalesce(func.sum(LLMUsageRecord.cached_input_tokens), 0).label("cached_input_tokens"),
                func.coalesce(func.sum(LLMUsageRecord.cost_usd), 0).label("cost_usd"),
            ).where(LLMUsageRecord.user_id == user_id)
        ).one()
        llm_totals = AdminUserLLMTotals(
            calls=int(llm_row.calls or 0),
            failed_calls=int(llm_row.failed_calls or 0),
            input_tokens=int(llm_row.input_tokens or 0),
            output_tokens=int(llm_row.output_tokens or 0),
            cached_input_tokens=int(llm_row.cached_input_tokens or 0),
            cost_usd=float(llm_row.cost_usd or 0.0),
        )

        return AdminUserDetailResponse(
            user=user_dto,
            ledger=ledger,
            orders=orders,
            plans=plans,
            llm_totals=llm_totals,
        )
