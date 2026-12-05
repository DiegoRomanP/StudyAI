"""Deployment facts the frontend needs to decide what to show."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["system"])


class ConfigResponse(BaseModel):
    deployment_mode: Literal["self_hosted", "saas"]
    auth_mode: Literal["demo", "supabase"]
    byok_enabled: bool = True
    billing_enabled: bool = False
    free_credits_enabled: bool
    signup_bonus_credits: int


@router.get("/config", response_model=ConfigResponse)
def get_config() -> ConfigResponse:
    # The backend still enforces every mode; this only lets the UI hide what does not apply.
    settings = get_settings()
    return ConfigResponse(
        deployment_mode=settings.DEPLOYMENT_MODE,
        auth_mode=settings.AUTH_MODE,
        byok_enabled=True,
        billing_enabled=False,
        free_credits_enabled=settings.free_credits_enabled,
        signup_bonus_credits=settings.SIGNUP_BONUS_CREDITS if settings.free_credits_enabled else 0,
    )
