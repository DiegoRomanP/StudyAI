import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import main
from app.core.config import get_settings
from app.core.exceptions import LLMError
from app.db.session import SessionLocal
from app.llm.mock_provider import MockLLMProvider
from app.llm.output_budget import complete_within_budget
from app.llm.prompts.adaptive_session_content import build_adaptive_session_prompt
from app.llm.prompts.topic_analysis import build_topic_analysis_prompt
from app.models.goal import GoalType
from app.models.plan import PlanTopic
from app.models.session import Session as StudySession
from app.pedagogy.contracts import AdaptiveSessionDraft, LearningObjective
from app.pedagogy.registry import PROFILE_VISUALS, resolve_profile, snapshot_profile
from app.pedagogy.stimuli import PlotPoint
from app.repositories.adaptive_content_repository import AdaptiveContentRepository
from app.services.adaptive_content_builder import build_adaptive_session_content
from app.services.plan_service import _visual_session_ids
from app.services.reinforcement_service import _generate_adaptive_content
from app.strategies.base import SessionConfig
from app.strategies.goal_strategies import GoalStrategyFactory
from tests.helpers import indexed_doc

CONFIG = SessionConfig(duration_minutes=20, flashcards=1, multiple_choice=2, emphasis="comprensión")
OBJECTIVE = LearningObjective(id="ciclo", skill="ciclo", description="Explicar el ciclo", bloom_target="understand")


def _snapshot(profile: str = "general", visual_fit: str | None = None):
    return snapshot_profile(resolve_profile(profile, None), [OBJECTIVE], visual_fit)


def _config(goal: GoalType) -> SessionConfig:
    return GoalStrategyFactory.create(goal).get_session_config()


def _fake_sample(expression, parameter, values, x_min, x_max):
    return [[PlotPoint(x=x_min, y=value), PlotPoint(x=x_max, y=value)] for value in values]


@pytest.fixture(autouse=True)
def validators(monkeypatch):
    monkeypatch.setattr("app.services.adaptive_content_builder.sample_function", _fake_sample)
    monkeypatch.setattr("app.pedagogy.function_plot.check_latex", lambda value: value)


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def _explainer(layout: str = "process", nodes: int = 2, steps: int = 2, **changes) -> dict:
    return {
        "id": "visual-1", "kind": "explainer", "title": "Ciclo", "objective_ids": ["ciclo"],
        "origin": "generated_example", "purpose": "Ver la relación", "layout": layout,
        "nodes": [{"id": f"n{i}", "label": f"Nodo {i}"} for i in range(nodes)],
        "steps": [{"focus": "n0", "caption": "Paso"}] * steps,
        "text_alternative": "Descripción", **changes,
    }


def _equations(lines: int = 2, **changes) -> dict:
    return {
        "id": "visual-1", "kind": "equation_steps", "title": "Despeje", "objective_ids": ["ciclo"],
        "origin": "generated_example", "purpose": "Ver el despeje",
        "lines": [{"id": f"l{i}", "latex": f"x = {i}", "explanation": "Paso"} for i in range(lines)],
        "steps": [{"focus": "l0", "caption": "Paso"}] * 2, "text_alternative": "Descripción", **changes,
    }


def _plot(**changes) -> dict:
    return {
        "id": "visual-1", "kind": "function_plot", "title": "Parábola", "objective_ids": ["ciclo"],
        "origin": "generated_example", "purpose": "Ver el efecto", "expression": "a*x**2", "parameter": "a",
        "values": [1, 2], "x_min": -5, "x_max": 5, "x_label": "x", "y_label": "y",
        "steps": [{"focus": "0", "caption": "Paso"}, {"focus": "1", "caption": "Paso"}],
        "text_alternative": "Descripción", **changes,
    }


def _build(stimuli, *, snapshot=None, config=CONFIG, allow_visual=True):
    snapshot = snapshot or _snapshot()
    data = MockLLMProvider._adaptive_session_content(
        {"pedagogy_snapshot": snapshot.model_dump(mode="json")}, "Agua", config.flashcards, config.multiple_choice
    )
    data["stimuli"] = stimuli
    return build_adaptive_session_content(data, config, snapshot, {}, allow_visual=allow_visual)


def _published(built) -> list:
    return built.draft.adaptive_assessment.stimuli


