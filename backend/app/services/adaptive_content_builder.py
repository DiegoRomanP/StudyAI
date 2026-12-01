"""Validate the model's merged v2 lesson and assessment before publication."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, ValidationError

from app.core.exceptions import LLMError
from app.core.logging import get_logger
from app.llm.prompts.adaptive_session_content import PROFILE_LESSON_KINDS
from app.pedagogy import function_plot as _function_plot
from app.pedagogy.answer_normalization import normalize_exact_answer, parse_numeric_answer
from app.pedagogy.contracts import (
    AdaptiveAssessmentPayload,
    AdaptiveSessionDraft,
    AssessmentMatchingPair,
    FeedbackMode,
    GroundedAssessmentFeedback,
    LessonBlock,
    PedagogySnapshot,
    StoredAssessmentQuestion,
    validate_formative_rubric,
)
from app.pedagogy.function_plot import sample_function
from app.pedagogy.registry import PROFILE_VISUALS
from app.pedagogy.stimuli import (
    Body,
    EquationStepsStimulus,
    ExplainerStimulus,
    FunctionPlotStimulus,
    Label,
    PlotPoint,
    VisualStimulus,
    evidence_excerpt,
    has_source_heading,
    validate_stimuli,
)
from app.strategies.base import SessionConfig

_Body = TypeAdapter(Body)
_Keyword = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
_FORMAT_ALIASES = {"numeric": "short_answer", "sequence": "matching", "rubric": "essay"}
_FORMULA = re.compile(r"\S\s*[=≈≠≤≥]\s*\S|\\(?:frac|sqrt)\s*\{")
logger = get_logger(__name__)


def _reason(exc: Exception) -> str:
    """The validation cause without echoing the model's text into the logs."""
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(map(str, error['loc']))}: {error['msg']}" for error in exc.errors(include_input=False)
        )[:500]
    return str(exc)[:500]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _SourceCitation(_Input):
    source_id: str = Field(min_length=1, max_length=80)
    quote: str = Field(min_length=1, max_length=1000)


class _FeedbackCitation(_SourceCitation):
    mode: FeedbackMode
    heading: Label | None = None


class _LessonBlock(_Input):
    id: Label
    kind: Label
    objective_ids: list[str] = Field(min_length=1, max_length=12)
    content_markdown: Body
    source_citations: list[_SourceCitation] = Field(default_factory=list, max_length=4)
    stimulus_id: str | None = None


class _Flashcard(_Input):
    prompt: Label
    answer: Body
    objective_ids: list[str] = Field(min_length=1, max_length=12)


class _GeneratedContent(_Input):
    lesson_blocks: list[_LessonBlock] = Field(min_length=2, max_length=10)
    flashcards: list[_Flashcard] = Field(max_length=8)
    questions: list[dict] = Field(max_length=7)
    youtube_keywords: list[_Keyword] = Field(max_length=4)
    stimuli: object = None


@dataclass(frozen=True)
class AdaptiveBuiltContent:
    content_markdown: str
    keywords: list[str]
    flashcards: list[dict]
    draft: AdaptiveSessionDraft


def _check_objectives(values: list[str], allowed: set[str]) -> None:
    if not values or len(values) != len(set(values)) or not set(values).issubset(allowed):
        raise ValueError("Expected distinct objective IDs from the session snapshot.")


