"""Concurrency cap for background tasks: a task waits for a free slot (per user, then global) instead of failing."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache

from app.core.config import get_settings


class TaskSlots:
    def __init__(self, *, total: int, per_user: int) -> None:
        self._total = threading.BoundedSemaphore(total)
        self._per_user = per_user
        self._busy: dict[int, int] = {}
        self._changed = threading.Condition()

    @contextmanager
    def slot(self, user_id: int) -> Iterator[None]:
        # Per-user slot first, so a user queued behind their own tasks never holds a global one.
        with self._changed:
            self._changed.wait_for(lambda: self._busy.get(user_id, 0) < self._per_user)
            self._busy[user_id] = self._busy.get(user_id, 0) + 1
        try:
            with self._total:
                yield
        finally:
            with self._changed:
                self._busy[user_id] -= 1
                if not self._busy[user_id]:
                    del self._busy[user_id]
                self._changed.notify_all()


@lru_cache
def _slots() -> TaskSlots:
    settings = get_settings()
    return TaskSlots(total=settings.BACKGROUND_TASK_SLOTS, per_user=settings.BACKGROUND_TASK_SLOTS_PER_USER)


def run(user_id: int, task: Callable[..., object], *args: object) -> None:
    with _slots().slot(user_id):
        task(*args)
