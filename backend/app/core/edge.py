"""Trust boundary with the Cloudflare Worker that fronts the Lambda deployment."""

from __future__ import annotations

import hmac

from fastapi import Request

from app.core.config import get_settings


def origin_verified(request: Request) -> bool:
    """True only when a secret is configured and the request carries it."""
    secret = get_settings().ORIGIN_VERIFY_SECRET
    provided = request.headers.get("X-Origin-Verify") or ""
    return bool(secret) and hmac.compare_digest(provided.encode("utf-8"), secret.encode("utf-8"))


def client_host(request: Request) -> str | None:
    forwarded = request.headers.get("X-Edge-Client-IP") if origin_verified(request) else None
    return forwarded or (request.client.host if request.client else None)