def _lesson_blocks(
    blocks: list[_LessonBlock], snapshot: PedagogySnapshot, sources: Mapping[str, str], objective_ids: set[str]
) -> list[LessonBlock]:
    if not set(PROFILE_LESSON_KINDS[snapshot.profile_id]).issubset({block.kind for block in blocks}):
        raise ValueError("The lesson is missing one of its profile's teaching blocks.")
    if len({block.id for block in blocks}) != len(blocks):
        raise ValueError("Lesson block IDs must be unique.")
    result = []
    for block in blocks:
        _check_objectives(block.objective_ids, objective_ids)
        source_ids = []
        for citation in block.source_citations:
            try:
                evidence_excerpt(sources, citation.source_id, citation.quote)
            except ValueError:
                # An unverifiable citation is dropped, never published: the lesson stays usable.
                logger.warning("Dropped a lesson citation that is not in %s.", citation.source_id[:80])
                continue
            source_ids.append(citation.source_id)
        result.append(LessonBlock(
            id=block.id, kind=block.kind, objective_ids=block.objective_ids,
            content_markdown=block.content_markdown, stimulus_id=block.stimulus_id,
            source_refs=list(dict.fromkeys(source_ids)),
        ))
    if {id_ for block in result for id_ in block.objective_ids} != objective_ids:
        raise ValueError("Every objective must appear in the lesson.")
    return result


def _grounded_feedback(
    raw: object, snapshot: PedagogySnapshot, sources: Mapping[str, str]
) -> list[GroundedAssessmentFeedback]:
    items = [raw] if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        items = []
    result = []
    seen_modes: set[str] = set()
    # Feedback is optional: an entry that is malformed, repeats a mode, uses a mode the
    # profile does not allow or quotes text outside the session's fragments is dropped.
    for item in items:
        try:
            entry = _FeedbackCitation.model_validate(item)
            if entry.mode in seen_modes or entry.mode not in snapshot.feedback_modes:
                raise ValueError("Feedback mode repeated or not permitted by the profile.")
            excerpt = _Body.validate_python(evidence_excerpt(sources, entry.source_id, entry.quote))
        except ValueError as exc:
            logger.warning("Dropped assessment feedback: %s", _reason(exc))
            continue
        reference = "Revisa este fragmento del material."
        if entry.mode == "chapter_reference" and entry.heading and has_source_heading(
            sources[entry.source_id], entry.heading
        ):
            reference = f"Revisa el apartado «{entry.heading}»."
        elif entry.mode == "formula":
            if _FORMULA.search(excerpt) is None:
                continue
            reference = "Revisa la fórmula con este fragmento del material."
        elif entry.mode == "counterargument":
            reference = "Contrasta tu respuesta con este fragmento del material."
        seen_modes.add(entry.mode)  # unique modes also keep the list within its limit of 3
        result.append(GroundedAssessmentFeedback(
            mode=entry.mode, text=f"{reference}\n{excerpt}", source_id=entry.source_id,
        ))
    return result


def _remap_presentation_ids(question: StoredAssessmentQuestion) -> StoredAssessmentQuestion:
    if question.kind == "sequence":
        ids = {item.id: uuid4().hex for item in question.sequence_items}
        return question.model_copy(update={
            "sequence_items": [item.model_copy(update={"id": ids[item.id]}) for item in question.sequence_items],
            "expected_answer": [ids[id_] for id_ in question.expected_answer],
        })
    if question.kind == "matching":
        left = {item.id: uuid4().hex for item in question.matching_left}
        right = {item.id: uuid4().hex for item in question.matching_right}
        return question.model_copy(update={
            "matching_left": [item.model_copy(update={"id": left[item.id]}) for item in question.matching_left],
            "matching_right": [item.model_copy(update={"id": right[item.id]}) for item in question.matching_right],
            "matching_pairs": [
                AssessmentMatchingPair(left_id=left[pair.left_id], right_id=right[pair.right_id])
                for pair in question.matching_pairs
            ],
        })
    return question


