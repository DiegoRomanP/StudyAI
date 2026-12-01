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


def generated(allow_visual=True):
    return MockLLMProvider._adaptive_session_content(
        {"pedagogy_snapshot": SNAPSHOT.model_dump(mode="json"), "allow_visual": allow_visual}, "Agua", 1, 2
    )


def build(data, allow_visual=True):
    return build_adaptive_session_content(data, CONFIG, SNAPSHOT, {}, allow_visual=allow_visual)


def test_the_demo_visual_is_published_and_linked_to_a_block():
    built = build(generated())
    (visual,) = built.draft.adaptive_assessment.stimuli

    assert len(visual.steps) == 3 and "<animate " in visual.svg
    assert [block.stimulus_id for block in built.draft.lesson_blocks].count(visual.id) == 1


def test_a_session_without_permission_publishes_no_visual():
    assert generated(allow_visual=False)["stimuli"] == []
    built = build(generated(), allow_visual=False)

    assert built.draft.adaptive_assessment.stimuli == []
    assert all(block.stimulus_id is None for block in built.draft.lesson_blocks)


def test_a_visual_that_breaks_a_criterion_is_dropped_and_the_lesson_survives():
    data = generated()
    data["stimuli"][0]["svg"] = data["stimuli"][0]["svg"].replace("dur='1.5s'", "dur='30s'")

    built = build(data)

    assert built.draft.adaptive_assessment.stimuli == [] and built.draft.lesson_blocks


def test_only_one_visual_per_session_survives():
    data = generated()
    data["stimuli"].append(data["stimuli"][0] | {"id": "otro"})

    assert [item.id for item in build(data).draft.adaptive_assessment.stimuli] == ["visual-demo"]


def test_the_visual_guide_is_only_sent_when_the_session_may_draw():
    plain = build_adaptive_session_prompt("Agua", "Entender", {}, CONFIG, SNAPSHOT, rich_content=True)
    drawing = build_adaptive_session_prompt("Agua", "Entender", {}, CONFIG, SNAPSHOT, allow_visual=True)

    assert '"kind":"svg"' not in plain
    assert '"kind":"svg"' in drawing and "purpose" in drawing


def test_visuals_per_plan_defaults_to_four():
    assert get_settings().VISUALS_PER_PLAN == 4
