"""Plan endpoints — asynchronous AI generation."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Header, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import task_slots
from app.core.rate_limit import rate_limit
from app.core.task_dispatcher import get_task_dispatcher
from app.db.session import get_db
from app.models.user import User
from app.schemas.plan import (
    PlanGenerateRequest,
    PlanResponse,
    PlanStatusResponse,
)
from app.services.plan_service import PlanService, generate_plan_task

router = APIRouter(prefix="/plans", tags=["plans"])
# Resuming spends the same LLM budget as generating, so both share one bucket.
GENERATE_LIMIT = rate_limit("generate", limit=10, window_seconds=3600)


@router.post(
    "/generate",
    response_model=PlanStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(GENERATE_LIMIT)],
    responses={
        400: {
            "description": (
                "Algún documento no existe, no pertenece al usuario o no está INDEXED; "
                "también si no se envía ninguno. No se crea el plan."
            ),
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["detail", "code", "document_ids"],
                        "properties": {
                            "detail": {"type": "string"},
                            "code": {"type": "string", "example": "PLAN_DOCUMENTS_UNAVAILABLE"},
                            "document_ids": {"type": "array", "items": {"type": "integer"}},
                        },
                    }
                }
            },
        },
        409: {
            "description": "La clave de idempotencia ya se utilizó con una solicitud diferente.",
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["detail", "code"],
                        "properties": {
                            "detail": {"type": "string"},
                            "code": {
                                "type": "string",
                                "example": "IDEMPOTENCY_KEY_REUSED",
                            },
                        },
                    }
                }
            },
        }
    },
)
def generate_plan(
    payload: PlanGenerateRequest,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=255
    ),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanStatusResponse:
    service = PlanService(db)
    plan, created = service.create_plan(
        user.id,
        payload.goal_id,
        payload.document_ids,
        idempotency_key=idempotency_key,
        content_version=payload.content_version,
        subject_hint=payload.subject_hint,
        profile_hint=payload.profile_hint,
    )
    if created:
        get_task_dispatcher().dispatch(
            "generate_plan",
            {"plan_id": plan.id},
            background_tasks,
            task_slots.run,
            user.id,
            generate_plan_task,
            plan.id,
        )
    return PlanStatusResponse.model_validate(plan)


def _error_response(description: str, code: str) -> dict:
    return {
        "description": description,
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "required": ["detail", "code"],
                    "properties": {
                        "detail": {"type": "string"},
                        "code": {"type": "string", "example": code},
                    },
                }
            }
        },
    }


@router.post(
    "/{plan_id}/resume",
    response_model=PlanStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(GENERATE_LIMIT)],
    responses={
        404: {"description": "Plan no encontrado."},
        409: _error_response(
            "Solo se puede continuar un plan cuya generación quedó incompleta.", "PLAN_NOT_RESUMABLE"
        ),
        429: _error_response("Se agotaron los usos gratis de hoy.", "FREE_AI_DAILY_LIMIT"),
    },
)
def resume_plan(
    plan_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanStatusResponse:
    """Continue an incomplete (FAILED) generation, keeping what was already generated."""
    plan, start_task = PlanService(db).resume_plan(user.id, plan_id)
    if start_task:
        get_task_dispatcher().dispatch(
            "generate_plan",
            {"plan_id": plan.id},
            background_tasks,
            task_slots.run,
            user.id,
            generate_plan_task,
            plan.id,
        )
    return PlanStatusResponse.model_validate(plan)


@router.get("", response_model=list[PlanResponse])
def list_plans(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[PlanResponse]:
    service = PlanService(db)
    return [PlanResponse.model_validate(p) for p in service.list_plans(user.id)]


@router.get("/{plan_id}/status", response_model=PlanStatusResponse)
def get_plan_status(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanStatusResponse:
    service = PlanService(db)
    return PlanStatusResponse.model_validate(service.get_plan(user.id, plan_id))


@router.get("/{plan_id}", response_model=PlanResponse)
def get_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PlanResponse:
    service = PlanService(db)
    return PlanResponse.model_validate(service.get_plan(user.id, plan_id))


@router.delete(
    "/{plan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("plan_delete", limit=20, window_seconds=3600))],
)
def delete_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    service = PlanService(db)
    service.delete_plan(user.id, plan_id)
