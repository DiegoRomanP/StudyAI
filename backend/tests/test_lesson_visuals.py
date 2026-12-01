from app.core.config import get_settings
from app.llm.mock_provider import MockLLMProvider
from app.llm.prompts.adaptive_session_content import build_adaptive_session_prompt
from app.pedagogy.contracts import LearningObjective
from app.pedagogy.registry import resolve_profile, snapshot_profile
from app.services.adaptive_content_builder import build_adaptive_session_content
from app.strategies.base import SessionConfig

CONFIG = SessionConfig(duration_minutes=20, flashcards=1, multiple_choice=2, emphasis="comprensión")
SNAPSHOT = snapshot_profile(resolve_profile("biology", None), [
    LearningObjective(id="ciclo", skill="ciclo", description="Explicar el ciclo", bloom_target="understand"),
])


def test_a_new_svg_from_the_ai_is_dropped_and_the_lesson_survives():
    data = MockLLMProvider._adaptive_session_content(
        {"pedagogy_snapshot": SNAPSHOT.model_dump(mode="json")}, "Agua", 1, 2
    )
    data["stimuli"] = [{
        "id": "dibujo", "kind": "svg", "title": "Ciclo", "objective_ids": ["ciclo"],
        "origin": "generated_example", "svg": "<svg viewBox='0 0 10 10'/>", "text_alternative": "Un ciclo.",
    }]
    data["lesson_blocks"][0]["stimulus_id"] = "dibujo"

    built = build_adaptive_session_content(data, CONFIG, SNAPSHOT, {}, allow_visual=True)

    assert built.draft.adaptive_assessment.stimuli == []
    assert built.draft.lesson_blocks and all(block.stimulus_id is None for block in built.draft.lesson_blocks)


def test_the_prompt_never_asks_for_an_svg():
    prompt = build_adaptive_session_prompt(
        "Agua", "Entender", {}, CONFIG, SNAPSHOT, rich_content=True, allow_visual=True
    )

    assert '"kind":"svg"' not in prompt


def test_visuals_per_plan_defaults_to_four():
    assert get_settings().VISUALS_PER_PLAN == 4
