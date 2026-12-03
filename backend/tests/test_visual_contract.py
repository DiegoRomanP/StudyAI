import pytest
from pydantic import TypeAdapter, ValidationError

from app.models.goal import GoalType
from app.pedagogy.contracts import PedagogySnapshot, StoredAssessmentQuestion
from app.pedagogy.registry import PROFILE_VISUALS, resolve_profile, snapshot_profile
from app.pedagogy.stimuli import EXPLAINER_ICONS, Stimulus, validate_stimuli
from app.strategies.goal_strategies import GoalStrategyFactory

STIMULUS = TypeAdapter(Stimulus)


def _visual(kind: str, focus: tuple[str, str], **fields: object) -> dict[str, object]:
    return {
        "id": "visual-1",
        "title": "Visual",
        "objective_ids": ["o1"],
        "origin": "generated_example",
        "kind": kind,
        "purpose": "Ver la relación",
        "steps": [{"focus": item, "caption": "Paso"} for item in focus],
        "text_alternative": "Descripción",
        **fields,
    }


def _explainer(**changes: object) -> dict[str, object]:
    return _visual("explainer", ("a", "a"), **{
        "layout": "process",
        "nodes": [{"id": "a", "label": "Entrada", "icon": "zap"}, {"id": "b", "label": "Salida"}],
        "edges": [{"from_id": "a", "to_id": "b", "label": "produce"}],
        **changes,
    })


def _plot(**changes: object) -> dict[str, object]:
    return _visual("function_plot", ("0", "1"), **{
        "expression": "a * x", "parameter": "a", "values": [1, 2], "x_min": 0, "x_max": 10,
        "x_label": "x", "y_label": "y", **changes,
    })


def test_visual_stimuli_validate_as_generated_examples():
    explainer, plot = validate_stimuli([_explainer(), {**_plot(), "id": "visual-2"}], {}, {"o1"})
    assert explainer.kind == "explainer"
    assert plot.series == []
    assert len(set(EXPLAINER_ICONS)) == len(EXPLAINER_ICONS)


@pytest.mark.parametrize(
    "data",
    [
        _explainer(steps=[{"focus": "a", "caption": "Paso"}, {"focus": "z", "caption": "Paso"}]),
        _explainer(steps=[{"focus": "a", "caption": "Paso"}]),
        _explainer(nodes=[{"id": "a", "label": "x" * 61}, {"id": "b", "label": "Salida"}]),
        _explainer(nodes=[{"id": "a", "label": "Entrada", "icon": "skull"}, {"id": "b", "label": "Salida"}]),
        _explainer(edges=[{"from_id": "a", "to_id": "z", "label": "produce"}]),
        _explainer(edges=[{"from_id": "a", "to_id": "b", "label": "produce"}] * 2),
        _explainer(purpose="Ver https://example.com"),
        _explainer(origin="derived", source_id="s1"),
        _plot(steps=[{"focus": "0", "caption": "Paso"}, {"focus": "2", "caption": "Paso"}]),
        _plot(parameter="x"),
        _plot(values=[1, 1.0]),
        _plot(values=[1, float("inf")]),
        _plot(x_max=0),
        _plot(x_max=1001),
        _plot(series=[[{"x": 0, "y": 0}]]),
        _plot(series=[[{"x": 0, "y": 0}] * 202] * 2),
        _plot(y_min=-1.0),
        _plot(y_min=1.0, y_max=1.0),
        _plot(y_min=2.0, y_max=1.0),
    ],
)
def test_visual_stimuli_reject_invalid_data(data):
    with pytest.raises(ValidationError):
        STIMULUS.validate_python(data)


def test_stored_visual_and_question_contracts_keep_backward_compatibility():
    plot = STIMULUS.validate_python(
        _plot(series=[[{"x": 0.0, "y": None}, {"x": 1.0, "y": 2.0}]] * 2)
    )
    assert plot.y_min is None and plot.y_max is None
    bounded = STIMULUS.validate_python(_plot(y_min=-2.0, y_max=2.0))
    assert bounded.y_min == -2.0 and bounded.y_max == 2.0

    question = StoredAssessmentQuestion.model_validate({
        "question_id": "q1",
        "kind": "multiple_choice",
        "prompt": "¿Valor?",
        "objective_ids": ["o1"],
        "options": ["1", "2", "3", "4"],
        "expected_answer": "2",
        "stimulus_id": "visual-1",
    })
    assert question.stimulus_hidden == []
    with_hidden = StoredAssessmentQuestion.model_validate({
        "question_id": "q2",
        "kind": "multiple_choice",
        "prompt": "¿Valor?",
        "objective_ids": ["o1"],
        "options": ["1", "2", "3", "4"],
        "expected_answer": "2",
        "stimulus_id": "visual-1",
        "stimulus_hidden": ["l2"],
    })
    assert with_hidden.stimulus_hidden == ["l2"]


def test_snapshots_without_visual_fit_still_validate():
    snapshot = snapshot_profile(resolve_profile("general", None), [])
    stored = snapshot.model_dump(mode="json")
    del stored["visual_fit"]
    assert PedagogySnapshot.model_validate(stored).visual_fit is None
    assert PedagogySnapshot.model_validate({**stored, "visual_fit": "cycle"}).visual_fit == "cycle"
    with pytest.raises(ValidationError):
        PedagogySnapshot.model_validate({**stored, "visual_fit": "svg"})


def test_profiles_and_goals_adapt_visuals():
    assert PROFILE_VISUALS["linguistic_interpretive"] == {"compare", "hierarchy", "parts"}
    assert len(PROFILE_VISUALS["general"]) == 8
    limits = {
        goal: (config.visual_max_nodes, config.visual_max_steps)
        for goal in GoalType
        for config in [GoalStrategyFactory.create(goal).get_session_config()]
    }
    assert limits == {GoalType.EXAM: (6, 5), GoalType.LEARNING: (8, 6), GoalType.MEMORIZATION: (5, 4)}
