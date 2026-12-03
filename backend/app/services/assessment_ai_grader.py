from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.exceptions import LLMError
from app.llm.base import LLMProvider
from app.llm.output_budget import complete_within_budget
from app.llm.output_parsers import parse_llm_json
from app.llm.prompts.assessment_grading import build_assessment_grading_prompt
from app.pedagogy.contracts import AssessmentRubricCriterion
from app.schemas.adaptive_learning import OpenAnswerEvaluationV2, RubricCriterionGradeV2
from app.services.usage_recorder import UsageRecorder

PASS_SCORE_THRESHOLD = 60.0
_MAX_FEEDBACK_CHARS = 4000
_MAX_WEAK_POINTS = 8
_MAX_WEAK_POINT_CHARS = 300
_MAX_COMMENT_CHARS = 1000


@dataclass(frozen=True)
class OpenAnswerGradingItem:
    question_id: str
    prompt: str
    student_answer: str
    rubric_criteria: Sequence[AssessmentRubricCriterion] = ()
    exemplar: str | None = None


class _LLMCriterionGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criterion_id: str = Field(min_length=1)
    score: float
    met: bool = True
    comment: str = ""


class _LLMEvaluationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(min_length=1)
    score: float
    feedback: str
    weak_points: list[str] = Field(default_factory=list)
    criterion_grades: list[_LLMCriterionGrade] = Field(default_factory=list)
    simulated: bool = False


class _LLMBatchGradingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evaluations: list[_LLMEvaluationItem]


def _clamp_score(value: float) -> float:
    if not math.isfinite(value):
        raise LLMError(
            "El proveedor de IA devolvió una puntuación no válida.",
            code="LLM_INVALID_RESPONSE",
        )
    return round(max(0.0, min(100.0, float(value))), 2)


def _serialize_item_for_context(item: OpenAnswerGradingItem) -> dict:
    return {
        "question_id": item.question_id,
        "prompt": item.prompt,
        "student_answer": item.student_answer,
        "exemplar": item.exemplar,
        "rubric_criteria": [
            {
                "criterion_id": criterion.criterion_id,
                "description": criterion.description,
                "descriptors": list(criterion.descriptors),
            }
            for criterion in item.rubric_criteria
        ],
    }


class AssessmentAIGrader:
    def grade_batch(
        self,
        *,
        llm: LLMProvider,
        items: Sequence[OpenAnswerGradingItem],
        topic: str = "",
        recorder: UsageRecorder | None = None,
    ) -> dict[str, OpenAnswerEvaluationV2]:
        if not items:
            return {}

        system, prompt = build_assessment_grading_prompt(items=items, topic=topic)
        context = {
            "topic": topic,
            "items": [_serialize_item_for_context(item) for item in items],
        }
        raw_text = complete_within_budget(
            llm,
            kind="assessment_grading",
            system=system,
            prompt=prompt,
            context=context,
            recorder=recorder,
        )
        parsed = parse_llm_json(raw_text)
        try:
            validated = _LLMBatchGradingResponse.model_validate(parsed)
        except ValidationError as exc:
            raise LLMError(
                "El proveedor de IA devolvió una evaluación con formato inválido.",
                code="LLM_INVALID_RESPONSE",
            ) from exc

        by_id = {entry.question_id: entry for entry in validated.evaluations}
        if any(item.question_id not in by_id for item in items):
            raise LLMError(
                "El proveedor de IA no devolvió la evaluación de todas las preguntas.",
                code="LLM_INVALID_RESPONSE",
            )

        results: dict[str, OpenAnswerEvaluationV2] = {}
        for item in items:
            raw_eval = by_id[item.question_id]
            score = _clamp_score(raw_eval.score)
            criteria_by_id = {c.criterion_id: c for c in item.rubric_criteria}
            seen_criteria: set[str] = set()
            criterion_grades: list[RubricCriterionGradeV2] = []
            for raw_grade in raw_eval.criterion_grades:
                if raw_grade.criterion_id not in criteria_by_id or raw_grade.criterion_id in seen_criteria:
                    continue
                seen_criteria.add(raw_grade.criterion_id)
                criterion_score = _clamp_score(raw_grade.score)
                criterion_grades.append(
                    RubricCriterionGradeV2(
                        criterion_id=raw_grade.criterion_id,
                        label=criteria_by_id[raw_grade.criterion_id].description,
                        score=criterion_score,
                        max_score=100.0,
                        met=criterion_score >= PASS_SCORE_THRESHOLD,
                        comment=raw_grade.comment.strip()[:_MAX_COMMENT_CHARS],
                    )
                )

            weak_points = [
                point.strip()[:_MAX_WEAK_POINT_CHARS]
                for point in raw_eval.weak_points
                if point.strip()
            ][:_MAX_WEAK_POINTS]

            feedback = raw_eval.feedback.strip()[:_MAX_FEEDBACK_CHARS]
            if not feedback:
                feedback = (
                    "Buen trabajo en tu respuesta."
                    if score >= PASS_SCORE_THRESHOLD
                    else "Vas por buen camino; revisa los puntos a reforzar para completar la idea."
                )

            results[item.question_id] = OpenAnswerEvaluationV2(
                score=score,
                passed=score >= PASS_SCORE_THRESHOLD,
                feedback=feedback,
                weak_points=weak_points,
                criterion_grades=criterion_grades,
                graded_by_ai=True,
                simulated=bool(raw_eval.simulated),
            )
        return results