def test_a_new_svg_from_the_ai_is_dropped_and_the_lesson_survives():
    built = _build([{
        "id": "dibujo", "kind": "svg", "title": "Ciclo", "objective_ids": ["ciclo"],
        "origin": "generated_example", "svg": "<svg viewBox='0 0 10 10'/>", "text_alternative": "Un ciclo.",
    }])

    assert _published(built) == [] and built.draft.lesson_blocks


@pytest.mark.parametrize("visual", [_explainer(), _equations(), _plot()])
def test_a_valid_visual_is_published_linked_to_a_block_and_reloads(visual):
    built = _build([visual])

    assert [item.kind for item in _published(built)] == [visual["kind"]]
    assert [block.stimulus_id for block in built.draft.lesson_blocks].count("visual-1") == 1
    assert AdaptiveSessionDraft.from_storage(built.draft.model_dump(mode="json"))


def test_only_one_visual_per_session_survives():
    built = _build([_explainer(), _equations(id="visual-2")])

    assert [item.id for item in _published(built)] == ["visual-1"]


def test_a_session_without_permission_publishes_no_visual():
    built = _build([_explainer()], allow_visual=False)

    assert _published(built) == []
    assert all(block.stimulus_id is None for block in built.draft.lesson_blocks)


@pytest.mark.parametrize(
    "profile,visual",
    [("systemic_empirical", _explainer("timeline")), ("linguistic_interpretive", _equations()),
     ("applied_practical", _plot())],
)
def test_a_type_the_profile_does_not_allow_is_dropped(profile, visual):
    assert _published(_build([visual], snapshot=_snapshot(profile))) == []


@pytest.mark.parametrize(
    "goal,nodes,steps,accepted",
    [
        (GoalType.EXAM, 6, 5, True), (GoalType.EXAM, 7, 5, False), (GoalType.EXAM, 6, 6, False),
        (GoalType.LEARNING, 8, 6, True),
        (GoalType.MEMORIZATION, 5, 4, True), (GoalType.MEMORIZATION, 6, 4, False),
        (GoalType.MEMORIZATION, 5, 5, False),
    ],
)
def test_visual_limits_follow_the_goal(goal, nodes, steps, accepted):
    built = _build([_explainer(nodes=nodes, steps=steps)], config=_config(goal))

    assert bool(_published(built)) is accepted


def test_equation_lines_are_not_limited_by_the_node_maximum():
    assert _published(_build([_equations(lines=6)], config=_config(GoalType.MEMORIZATION)))


@pytest.mark.parametrize("series", [None, [[{"x": 0, "y": 99}]], "garbage"])
def test_function_plot_series_always_come_from_the_server(series):
    [plot] = _published(_build([_plot(**({} if series is None else {"series": series}))]))

    assert [[point.y for point in points] for points in plot.series] == [[1, 1], [2, 2]]


@pytest.mark.parametrize("error", [ValueError, RuntimeError, ZeroDivisionError, NotImplementedError])
def test_a_plot_the_evaluator_rejects_is_dropped_and_the_lesson_survives(monkeypatch, error):
    def fail(*_args):
        raise error("a*x**2")

    monkeypatch.setattr("app.services.adaptive_content_builder.sample_function", fail)

    built = _build([_plot()])

    assert _published(built) == [] and built.draft.lesson_blocks


@pytest.mark.parametrize(
    "stimuli",
    [
        [_explainer(nodes=1)], [_explainer(text_alternative="")], [_explainer(objective_ids=["otro"])],
        [_equations(lines=1)], ["no es un objeto"], [None], None, {"kind": "explainer"},
    ],
)
def test_any_malformed_visual_is_dropped_and_the_lesson_survives(stimuli):
    built = _build(stimuli)

    assert _published(built) == [] and built.draft.lesson_blocks


def _prompt(snapshot, config=CONFIG, allow_visual=True):
    return build_adaptive_session_prompt(
        "Agua", "Entender", {}, config, snapshot, rich_content=True, allow_visual=allow_visual
    )


def _guide(snapshot, config=CONFIG) -> str:
    plain, drawing = _prompt(snapshot, config, allow_visual=False), _prompt(snapshot, config)
    assert drawing.startswith(plain)
    return drawing[len(plain):]


