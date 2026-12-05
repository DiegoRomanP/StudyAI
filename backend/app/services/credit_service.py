"""Credits (saas): an append-only ledger plus two cached balances on ``users``.

Spending is atomic in SQL (conditional UPDATE, like ``FreeAiQuota``) and idempotent per key,
so a double click or a network retry never charges twice. Every method commits on its own.
The valid monthly pass is spent before purchased credits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import case, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import InsufficientCreditsError, NotFoundError, PlanLimitError, ValidationError
from app.models.credit_ledger import CreditLedger, CreditReason, CreditSource
from app.models.user import User
from app.repositories.credit_repository import CreditRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.goal_repository import GoalRepository

Tier = Literal["free", "credits", "pass"]


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC, like the timestamp columns


@dataclass(frozen=True)
class CreditBalance:
    purchased: int
    pass_credits: int  # 0 once the pass has expired
    pass_expires_at: datetime | None
    tier: Tier
    max_documents: int | None
    max_active_goals: int | None
    documents_used: int
    active_goals_used: int

    @property
    def total(self) -> int:
        return self.purchased + self.pass_credits


class CreditService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CreditRepository(db)

    def _columns(self, user_id: int):
        """Fresh balance columns (the ORM ``User`` may be stale after our own UPDATEs)."""
        return self.db.execute(
            select(User.credit_balance, User.pass_credits, User.pass_expires_at).where(User.id == user_id)
        ).one()

    def balance(self, user_id: int) -> CreditBalance:
        row = self._columns(user_id)
        pass_valid = row.pass_expires_at is not None and row.pass_expires_at > _now()
        tier: Tier = "pass" if pass_valid else "credits" if self.repo.has_purchase(user_id) else "free"
        settings = get_settings()
        max_documents, max_goals = (
            (settings.FREE_MAX_DOCUMENTS_PER_USER, settings.FREE_MAX_ACTIVE_GOALS_PER_USER)
            if settings.is_saas
            else (None, None)
        )
        return CreditBalance(
            purchased=row.credit_balance,
            pass_credits=row.pass_credits if pass_valid else 0,
            pass_expires_at=row.pass_expires_at,
            tier=tier,
            max_documents=max_documents,
            max_active_goals=max_goals,
            documents_used=DocumentRepository(self.db).count_for_user(user_id),
            active_goals_used=GoalRepository(self.db).count_active(user_id),
        )

    def available(self, user_id: int) -> int:
        row = self._columns(user_id)
        pass_valid = row.pass_expires_at is not None and row.pass_expires_at > _now()
        return row.credit_balance + (row.pass_credits if pass_valid else 0)

    def ensure_document_slot(self, user_id: int) -> None:
        limit = self.balance(user_id).max_documents
        if limit is not None and DocumentRepository(self.db).count_for_user(user_id) >= limit:
            raise PlanLimitError(f"Tu plan permite hasta {limit} documentos.")

    def ensure_goal_slot(self, user_id: int) -> None:
        limit = self.balance(user_id).max_active_goals
        if limit is not None and GoalRepository(self.db).count_active(user_id) >= limit:
            raise PlanLimitError(f"Tu plan permite hasta {limit} metas activas. Archiva una para crear otra.")

    def history(self, user_id: int, limit: int = 50) -> list[CreditLedger]:
        return self.repo.history(user_id, limit)

    def consume(
        self, user_id: int, *, reason: CreditReason, reference_type: str, reference_id: int,
        idempotency_key: str,
    ) -> int:
        """Spend one credit and return its ledger id; raise ``InsufficientCreditsError`` with nothing spent."""
        existing = self.repo.find_id_by_key(idempotency_key)
        if existing is not None:
            return existing
        for source, column, conditions in (
            (CreditSource.PASS, User.pass_credits, (User.pass_credits >= 1, User.pass_expires_at > _now())),
            (CreditSource.PURCHASED, User.credit_balance, (User.credit_balance >= 1,)),
        ):
            spent = self.db.execute(
                update(User)
                .where(User.id == user_id, *conditions)
                .values({column: column - 1})
                .execution_options(synchronize_session=False)
            )
            if spent.rowcount:
                return self._record(user_id, -1, reason, source, reference_type, reference_id, idempotency_key)
        self.db.rollback()
        raise InsufficientCreditsError

    def refund(self, charge_id: int) -> None:
        """Give a charge back to the pot it came from. Once only: the key is ``refund:{charge_id}``."""
        charge = self.db.get(CreditLedger, charge_id)
        if charge is None or charge.delta >= 0:
            return
        # shortcut: a pass refund goes back to pass_credits even if the pass expired meanwhile
        self.grant(
            charge.user_id, delta=-charge.delta, reason=CreditReason.REFUND, source=charge.source,
            idempotency_key=f"refund:{charge_id}", reference_type=charge.reference_type,
            reference_id=charge.reference_id,
        )

    def grant(
        self, user_id: int, *, delta: int, reason: CreditReason, source: CreditSource,
        idempotency_key: str, reference_type: str | None = None, reference_id: int | None = None,
        actor_user_id: int | None = None, note: str | None = None, commit: bool = True,
    ) -> int:
        existing = self.repo.find_id_by_key(idempotency_key)
        if existing is not None:
            return existing
        column = User.pass_credits if source is CreditSource.PASS else User.credit_balance
        self.db.execute(
            update(User).where(User.id == user_id).values({column: column + delta})
            .execution_options(synchronize_session=False)
        )
        return self._record(
            user_id, delta, reason, source, reference_type, reference_id, idempotency_key,
            actor_user_id=actor_user_id, note=note, commit=commit,
        )

    def revoke(
        self, user_id: int, *, credits: int, source: CreditSource, idempotency_key: str,
        pass_days: int | None = None, reference_type: str | None = None, reference_id: int | None = None,
        actor_user_id: int | None = None, note: str | None = None,
    ) -> int:
        """Take back a refunded purchase, once per key. The pot never goes below 0 (no debt) and a pass
        loses ``pass_days`` of validity without ending before now."""
        existing = self.repo.find_id_by_key(idempotency_key)
        if existing is not None:
            return existing
        row = self.db.execute(
            select(User.credit_balance, User.pass_credits, User.pass_expires_at)
            .where(User.id == user_id).with_for_update()
        ).one()
        is_pass = source is CreditSource.PASS
        column = User.pass_credits if is_pass else User.credit_balance
        taken = min(credits, row.pass_credits if is_pass else row.credit_balance)
        values = {column: case((column > taken, column - taken), else_=0)}
        if pass_days and row.pass_expires_at is not None:
            values[User.pass_expires_at] = max(_now(), row.pass_expires_at - timedelta(days=pass_days))
        self.db.execute(
            update(User).where(User.id == user_id).values(values).execution_options(synchronize_session=False)
        )
        return self._record(
            user_id, -taken, CreditReason.ADMIN_ADJUSTMENT, source, reference_type, reference_id, idempotency_key,
            actor_user_id=actor_user_id, note=note,
        )

    def adjust_credits(
        self,
        user_id: int,
        *,
        delta: int,
        note: str,
        idempotency_key: str,
        actor_user_id: int,
    ) -> tuple[CreditLedger, CreditBalance]:
        if delta == 0:
            raise ValidationError("delta debe ser distinto de cero.")
        clean_note = note.strip()
        if not (3 <= len(clean_note) <= 255):
            raise ValidationError("La nota debe tener entre 3 y 255 caracteres.")
        clean_key = idempotency_key.strip()
        if not clean_key:
            raise ValidationError("idempotency_key es obligatorio.")
        if self.db.scalar(select(User.id).where(User.id == user_id)) is None:
            raise NotFoundError("Usuario no encontrado.")
        full_key = f"admin:{clean_key}"
        existing = self.repo.find_id_by_key(full_key)
        if existing is not None:
            entry = self.db.get(CreditLedger, existing)
            assert entry is not None
            return entry, self.balance(user_id)
        if delta > 0:
            self.db.execute(
                update(User)
                .where(User.id == user_id)
                .values(credit_balance=User.credit_balance + delta)
                .execution_options(synchronize_session=False)
            )
        else:
            needed = -delta
            result = self.db.execute(
                update(User)
                .where(User.id == user_id, User.credit_balance >= needed)
                .values(credit_balance=User.credit_balance - needed)
                .execution_options(synchronize_session=False)
            )
            if not result.rowcount:
                self.db.rollback()
                raise ValidationError("Saldo insuficiente para realizar el descuento.")
        ledger_id = self._record(
            user_id,
            delta,
            CreditReason.ADMIN_ADJUSTMENT,
            CreditSource.PURCHASED,
            None,
            None,
            full_key,
            actor_user_id=actor_user_id,
            note=clean_note,
        )
        entry = self.db.get(CreditLedger, ledger_id)
        assert entry is not None
        return entry, self.balance(user_id)

    def grant_pass(
        self, user_id: int, *, credits: int, days: int, idempotency_key: str,
        reference_type: str | None = None, reference_id: int | None = None,
    ) -> int:
        """Start or extend the monthly pass: its credits reset to ``credits`` (they never stack) and the
        expiry moves to ``max(now, current expiry) + days``. Idempotent per key."""
        existing = self.repo.find_id_by_key(idempotency_key)
        if existing is not None:
            return existing
        current = self._columns(user_id).pass_expires_at
        expires = max(_now(), current or _now()) + timedelta(days=days)
        self.db.execute(
            update(User).where(User.id == user_id).values(pass_credits=credits, pass_expires_at=expires)
            .execution_options(synchronize_session=False)
        )
        return self._record(
            user_id, credits, CreditReason.PASS_GRANT, CreditSource.PASS, reference_type, reference_id,
            idempotency_key,
        )

    def _record(
        self, user_id: int, delta: int, reason: CreditReason, source: CreditSource,
        reference_type: str | None, reference_id: int | None, idempotency_key: str,
        actor_user_id: int | None = None, note: str | None = None, commit: bool = True,
    ) -> int:
        """Insert the ledger row in the same transaction as the balance change, then commit both."""
        entry = CreditLedger(
            user_id=user_id, delta=delta, reason=reason, source=source, reference_type=reference_type,
            reference_id=reference_id, idempotency_key=idempotency_key,
            balance_after=self.available(user_id),
            actor_user_id=actor_user_id,
            note=note,
        )
        self.db.add(entry)
        if not commit:
            self.db.flush()
            return entry.id
        try:
            self.db.commit()
        except IntegrityError:  # a concurrent request used the same key first: its row wins, ours rolls back
            self.db.rollback()
            existing = self.repo.find_id_by_key(idempotency_key)
            if existing is None:
                raise
            return existing
        return entry.id
