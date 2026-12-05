"""Goal endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import NotFoundError, PlanLimitError
from app.db.session import get_db
from app.models.goal import Goal
from app.models.user import User
from app.repositories.goal_repository import GoalRepository
from app.schemas.goal import GoalCreate, GoalResponse, GoalUpdate

router = APIRouter(prefix="/goals", tags=["goals"])


def _ensure_goal_slot(repo: GoalRepository, user_id: int) -> None:
    settings = get_settings()
    if settings.is_saas:
        limit = settings.FREE_MAX_ACTIVE_GOALS_PER_USER
        if repo.count_active(user_id) >= limit:
            raise PlanLimitError(
                f"Tu plan permite hasta {limit} metas activas. Archiva una para crear otra."
            )


@router.post("", response_model=GoalResponse, status_code=status.HTTP_201_CREATED)
def create_goal(
    payload: GoalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalResponse:
    repo = GoalRepository(db)
    _ensure_goal_slot(repo, user.id)
    goal = Goal(
        user_id=user.id,
        goal_type=payload.goal_type,
        title=payload.title,
        description=payload.description,
        exam_date=payload.exam_date,
    )
    return GoalResponse.model_validate(repo.save(goal))


@router.get("", response_model=list[GoalResponse])
def list_goals(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[GoalResponse]:
    repo = GoalRepository(db)
    return [GoalResponse.model_validate(g) for g in repo.list_for_user(user.id)]


@router.get("/{goal_id}", response_model=GoalResponse)
def get_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalResponse:
    goal = _get_owned_goal(db, user.id, goal_id)
    return GoalResponse.model_validate(goal)


@router.put("/{goal_id}", response_model=GoalResponse)
def update_goal(
    goal_id: int,
    payload: GoalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalResponse:
    repo = GoalRepository(db)
    goal = _get_owned_goal(db, user.id, goal_id)
    if payload.goal_type is not None:
        goal.goal_type = payload.goal_type
    if payload.title is not None:
        goal.title = payload.title
    if payload.description is not None:
        goal.description = payload.description
    if "exam_date" in payload.model_fields_set:  # explicit null clears it
        goal.exam_date = payload.exam_date
    return GoalResponse.model_validate(repo.save(goal))


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> None:
    goal = _get_owned_goal(db, user.id, goal_id)
    # Soft delete: the goal disappears from the learner's lists, but its plans,
    # sessions, results and reviews stay. They are removed only via DELETE /plans/{id}.
    goal.deleted_at = datetime.now(timezone.utc)
    GoalRepository(db).save(goal)


@router.post("/{goal_id}/archive", response_model=GoalResponse)
def archive_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalResponse:
    goal = _get_owned_goal(db, user.id, goal_id)
    if goal.archived_at is None:  # idempotent
        goal.archived_at = datetime.now(timezone.utc)
        GoalRepository(db).save(goal)
    return GoalResponse.model_validate(goal)


@router.post("/{goal_id}/unarchive", response_model=GoalResponse)
def unarchive_goal(
    goal_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GoalResponse:
    goal = _get_owned_goal(db, user.id, goal_id)
    if goal.archived_at is not None:  # idempotent; reactivating needs a free active slot
        _ensure_goal_slot(GoalRepository(db), user.id)
        goal.archived_at = None
        GoalRepository(db).save(goal)
    return GoalResponse.model_validate(goal)


def _get_owned_goal(db: Session, user_id: int, goal_id: int) -> Goal:
    goal = GoalRepository(db).find_active_owned(user_id, goal_id)
    if goal is None:
        raise NotFoundError("Meta no encontrada.")
    return goal