def _assessment_question(
    raw: dict, snapshot: PedagogySnapshot, sources: Mapping[str, str], objective_ids: set[str]
) -> tuple[StoredAssessmentQuestion, list[str]]:
    fields = dict(raw)
    citations = fields.pop("feedback", [])
    raw_hidden = fields.pop("stimulus_hidden", None)
    declared_hidden = (
        [item.strip() for item in raw_hidden if isinstance(item, str) and item.strip()]
        if isinstance(raw_hidden, list)
        else []
    )
    fields["question_id"] = f"adaptive:{uuid4().hex}"
    fields["prompt"] = _Body.validate_python(fields.get("prompt"))
    question = StoredAssessmentQuestion.model_validate(fields)
    _check_objectives(question.objective_ids, objective_ids)
    format_ = _FORMAT_ALIASES.get(question.kind, question.kind)
    allowed = format_ in snapshot.allowed_question_types
    if question.kind == "rubric":
        allowed = allowed or "step_by_step" in snapshot.allowed_question_types
        validate_formative_rubric(question.rubric_criteria)
    if not allowed:
        raise ValueError("The question format is not configured for this profile.")
    if question.kind == "numeric":
        if not isinstance(question.expected_answer, str):
            raise ValueError("Numeric questions require an exact key.")
        parse_numeric_answer(question.expected_answer)
    question = _remap_presentation_ids(question)
    question.feedback = _grounded_feedback(citations, snapshot, sources)
    return question, declared_hidden


def _assessment_questions(
    questions: list[dict], snapshot: PedagogySnapshot, sources: Mapping[str, str], objective_ids: set[str],
    limit: int,
) -> tuple[list[StoredAssessmentQuestion], dict[str, list[str]]]:
    result: list[StoredAssessmentQuestion] = []
    declared_hidden: dict[str, list[str]] = {}
    for raw in questions[:limit]:
        try:
            question, declared = _assessment_question(raw, snapshot, sources, objective_ids)
            result.append(question)
            declared_hidden[question.question_id] = declared
        except (ValueError, TypeError) as exc:
            # Like v1, the session keeps the valid questions; the checks below still
            # require every objective and one objective question to survive.
            logger.warning("Dropped an adaptive question: %s", _reason(exc))
    if not result:
        raise ValueError("No valid assessment question.")
    if {id_ for question in result for id_ in question.objective_ids} != objective_ids:
        raise ValueError("Every objective must appear in an assessment question.")
    if not any(q.kind not in {"essay", "rubric"} and q.grading_mode != "formative" for q in result):
        raise ValueError("The assessment requires an objective question.")
    return result, declared_hidden


def _y_domain(series: list[list[PlotPoint]]) -> tuple[float, float]:
    fn = getattr(_function_plot, "robust_y_domain", None)
    if fn is not None:
        return fn(series)
    ys = [point.y for line in series for point in line if point.y is not None]
    if not ys:
        return (-1.0, 1.0)
    low, high = min(ys), max(ys)
    return (low - 1.0, high + 1.0) if low == high else (low, high)


def _lesson_visual(stimulus: VisualStimulus, config: SessionConfig, snapshot: PedagogySnapshot) -> VisualStimulus:
    explainer = isinstance(stimulus, ExplainerStimulus)
    if (
        (stimulus.layout if explainer else stimulus.kind) not in PROFILE_VISUALS[snapshot.profile_id]
        or len(stimulus.steps) > config.visual_max_steps
        or (explainer and len(stimulus.nodes) > config.visual_max_nodes)
    ):
        raise ValueError("The visual is outside the profile's types or the goal's limits.")
    if not isinstance(stimulus, FunctionPlotStimulus):
        return stimulus
    raw_series = sample_function(
        stimulus.expression, stimulus.parameter, stimulus.values, stimulus.x_min, stimulus.x_max
    )
    series = [
        [point if isinstance(point, PlotPoint) else PlotPoint(x=point.x, y=point.y) for point in line]
        for line in raw_series
    ]
    y_min, y_max = _y_domain(series)
    return FunctionPlotStimulus.model_validate({
        **dict(stimulus), "series": series, "y_min": y_min, "y_max": y_max,
    })