def test_the_visual_guide_is_only_sent_when_the_session_may_draw():
    plain, guide = _prompt(_snapshot(), allow_visual=False), _guide(_snapshot())

    assert "equation_steps" not in plain and "text_alternative obligatorio" not in plain
    assert "text_alternative obligatorio" in guide and '"kind":"svg"' not in guide
    for limit in ("10", "16", "201", "60", "80", "160", "200", "1000"):
        assert limit in guide


def test_the_visual_guide_only_offers_what_the_profile_allows():
    guide = _guide(_snapshot("linguistic_interpretive"))

    assert all(token in guide for token in PROFILE_VISUALS["linguistic_interpretive"])
    for token in ("equation_steps", "function_plot", "timeline", "cycle", "process"):
        assert token not in guide


@pytest.mark.parametrize("goal", list(GoalType))
def test_the_visual_guide_carries_the_goal_limits_style_and_hint(goal):
    config = _config(goal)

    guide = _guide(_snapshot(visual_fit="cycle"), config)

    assert f"nodes de 2 a {config.visual_max_nodes}" in guide
    assert f"steps de 2 a {config.visual_max_steps}" in guide
    assert config.visual_style in guide and "Sugerencia para este tema: cycle" in guide


def test_topic_analysis_asks_for_the_visual_fit_only_in_adaptive_plans():
    adaptive = build_topic_analysis_prompt([], "Meta", adaptive=True)

    assert "visual_fit" in adaptive and "equation_steps" in adaptive
    assert "visual_fit" not in build_topic_analysis_prompt([], "Meta")


def _selection(fits: list[str | None], relevance: list[float], limit: int = 4) -> list[int]:
    sessions = [SimpleNamespace(id=i, topic_id=i, order_index=i) for i in range(len(fits))]
    snapshots = {i: _snapshot(visual_fit=fit) for i, fit in enumerate(fits)}
    return sorted(_visual_session_ids(sessions, snapshots, dict(enumerate(relevance)), limit))


def test_visuals_go_to_the_most_relevant_sessions_with_a_fit():
    assert _selection(["none", "cycle", "process", "parts"], [1.0, 0.2, 0.9, 0.5], limit=2) == [2, 3]
    assert _selection(["cycle", "cycle", "cycle"], [0.5, 0.5, 0.5], limit=2) == [0, 1]
    assert _selection(["none", "none"], [1.0, 0.9]) == []


def test_plans_without_fit_data_use_the_first_sessions():
    assert _selection([None] * 6, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]) == [0, 1, 2, 3]


def test_sessions_with_a_fit_come_first_and_the_ones_without_data_fill_the_rest():
    assert _selection([None, "none", None, "cycle"], [1.0, 1.0, 1.0, 0.1], limit=2) == [0, 3]


class _Provider(MockLLMProvider):
    def __init__(self, topics: list[dict] | None = None, truncate: bool = False) -> None:
        self.topics = topics
        self.truncate = truncate
        self.calls: list[str] = []
        self.content: list[tuple[str, dict]] = []

    def complete(self, *, kind, system, prompt, context=None, max_tokens=4096):
        self.calls.append(kind)
        if kind == "session_content":
            self.content.append((prompt, context))
            if self.truncate and context["allow_visual"]:
                raise LLMError("sin espacio", code="LLM_OUTPUT_LIMIT")
        if kind == "topic_analysis" and self.topics is not None:
            return json.dumps({"topics": self.topics})
        return super().complete(
            kind=kind, system=system, prompt=prompt, context=context, max_tokens=max_tokens
        )


def _topic(index: int, visual_fit: object, relevance: float = 0.9) -> dict:
    return {
        "name": f"Tema {index}", "subtopics": [], "difficulty": 3, "relevance": relevance,
        "topic_profile": "general", "visual_fit": visual_fit,
        "objectives": [{"id": f"o{index}", "skill": "s", "description": "d", "bloom_target": "understand"}],
    }


def _plan(client, monkeypatch, provider, goal_type: str = "LEARNING", **body) -> dict:
    monkeypatch.setattr("app.services.plan_service.get_llm_provider", lambda *_args: provider)
    monkeypatch.setattr("app.services.plan_service.uses_free_ai", lambda *_args: False)
    goal = client.post("/goals", json={"goal_type": goal_type, "title": "Visuales", "description": ""})
    response = client.post("/plans/generate", json={
        "goal_id": goal.json()["id"], "document_ids": [indexed_doc(client)], "content_version": 2, **body,
    })
    assert response.status_code == 202, response.text
    plan = client.get(f"/plans/{response.json()['id']}").json()
    assert plan["status"] == "READY", plan
    return plan


