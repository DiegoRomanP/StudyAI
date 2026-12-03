"""Background tasks wait for a free slot: at most N per user and M overall, without holding a thread while queued."""

import threading
import time

import anyio
import pytest
from fastapi.testclient import TestClient

import main
from app.core import task_slots
from app.core.task_slots import TaskSlots


@pytest.fixture
def slots(monkeypatch):
    def install(total: int, per_user: int) -> TaskSlots:
        instance = TaskSlots(total=total, per_user=per_user)
        monkeypatch.setattr(task_slots, "_slots", lambda: instance)
        monkeypatch.setattr(task_slots, "POLL_SECONDS", 0.01)
        return instance

    return install


def _peaks(user_ids: list[int]) -> tuple[dict[int, int], int]:
    running: list[int] = []
    per_user: dict[int, int] = {}
    overall = [0]
    lock = threading.Lock()

    def work(user_id: int) -> None:
        with lock:
            running.append(user_id)
            per_user[user_id] = max(per_user.get(user_id, 0), running.count(user_id))
            overall[0] = max(overall[0], len(running))
        time.sleep(0.05)
        with lock:
            running.remove(user_id)

    async def main_() -> None:
        async with anyio.create_task_group() as tg:
            for user_id in user_ids:
                tg.start_soon(task_slots.run, user_id, work, user_id)

    anyio.run(main_)
    return per_user, overall[0]


def test_one_user_runs_at_most_per_user_tasks_at_once(slots):
    slots(8, 2)
    assert _peaks([1] * 5)[0] == {1: 2}


def test_global_limit_caps_all_users(slots):
    slots(2, 2)
    assert _peaks([1, 2, 3, 4])[1] == 2


def test_another_user_is_not_blocked_by_a_busy_user():
    limiter = TaskSlots(total=8, per_user=2)
    assert limiter.try_acquire(1) and limiter.try_acquire(1)
    assert not limiter.try_acquire(1)
    assert limiter.try_acquire(2)


def test_slot_is_released_when_the_task_raises(slots):
    limiter = slots(1, 1)

    def boom() -> None:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        anyio.run(task_slots.run, 1, boom)
    assert limiter.try_acquire(1)


def test_queued_tasks_do_not_hold_threadpool_threads(slots):
    slots(1, 1)
    release = threading.Event()
    threads_seen: list[int] = []

    def work() -> None:
        threads_seen.append(threading.get_ident())
        release.wait(2)

    async def main_() -> None:
        async with anyio.create_task_group() as tg:
            for _ in range(5):
                tg.start_soon(task_slots.run, 1, work)
            await anyio.sleep(0.1)
            assert len(threads_seen) == 1
            assert anyio.to_thread.current_default_thread_limiter().borrowed_tokens == 1
            release.set()

    anyio.run(main_)
    assert len(threads_seen) == 5


def test_run_passes_arguments_through_the_limiter():
    seen = []
    anyio.run(task_slots.run, 7, lambda *args: seen.append(args), 1, "x")
    assert seen == [(1, "x")]


def test_document_plan_and_reinforcement_tasks_go_through_the_limiter(monkeypatch):
    from tests.test_reinforcement import _review

    seen: list[tuple[int, str]] = []
    real = task_slots.run

    async def spy(user_id, task, *args):
        seen.append((user_id, getattr(task, "__name__", "")))
        await real(user_id, task, *args)

    monkeypatch.setattr(task_slots, "run", spy)
    created: list[int] = []
    with TestClient(main.app) as client:
        _, review_id = _review(client, created, "Limitador")
        assert client.post(f"/sessions/{review_id}/reinforcement").status_code == 202
        for plan_id in created:
            client.delete(f"/plans/{plan_id}")
    names = {name for _, name in seen}
    assert {"index_document_task", "generate_plan_task", "generate_reinforcement_task"} <= names
    assert all(isinstance(user_id, int) for user_id, _ in seen)