def _optional_stimuli(
    raw: object, sources: Mapping[str, str], config: SessionConfig, snapshot: PedagogySnapshot, allow_visual: bool
) -> list:
    """Stimuli are optional extras: an invalid or repeated one is dropped, not fatal."""
    objective_ids = {item.id for item in snapshot.objectives}
    result = []
    for item in raw[:12] if isinstance(raw, list) else []:
        try:
            if item.get("kind") == "svg":
                raise ValueError("AI-written SVG drawings are no longer accepted.")
            if item.get("kind") == "function_plot":
                item = {**item, "series": []}
            [stimulus] = validate_stimuli([item], sources, objective_ids)
            if isinstance(stimulus, VisualStimulus):
                if not allow_visual or any(isinstance(kept, VisualStimulus) for kept in result):
                    raise ValueError("This session cannot take another visual.")
                stimulus = _lesson_visual(stimulus, config, snapshot)
        except Exception as exc:
            logger.warning(
                "Dropped a stimulus: %s", _reason(exc) if isinstance(exc, ValueError) else type(exc).__name__
            )
            continue
        if all(stimulus.id != kept.id for kept in result):
            result.append(stimulus)
    return result


def _with_linked_visual(blocks: list, stimuli: list) -> list:
    visual = next((item for item in stimuli if isinstance(item, VisualStimulus)), None)
    if visual is None or any(block.stimulus_id == visual.id for block in blocks):
        return blocks
    for index, block in enumerate(blocks):
        if block.stimulus_id is None and set(block.objective_ids) & set(visual.objective_ids):
            return [*blocks[:index], block.model_copy(update={"stimulus_id": visual.id}), *blocks[index + 1:]]
    return blocks


def _without_dangling_stimuli(items: list, stimuli: list) -> list:
    """Unlink a block or question from a dropped stimulus (or one with no shared objective)."""
    objectives = {stimulus.id: set(stimulus.objective_ids) for stimulus in stimuli}
    result = []
    for item in items:
        if item.stimulus_id is None or objectives.get(item.stimulus_id, set()) & set(item.objective_ids):
            result.append(item)
        else:
            updates = (
                {"stimulus_id": None, "stimulus_hidden": []}
                if hasattr(item, "stimulus_hidden")
                else {"stimulus_id": None}
            )
            result.append(item.model_copy(update=updates))
    return result


def _answer_keys(question: StoredAssessmentQuestion) -> list[str]:
    if question.kind in {"multiple_choice", "short_answer", "step_by_step", "numeric"}:
        if isinstance(question.expected_answer, str):
            return [question.expected_answer]
        if isinstance(question.expected_answer, list):
            return list(question.expected_answer)
    if question.kind == "sequence":
        return [item.text for item in question.sequence_items]
    return []


def _matches_any(text: str, keys: list[str]) -> bool:
    norm_text = normalize_exact_answer(text)
    if not norm_text:
        return False
    for key in keys:
        norm_key = normalize_exact_answer(key)
        if not norm_key:
            continue
        start = r"(?<!\w)" if norm_key[0].isalnum() else ""
        end = r"(?!\w)" if norm_key[-1].isalnum() else ""
        if re.search(start + re.escape(norm_key) + end, norm_text) is not None:
            return True
    return False


def _matches_plot_value(value: float, keys: list[str]) -> bool:
    if _matches_any(str(value), keys):
        return True
    for key in keys:
        try:
            if float(parse_numeric_answer(key)) == float(value):
                return True
        except ValueError:
            continue
    return False