def _stored_visuals(plan: dict) -> list:
    with SessionLocal() as db:
        return [
            item
            for session in plan["sessions"]
            for item in AdaptiveContentRepository(db).get(session["id"]).adaptive_assessment.stimuli
        ]


def test_a_plan_keeps_two_plus_n_calls_and_only_fitted_sessions_ask_for_a_visual(client, monkeypatch):
    fits = ["none", "svg", ["cycle"], "cycle", "process", "parts", "compare", "timeline"] * 4
    topics = [_topic(i, fit, 1 - i / 100) for i, fit in enumerate(fits)]
    provider = _Provider(topics)

    plan = _plan(client, monkeypatch, provider)

    assert len(provider.calls) == 2 + len(plan["sessions"])
    allowed = [context for _, context in provider.content if context["allow_visual"]]
    assert len(plan["sessions"]) > 4 and len(allowed) == get_settings().VISUALS_PER_PLAN
    assert all(context["pedagogy_snapshot"]["visual_fit"] not in (None, "none") for context in allowed)
    assert len(_stored_visuals(plan)) == 4
    with SessionLocal() as db:
        stored = {
            topic.name: topic.pedagogy_snapshot["visual_fit"]
            for topic in db.scalars(select(PlanTopic).where(PlanTopic.plan_id == plan["id"]))
        }
    assert [stored[f"Tema {i}"] for i in range(4)] == ["none", None, None, "cycle"]


def test_a_fit_the_resolved_profile_does_not_allow_is_stored_without_data(client, monkeypatch):
    provider = _Provider([_topic(1, "timeline")])

    plan = _plan(client, monkeypatch, provider, profile_hint="systemic_empirical")

    assert provider.content[0][1]["pedagogy_snapshot"]["visual_fit"] is None
    assert provider.content[0][1]["allow_visual"] and plan["sessions"]


def test_a_truncated_lesson_is_retried_without_the_visual(client, monkeypatch):
    provider = _Provider([_topic(1, "cycle")], truncate=True)

    plan = _plan(client, monkeypatch, provider)

    assert provider.calls.count("session_content") == 2 and len(plan["sessions"]) == 1
    (first_prompt, first), (retry_prompt, retry) = provider.content
    assert first["allow_visual"] and not retry["allow_visual"]
    assert "text_alternative obligatorio" in first_prompt and "text_alternative obligatorio" not in retry_prompt
    assert _stored_visuals(plan) == []


def test_the_retry_request_replaces_prompt_and_context_and_keeps_pacing():
    provider = _Provider(truncate=True)
    seen, paced = [], []
    recorder = SimpleNamespace(record=lambda **kwargs: seen.append(kwargs["error"]))
    snapshot = _snapshot().model_dump(mode="json")
    base = {"content_version": 2, "pedagogy_snapshot": snapshot, "flashcards": 1, "multiple_choice": 2}

    complete_within_budget(
        provider, kind="session_content", system="s", prompt="con", context={**base, "allow_visual": True},
        retry=("sin", {**base, "allow_visual": False}), before_retry=lambda: paced.append(1), recorder=recorder,
    )

    assert [prompt for prompt, _ in provider.content] == ["con", "sin"]
    assert len(seen) == 2 and seen[0].code == "LLM_OUTPUT_LIMIT" and seen[1] is None and paced == [1]


@pytest.mark.parametrize(
    "visual_fit,per_plan,truncate,asked",
    [
        ("cycle", 4, False, [True]), (None, 4, False, [True]), ("none", 4, False, [False]),
        ("cycle", 0, False, [False]), ("cycle", 4, True, [True, False]),
    ],
)
def test_reinforcement_asks_for_a_visual_only_when_the_topic_may_have_one(
    client, monkeypatch, visual_fit, per_plan, truncate, asked
):
    topics = [_topic(1, visual_fit)]
    plan = _plan(client, monkeypatch, _Provider(topics))
    provider = _Provider(truncate=truncate)
    monkeypatch.setattr(get_settings(), "VISUALS_PER_PLAN", per_plan)

    with SessionLocal() as db:
        session = db.get(StudySession, plan["sessions"][0]["id"])
        content = _generate_adaptive_content(
            db, provider, session, session.plan, "Meta", _config(GoalType.LEARNING)
        )

    assert [context["allow_visual"] for _, context in provider.content] == asked
    assert len(_published(content)) == int(asked[-1])


