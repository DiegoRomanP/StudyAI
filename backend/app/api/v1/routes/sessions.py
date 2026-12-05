"""Study session endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import task_slots
from app.core.rate_limit import rate_limit
from app.core.task_dispatcher import get_task_dispatcher
from app.db.session import get_db
from app.models.user import User
from app.schemas.quiz import QuizResultResponse
from app.schemas.session import SessionDetailResponse
from app.services.quiz_service import QuizService
from app.services.reinforcement_service import ReinforcementService, generate_reinforcement_task
from app.services.session_service import SessionService

router = APIRouter(prefix="/sessions", tags=["sessions"])


class SessionCompleteRequest(BaseModel):
    # question_id -> SM-2 quality (0..5) for any flashcards rated during study.
    flashcard_qualities: dict[int, Annotated[int, Field(ge=0, le=5)]] = Field(default_factory=dict)


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionDetailResponse:
    service = SessionService(db)
    return service.detail_response(service.get_session(user.id, session_id))


@router.get("/{session_id}/result", response_model=QuizResultResponse)
def get_session_result(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> QuizResultResponse:
    """The latest submitted test of the session (404 while it has none)."""
    return QuizService(db).latest_result(user.id, session_id)


@router.post("/{session_id}/complete", response_model=SessionDetailResponse)
def complete_session(
    session_id: int,
    payload: SessionCompleteRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionDetailResponse:
    service = SessionService(db)
    qualities = payload.flashcard_qualities if payload else {}
    session = service.complete_session(user.id, session_id, qualities)
    return service.detail_response(session)


@router.post(
    "/{session_id}/reinforcement",
    response_model=SessionDetailResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("reinforce", limit=20, window_seconds=3600))],
)
def start_reinforcement(
    session_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionDetailResponse:
    session, start_task, spent, run_token = ReinforcementService(db).start(user.id, session_id)
    if start_task:
        arguments = (session.id, user.id, spent)
        if run_token is not None:
            arguments = (*arguments, run_token)
        spent_payload: str | dict[str, int] | None = None
        if isinstance(spent, date):
            spent_payload = spent.isoformat()
        elif hasattr(spent, "ledger_id"):
            spent_payload = {"ledger_id": int(spent.ledger_id)}
        get_task_dispatcher().dispatch(
            "generate_reinforcement",
            {
                "session_id": session.id,
                "user_id": user.id,
                "spent": spent_payload,
                "run_token": run_token,
            },
            background_tasks,
            task_slots.run,
            user.id,
            generate_reinforcement_task,
            *arguments,
        )
    return SessionService.detail_response(session)


@router.post(
    "/{session_id}/reinforcement/cancel",
    response_model=SessionDetailResponse,
    dependencies=[Depends(rate_limit("reinforce_cancel", limit=20, window_seconds=3600))],
)
def cancel_reinforcement(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SessionDetailResponse:
    return SessionService.detail_response(ReinforcementService(db).cancel(user.id, session_id))
