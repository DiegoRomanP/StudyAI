"""Completing a session only rates its own flashcards, with an SM-2 quality in 0..5."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import main
from app.db.session import SessionLocal
from app.models.flashcard import FlashcardReview
from tests.test_plan_delete import _build_ready_plan


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _cards(client, session_id) -> list[int]:
    questions = client.get(f"/quizzes/{session_id}").json()["questions"]
    return [q["id"] for q in questions if q["question_type"] == "FLASHCARD"]


@pytest.mark.parametrize("quality", [-1, 6])
def test_a_quality_out_of_range_is_422(client, quality):
    plan_id, session_id = _build_ready_plan(client, f"Calidad {quality}")
    card = _cards(client, session_id)[0]

    response = client.post(f"/sessions/{session_id}/complete", json={"flashcard_qualities": {str(card): quality}})

    assert response.status_code == 422
    client.delete(f"/plans/{plan_id}")


def test_a_question_of_another_session_is_ignored(client):
    plan_id, session_id = _build_ready_plan(client, "Pregunta ajena")
    other = next(s["id"] for s in client.get(f"/plans/{plan_id}").json()["sessions"] if s["id"] != session_id)
    own, foreign = _cards(client, session_id)[0], _cards(client, other)[0]

    response = client.post(
        f"/sessions/{session_id}/complete", json={"flashcard_qualities": {str(own): 4, str(foreign): 4}}
    )

    assert response.status_code == 200
    with SessionLocal() as db:
        rated = set(db.scalars(select(FlashcardReview.question_id).where(FlashcardReview.question_id.in_([own, foreign]))))
    assert rated == {own}
    client.delete(f"/plans/{plan_id}")
