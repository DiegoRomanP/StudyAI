"""Per-user (or per-IP) sliding-window rate limit for the expensive endpoints, active only in ``saas``.

The client IP comes from ``app.core.edge.client_host``. Behind Caddy, uvicorn's ``--proxy-headers`` rewrites
``request.client.host`` from ``X-Forwarded-For`` (``FORWARDED_ALLOW_IPS`` in ``deploy/docker-compose.yml``);
behind the Cloudflare Worker it is the ``X-Edge-Client-IP`` of a request carrying a valid ``X-Origin-Verify``.
"""

from __future__ import annotations

import ipaddress
import math
import threading
import time
from collections import deque
from collections.abc import Callable

from fastapi import Depends, Request

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.edge import client_host
from app.core.exceptions import RateLimitError
from app.models.user import User

_SWEEP_EVERY_SECONDS = 60


class SlidingWindowLimiter:
    """shortcut: en memoria, un solo worker; pasar a Redis si hay varios workers."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._windows: dict[str, int] = {}
        self._next_sweep = 0.0
        self._lock = threading.Lock()  # sync routes run in a thread pool

    def hit(self, bucket: str, key: str, *, limit: int, window_seconds: int) -> None:
        now = self._clock()
        with self._lock:
            self._windows[bucket] = window_seconds
            if now >= self._next_sweep:  # drop idle keys so rotating IPs cannot grow the dict forever
                self._next_sweep = now + _SWEEP_EVERY_SECONDS
                for k in [k for k, h in self._hits.items() if not h or h[-1] <= now - self._windows[k[0]]]:
                    del self._hits[k]
            hits = self._hits.setdefault((bucket, key), deque())
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                raise RateLimitError(max(1, math.ceil(hits[0] + window_seconds - now)))
            hits.append(now)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def _active() -> bool:
    settings = get_settings()
    return settings.is_saas and settings.RATE_LIMIT_ENABLED


def ip_key(host: str | None) -> str:
    """IPv4 as is (also IPv4-mapped IPv6); IPv6 grouped by /64, the smallest block one client usually gets."""
    if not host:
        return "unknown"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network(f"{ip}/64", strict=False))


def limit_ip(bucket: str, host: str | None, limit: int, window_seconds: int) -> None:
    if _active():
        limiter.hit(bucket, f"ip:{ip_key(host)}", limit=limit, window_seconds=window_seconds)


def rate_limit(bucket: str, limit: int, window_seconds: int) -> Callable[..., None]:
    """Dependency keyed by the signed-in user (resolved once per request by FastAPI's cache)."""

    def dependency(user: User = Depends(get_current_user)) -> None:
        if _active():
            limiter.hit(bucket, f"user:{user.id}", limit=limit, window_seconds=window_seconds)

    return dependency


def rate_limit_by_ip(bucket: str, limit: int, window_seconds: int) -> Callable[..., None]:
    """Same, keyed by client IP: for public endpoints with no user."""

    def dependency(request: Request) -> None:
        limit_ip(bucket, client_host(request), limit, window_seconds)

    return dependency
