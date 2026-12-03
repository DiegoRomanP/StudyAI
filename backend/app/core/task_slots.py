"""Concurrency cap for background tasks: a task waits for a free slot (per user and global) without holding a thread."""

from __future__ import annotations

import threading
from collections.abc import Callable
from functools import lru_cache

import anyio
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings

POLL_SECONDS = 0.2


class TaskSlots:
    def __init__(self, *, total: int, per_user: int) -> None:
        self._total = total
        self._per_user = per_user
        self._busy: dict[int, int] = {}
        self._lock = threading.Lock()

    def try_acquire(self, user_id: int) -> bool:
        with self._lock:
            if sum(self._busy.values()) >= self._total or self._busy.get(user_id, 0) >= self._per_user:
                return False
            self._busy[user_id] = self._busy.get(user_id, 0) + 1
            return True

    def release(self, user_id: int) -> None:
        with self._lock:
            self._busy[user_id] -= 1
            if not self._busy[user_id]:
                del self._busy[user_id]


@lru_cache
def _slots() -> TaskSlots:
    settings = get_settings()
    return TaskSlots(total=settings.BACKGROUND_TASK_SLOTS, per_user=settings.BACKGROUND_TASK_SLOTS_PER_USER)


async def run(user_id: int, task: Callable[..., object], *args: object) -> None:
    slots = _slots()
    # Polling is loop-agnostic and keeps queued tasks off the shared threadpool that serves requests.
    while not slots.try_acquire(user_id):
        await anyio.sleep(POLL_SECONDS)
    try:
        await run_in_threadpool(task, *args)
    finally:
        slots.release(user_id)