@pytest.mark.parametrize("profile", list(PROFILE_VISUALS))
@pytest.mark.parametrize("goal", list(GoalType))
def test_the_demo_visual_is_valid_for_every_profile_and_goal(profile, goal):
    config, provider, seen = _config(goal), MockLLMProvider(), set()
    for visual_fit in [None] * len(PROFILE_VISUALS[profile]) + sorted(PROFILE_VISUALS[profile]):
        snapshot = _snapshot(profile, visual_fit)
        data = json.loads(provider.complete(kind="session_content", system="", prompt="", context={
            "content_version": 2, "pedagogy_snapshot": snapshot.model_dump(mode="json"),
            "flashcards": config.flashcards, "multiple_choice": config.multiple_choice, "allow_visual": True,
        }))

        [visual] = _published(build_adaptive_session_content(data, config, snapshot, {}, allow_visual=True))

        token = visual.layout if visual.kind == "explainer" else visual.kind
        assert visual_fit in (None, token)
        seen.add(token)
    assert seen == PROFILE_VISUALS[profile]


def test_a_demo_session_without_permission_has_no_visual():
    data = MockLLMProvider._adaptive_session_content(
        {"pedagogy_snapshot": _snapshot().model_dump(mode="json")}, "Agua", 1, 2
    )

    assert data["stimuli"] == []


@pytest.mark.parametrize("goal", ["EXAM", "LEARNING", "MEMORIZATION"])
def test_a_demo_plan_shows_the_three_visual_types(client, monkeypatch, goal):
    plan = _plan(client, monkeypatch, _Provider(), goal)

    visuals = _stored_visuals(plan)

    assert len(visuals) == min(4, len(plan["sessions"]))
    assert {item.kind for item in visuals} == {"explainer", "equation_steps", "function_plot"}


def test_visuals_per_plan_defaults_to_four():
    assert get_settings().VISUALS_PER_PLAN == 4


def _build_with_question(stimuli, question_overrides: dict, *, snapshot=None, allow_visual=True):
    snapshot = snapshot or _snapshot()
    data = MockLLMProvider._adaptive_session_content(
        {"pedagogy_snapshot": snapshot.model_dump(mode="json")}, "Agua", CONFIG.flashcards, CONFIG.multiple_choice
    )
    data["questions"][0] = {**data["questions"][0], **question_overrides}
    data["stimuli"] = stimuli
    return build_adaptive_session_content(data, CONFIG, snapshot, {}, allow_visual=allow_visual)


def test_function_plot_receives_server_y_domain(monkeypatch):
    monkeypatch.setattr(
        "app.pedagogy.function_plot.robust_y_domain", lambda _series: (-2.5, 7.5), raising=False
    )

    [plot] = _published(_build([_plot()]))

    assert (plot.y_min, plot.y_max) == (-2.5, 7.5)


def test_stimulus_hidden_hides_matching_explainer_nodes_and_ignores_invalid_declared_ids():
    visual = {
        **_explainer(),
        "nodes": [
            {"id": "n0", "label": "Evaporación"},
            {"id": "n1", "label": "Condensación"},
            {"id": "n2", "label": "Precipitación"},
        ],
    }
    built = _build_with_question(
        [visual],
        {
            "kind": "multiple_choice",
            "mode": "single",
            "options": ["Evaporación", "Fusión", "Sublimación", "Ebullición"],
            "expected_answer": "Evaporación",
            "stimulus_id": "visual-1",
            "stimulus_hidden": ["n2", "inexistente", "bad id!", 123, ""],
        },
    )

    question = built.draft.adaptive_assessment.questions[0]
    assert question.stimulus_id == "visual-1"
    assert question.stimulus_hidden == ["n0", "n2"]


def test_stimulus_hidden_in_equation_steps_hides_from_first_matching_line_onward():
    visual = {
        **_equations(),
        "lines": [
            {"id": "l0", "latex": "2x + 4 = 10", "explanation": "Planteamiento"},
            {"id": "l1", "latex": "2x = 6", "explanation": "Se resta cuatro"},
            {"id": "l2", "latex": "x = 3", "explanation": "Resultado"},
        ],
    }
    built = _build_with_question(
        [visual],
        {
            "kind": "short_answer",
            "grading_mode": "exact",
            "expected_answer": ["6"],
            "stimulus_id": "visual-1",
        },
        snapshot=_snapshot("logical_deductive"),
    )

    question = built.draft.adaptive_assessment.questions[0]
    assert question.stimulus_id == "visual-1"
    assert question.stimulus_hidden == ["l1", "l2"]


