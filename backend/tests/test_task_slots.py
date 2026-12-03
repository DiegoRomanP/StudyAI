"""Background tasks wait for a free slot: at most N per user and M overall."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

import main
from app.core import task_slots
from app.core.task_slots import TaskSlots


def _peaks(slots: TaskSlots, user_ids: list[int]) -> tuple[dict[int, int], int]:
    running: list[int] = []
    per_user: dict[int, int] = {}
    overall = [0]
    lock = threading.Lock()

    def work(user_id: int) -> None:
        with slots.slot(user_id):
            with lock:
                running.append(user_id)
                per_user[user_id] = max(per_user.get(user_id, 0), running.count(user_id))
                overall[0] = max(overall[0], len(running))
            time.sleep(0.05)
            with lock:
                running.remove(user_id)

    threads = [threading.Thread(target=work, args=(u,)) for u in user_ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    assert not any(t.is_alive() for t in threads)
    return per_user, overall[0]


def test_one_user_runs_at_most_per_user_tasks_at_once():
    assert _peaks(TaskSlots(total=8, per_user=2), [1] * 5)[0] == {1: 2}


def test_global_limit_caps_all_users():
    assert _peaks(TaskSlots(total=2, per_user=2), [1, 2, 3, 4])[1] == 2


def test_another_user_is_not_blocked_by_a_busy_user():
    slots = TaskSlots(total=8, per_user=2)
    release = threading.Event()

    def hog() -> None:
        with slots.slot(1):
            release.wait(5)

    hogs = [threading.Thread(target=hog) for _ in range(3)]
    for t in hogs:
        t.start()
    time.sleep(0.05)
    ran = threading.Event()

    def other() -> None:
        with slots.slot(2):
            ran.set()

    threading.Thread(target=other).start()
    assert ran.wait(1)
    release.set()
    for t in hogs:
        t.join(timeout=5)


def test_slot_is_released_when_the_task_raises():
    slots = TaskSlots(total=1, per_user=1)
    with pytest.raises(RuntimeError):
        with slots.slot(1):
            raise RuntimeError("boom")
    done = threading.Event()

    def take() -> None:
        with slots.slot(1):
            done.set()

    threading.Thread(target=take).start()
    assert done.wait(1)


def test_run_passes_arguments_through_the_limiter():
    seen = []
    task_slots.run(7, lambda *args: seen.append(args), 1, "x")
    assert seen == [(1, "x")]


def test_document_plan_and_reinforcement_tasks_go_through_the_limiter(monkeypatch):
    from tests.test_reinforcement import _review

    seen: list[tuple[int, str]] = []
    real = task_slots.run

    def spy(user_id, task, *args):
        seen.append((user_id, getattr(task, "__name__", "")))
        return real(user_id, task, *args)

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
