from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import update
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.core.logging import get_logger
from app.llm.factory import resolve_llm_provider
from app.models.credit_ledger import CreditReason
from app.repositories.credit_repository import CreditRepository
from app.services.credit_service import CreditService
from app.services.free_ai_quota import FreeAiQuota

logger = get_logger(__name__)


@dataclass(frozen=True)
class AiCharge:
    ledger_id: int


def uses_server_ai(db: Session, user_id: int, prepaid: bool | None = None) -> bool:
    resolution = resolve_llm_provider(db, user_id, prepaid)
    resolution.provider.close()
    return resolution.runtime.bundled


def charge_credit(db: Session, user_id: int, reason: CreditReason, column: InstrumentedAttribute, row_id: int) -> int:
    reference = column.class_.__tablename__.removesuffix("s")
    attempt = CreditRepository(db).count_charges(reference, row_id) + 1
    charge_id = CreditService(db).consume(
        user_id, reason=reason, reference_type=reference, reference_id=row_id,
        idempotency_key=f"{reason.value}:{row_id}:{attempt}",
    )
    try:
        db.execute(update(column.class_).where(column.class_.id == row_id).values({column: charge_id}))
        db.commit()
    except Exception:
        db.rollback()
        CreditService(db).refund(charge_id)
        raise
    return charge_id


def refund_credit(db: Session, column: InstrumentedAttribute, row_id: int, charge_id: int, *conditions) -> None:
    model = column.class_
    cleared = db.execute(
        update(model)
        .where(model.id == row_id, column == charge_id, *conditions)
        .values({column: None, model.updated_at: model.updated_at})
    )
    if cleared.rowcount:
        CreditService(db).refund(charge_id)
    db.commit()


def refund_charge(db: Session, user_id: int, spent: date | AiCharge | None) -> None:
    if spent is None:
        return
    try:
        if isinstance(spent, AiCharge):
            CreditService(db).refund(spent.ledger_id)
        else:
            FreeAiQuota(db).refund(user_id, spent)
    except Exception:  # noqa: BLE001 - bookkeeping must never hide the real outcome
        db.rollback()
        logger.warning("Could not refund the AI charge for user %s", user_id)