def test_stimulus_hidden_in_function_plot_hides_matching_value():
    built = _build_with_question(
        [_plot(values=[1, 2, 3])],
        {
            "kind": "step_by_step",
            "grading_mode": "numeric",
            "expected_answer": "2",
            "rubric_criteria": [{
                "criterion_id": "c1", "description": "Justifica", "descriptors": ["Explica el paso."],
            }],
            "stimulus_id": "visual-1",
        },
        snapshot=_snapshot("logical_deductive"),
    )

    question = built.draft.adaptive_assessment.questions[0]
    assert question.stimulus_id == "visual-1"
    assert question.stimulus_hidden == ["1"]


def test_stimulus_hidden_unlinks_visual_when_nothing_remains_visible():
    visual = {
        **_explainer(),
        "nodes": [
            {"id": "n0", "label": "Evaporación"},
            {"id": "n1", "label": "Condensación"},
        ],
    }
    built = _build_with_question(
        [visual],
        {
            "kind": "multiple_choice",
            "mode": "single",
            "options": ["Evaporación", "Fusión", "Sublimación", "Ebullición"],
            "expected_answer": "Evaporación",
            "stimulus_id": "visual-1",
            "stimulus_hidden": ["n1"],
        },
    )

    question = built.draft.adaptive_assessment.questions[0]
    assert question.stimulus_id is None
    assert question.stimulus_hidden == []
    assert [item.id for item in _published(built)] == ["visual-1"]


def test_unlinked_question_clears_stimulus_hidden():
    built = _build_with_question(
        [],
        {"stimulus_id": "visual-1", "stimulus_hidden": ["n0"]},
        allow_visual=False,
    )

    question = built.draft.adaptive_assessment.questions[0]
    assert question.stimulus_id is None
    assert question.stimulus_hidden == []


def test_prompts_describe_latex_escaping_word_limit_201_points_and_stimulus_hidden():
    plain = _prompt(_snapshot("logical_deductive"), allow_visual=False)
    guide = _guide(_snapshot("logical_deductive"))

    assert "stimulus_hidden" in plain
    assert "\\\\" in guide
    assert "delimitadores" in guide
    assert "24" in guide
    assert "201" in guide
    assert "41" not in guide


def test_demo_mock_exercises_latex_function_plot_explainer_and_stimulus_hidden():
    provider = MockLLMProvider()
    seen = {}
    for profile, visual_fit in [
        ("logical_deductive", "equation_steps"),
        ("logical_deductive", "function_plot"),
        ("general", "process"),
    ]:
        snapshot = _snapshot(profile, visual_fit)
        data = json.loads(provider.complete(kind="session_content", system="", prompt="", context={
            "content_version": 2, "pedagogy_snapshot": snapshot.model_dump(mode="json"),
            "flashcards": CONFIG.flashcards, "multiple_choice": CONFIG.multiple_choice, "allow_visual": True,
        }))
        built = build_adaptive_session_content(data, CONFIG, snapshot, {}, allow_visual=True)
        seen[visual_fit] = built

    eq_visual = seen["equation_steps"].draft.adaptive_assessment.stimuli[0]
    assert any("\\frac" in line.latex for line in eq_visual.lines)
    assert any("\\sqrt" in line.latex for line in eq_visual.lines)
    assert any("\\times" in line.latex for line in eq_visual.lines)
    assert any("\\neq" in line.latex for line in eq_visual.lines)

    plot_visual = seen["function_plot"].draft.adaptive_assessment.stimuli[0]
    assert "tan" in plot_visual.expression or "/" in plot_visual.expression

    explainer_visual = seen["process"].draft.adaptive_assessment.stimuli[0]
    assert all(len(word) <= 24 for node in explainer_visual.nodes for word in node.label.split())
    assert any(len(word) >= 10 for node in explainer_visual.nodes for word in node.label.split())

    for built in seen.values():
        linked = [q for q in built.draft.adaptive_assessment.questions if q.stimulus_id == "visual-demo"]
        assert linked and all(q.stimulus_hidden for q in linked)