def _hidden_parts(
    question: StoredAssessmentQuestion, declared: list[str], stimulus: VisualStimulus
) -> tuple[list[str], int]:
    answer_keys = _answer_keys(question)
    if isinstance(stimulus, ExplainerStimulus):
        part_ids = [node.id for node in stimulus.nodes]
        valid_declared = set(declared) & set(part_ids)
        hidden_set = {
            node.id
            for node in stimulus.nodes
            if node.id in valid_declared or _matches_any(node.label, answer_keys)
        }
        return [part_id for part_id in part_ids if part_id in hidden_set], len(part_ids)
    if isinstance(stimulus, EquationStepsStimulus):
        part_ids = [line.id for line in stimulus.lines]
        valid_declared = set(declared) & set(part_ids)
        for index, line in enumerate(stimulus.lines):
            if line.id in valid_declared or _matches_any(f"{line.latex} {line.explanation}", answer_keys):
                return part_ids[index:], len(part_ids)
        return [], len(part_ids)
    part_ids = [str(index) for index in range(len(stimulus.values))]
    valid_declared = set(declared) & set(part_ids)
    hidden_set = {
        str(index)
        for index, value in enumerate(stimulus.values)
        if str(index) in valid_declared or _matches_plot_value(value, answer_keys)
    }
    return [part_id for part_id in part_ids if part_id in hidden_set], len(part_ids)


def _with_question_hidden(
    questions: list[StoredAssessmentQuestion],
    declared_hidden: Mapping[str, list[str]],
    stimuli: list,
) -> list[StoredAssessmentQuestion]:
    visuals = {stimulus.id: stimulus for stimulus in stimuli if isinstance(stimulus, VisualStimulus)}
    result = []
    for question in questions:
        stimulus = visuals.get(question.stimulus_id) if question.stimulus_id else None
        if stimulus is None:
            result.append(
                question.model_copy(update={"stimulus_hidden": []}) if question.stimulus_hidden else question
            )
            continue
        hidden, total = _hidden_parts(question, declared_hidden.get(question.question_id, []), stimulus)
        if len(hidden) >= total:
            result.append(question.model_copy(update={"stimulus_id": None, "stimulus_hidden": []}))
        else:
            result.append(question.model_copy(update={"stimulus_hidden": hidden}))
    return result


def build_adaptive_session_content(
    data: dict, config: SessionConfig, snapshot: PedagogySnapshot, sources: Mapping[str, str],
    *, allow_visual: bool = False,
) -> AdaptiveBuiltContent:
    try:
        raw = _GeneratedContent.model_validate(data)
        if len(raw.flashcards) != config.flashcards:
            raise ValueError("Flashcard count must match the goal strategy.")
        objective_ids = {item.id for item in snapshot.objectives}
        if not objective_ids or len(objective_ids) != len(snapshot.objectives):
            raise ValueError("The snapshot requires distinct learning objectives.")
        for card in raw.flashcards:
            _check_objectives(card.objective_ids, objective_ids)
        blocks = _lesson_blocks(raw.lesson_blocks, snapshot, sources, objective_ids)
        questions, declared_hidden = _assessment_questions(
            raw.questions, snapshot, sources, objective_ids, config.multiple_choice
        )
        stimuli = _optional_stimuli(raw.stimuli, sources, config, snapshot, allow_visual)
        blocks = _with_linked_visual(_without_dangling_stimuli(blocks, stimuli), stimuli)
        questions = _with_question_hidden(_without_dangling_stimuli(questions, stimuli), declared_hidden, stimuli)
        # The same validator also applies when a draft is loaded again from storage.
        draft = AdaptiveSessionDraft(
            pedagogy_snapshot=snapshot,
            lesson_blocks=blocks,
            adaptive_assessment=AdaptiveAssessmentPayload(
                schema_version=2, question_objectives={}, questions=questions, stimuli=stimuli,
            ),
            assessment_revision=uuid4().hex,
            assessment_state="open",
        )
        return AdaptiveBuiltContent(
            content_markdown="\n\n".join(block.content_markdown for block in blocks),
            keywords=[_Body.validate_python(keyword) for keyword in raw.youtube_keywords],
            flashcards=[card.model_dump() for card in raw.flashcards],
            draft=draft,
        )
    except ValueError as exc:
        logger.warning("Rejected adaptive session content: %s", _reason(exc))
        raise LLMError(
            "La IA no devolvió una lección y una evaluación adaptativas válidas.",
            code="LLM_INVALID_RESPONSE",
        ) from exc
