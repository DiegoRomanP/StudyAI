import { useEffect, useRef } from "react";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";

import type {
  AssessmentMatchingPair,
  AssessmentQuestionV2,
  AssessmentResponseV2,
  AssessmentResultItemV2,
  AssessmentResultV2,
  LearningObjective,
  OpenAnswerEvaluationV2,
} from "../../api/adaptiveLearning";
import { Badge, Card } from "../ui";
import { SafeMarkdown } from "./SafeMarkdown";

function answerLabel(
  answer: AssessmentResultItemV2["submitted_answer"] | AssessmentResultItemV2["expected_answer"],
  question?: AssessmentQuestionV2,
): string {
  if (answer === null || answer === undefined) return "Sin respuesta registrada.";
  if (typeof answer === "boolean") return answer ? "Verdadero" : "Falso";
  if (typeof answer === "string") return answer;
  if (Array.isArray(answer) && answer.length > 0 && typeof answer[0] === "object") {
    const pairs = answer as AssessmentMatchingPair[];
    if (question?.kind === "matching") {
      const left = new Map(question.matching_left.map((item) => [item.id, item.text]));
      const right = new Map(question.matching_right.map((item) => [item.id, item.text]));
      return pairs.map((pair) => `${left.get(pair.left_id) ?? "Elemento"} → ${right.get(pair.right_id) ?? "Elemento"}`).join("; ");
    }
  }
  if (Array.isArray(answer) && question?.kind === "sequence") {
    const labelById = new Map(question.sequence_items.map((item) => [item.id, item.text]));
    return answer.map((id) => labelById.get(String(id)) ?? String(id)).join(" → ");
  }
  return Array.isArray(answer) ? answer.join(", ") : String(answer);
}

function questionById(assessment: AssessmentResponseV2, questionId: string) {
  return assessment.questions.find((question) => question.question_id === questionId);
}

function openEvaluationTone(evaluation: OpenAnswerEvaluationV2) {
  if (evaluation.passed || evaluation.score >= 70) {
    return {
      container: "bg-state-correct-subtle text-state-correct",
      label: "Aprobada",
      Icon: CheckCircle2,
    };
  }
  if (evaluation.score >= 40) {
    return {
      container: "bg-state-warning-subtle text-state-warning",
      label: "En progreso",
      Icon: AlertTriangle,
    };
  }
  return {
    container: "bg-state-error-subtle text-state-error",
    label: "Por reforzar",
    Icon: XCircle,
  };
}

function objectiveById(objectives: LearningObjective[], objectiveId: string) {
  return objectives.find((objective) => objective.id === objectiveId);
}

export function AdaptiveAssessmentResult({
  assessment,
  result,
  objectives,
}: {
  assessment: AssessmentResponseV2;
  result: AssessmentResultV2;
  objectives: LearningObjective[];
}) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const formativeQuestionIdsWithGroundedFeedback = new Set(
    result.formative_feedback
      .filter((feedback) => feedback.grounded_feedback && feedback.grounded_feedback.length > 0)
      .map((feedback) => feedback.question_id),
  );

  const aiEvaluatedCount = result.formative_feedback.filter((feedback) => feedback.ai_evaluation != null).length;

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  return (
    <section className="space-y-4" aria-labelledby="adaptive-results-title">
      <Card className="space-y-5" aria-labelledby="adaptive-results-title">
        <div>
          <h2
            ref={headingRef}
            id="adaptive-results-title"
            tabIndex={-1}
            className="scroll-mt-20 font-display text-xl font-semibold text-text-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-action"
          >
            Resultados de evaluación
          </h2>
        </div>

        <section aria-labelledby="adaptive-objective-score-title" className="space-y-3">
          <h3 id="adaptive-objective-score-title" className="font-semibold text-text-primary">
            {aiEvaluatedCount > 0 ? "Nota global" : "Nota objetiva"}
          </h3>
          {result.total > 0 || aiEvaluatedCount > 0 ? (
            <p className="text-text-primary">
              {result.score} %
              {result.total > 0 && ` · ${result.correct} de ${result.total} respuestas objetivas correctas`}
              {aiEvaluatedCount > 0 && ` · ${aiEvaluatedCount} ${aiEvaluatedCount === 1 ? "respuesta abierta calificada" : "respuestas abiertas calificadas"} por IA`}
            </p>
          ) : (
            <p className="text-text-muted">Esta evaluación no incluyó preguntas con corrección objetiva.</p>
          )}
          {result.objective_results.length > 0 && (
            <ul className="space-y-2">
              {result.objective_results.map((item) => {
                const objective = objectiveById(objectives, item.objective_id);
                return (
                  <li key={item.objective_id} className="rounded-control border border-line p-3">
                    <h4 className="font-medium text-text-primary">{objective?.skill ?? item.objective_id}</h4>
                    <p className="text-sm text-text-muted">
                      {item.correct} de {item.total} respuestas correctas
                    </p>
                    {objective?.description && <p className="mt-1 text-sm text-text-muted">{objective.description}</p>}
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section aria-labelledby="adaptive-answer-review-title" className="space-y-3">
          <h3 id="adaptive-answer-review-title" className="font-semibold text-text-primary">
            Respuestas y feedback
          </h3>
          <ol className="space-y-3">
            {result.detail.map((item) => {
              const question = questionById(assessment, item.question_id);
              const flashcardAnsweredByQuality = item.kind === "flashcard" && item.quality !== null && item.quality !== undefined;
              const duplicateGroundedFeedback = formativeQuestionIdsWithGroundedFeedback.has(item.question_id);
              return (
                <li key={item.question_id}>
                  <article className="rounded-control border border-line p-4 space-y-3">
                    <h4 className="font-medium text-text-primary">
                      {question?.prompt ?? `Pregunta ${item.question_id}`}
                    </h4>
                    <div className="flex flex-wrap gap-2">
                      {item.correct !== null && item.correct !== undefined && (
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
                            item.correct
                              ? "bg-state-correct-subtle text-state-correct"
                              : "bg-state-warning-subtle text-state-warning"
                          }`}
                        >
                          {item.correct ? (
                            <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5" />
                          ) : (
                            <AlertTriangle aria-hidden="true" className="h-3.5 w-3.5" />
                          )}
                          {item.correct ? "Correcta" : "Para revisar"}
                        </span>
                      )}
                      {item.quality !== null && item.quality !== undefined && (
                        <Badge color="brand">Autoevaluación de memoria: {item.quality} de 5</Badge>
                      )}
                    </div>
                    {!flashcardAnsweredByQuality && (
                      <div className="space-y-2 text-sm">
                        <p className="text-text-muted">Tu respuesta</p>
                        <div className="whitespace-pre-wrap break-words text-text-primary">
                          {answerLabel(item.submitted_answer, question)}
                        </div>
                        {item.expected_answer !== null && item.expected_answer !== undefined && (
                          <>
                            <p className="pt-2 text-text-muted">Respuesta esperada</p>
                            <div className="prose-study max-w-none text-text-primary">
                              <SafeMarkdown>{answerLabel(item.expected_answer, question)}</SafeMarkdown>
                            </div>
                          </>
                        )}
                      </div>
                    )}
                    {item.feedback && (
                      <div>
                        <p className="font-medium text-text-primary">Feedback</p>
                        <div className="prose-study max-w-none text-text-muted">
                          <SafeMarkdown>{item.feedback}</SafeMarkdown>
                        </div>
                      </div>
                    )}
                    {!duplicateGroundedFeedback && item.grounded_feedback.length > 0 && (
                      <div className="space-y-2 rounded-control bg-surface-subtle p-3">
                        <p className="font-medium text-text-primary">Feedback respaldado por el material</p>
                        {item.grounded_feedback.map((feedback, index) => (
                          <div key={`${feedback.mode}:${index}`} className="prose-study max-w-none text-sm text-text-muted">
                            <SafeMarkdown>{feedback.text}</SafeMarkdown>
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                </li>
              );
            })}
          </ol>
        </section>

        {result.formative_feedback.length > 0 && (
          <section aria-labelledby="adaptive-formative-title" className="space-y-3">
            <h3 id="adaptive-formative-title" className="font-semibold text-text-primary">
              Rúbrica y feedback formativo
            </h3>
            {result.formative_feedback.map((feedback) => {
              const question = questionById(assessment, feedback.question_id);
              const ratingById = feedback.criterion_ratings ?? {};
              const aiEvaluation = feedback.ai_evaluation;
              const aiTone = aiEvaluation ? openEvaluationTone(aiEvaluation) : null;
              return (
                <article key={feedback.question_id} className="rounded-control border border-line p-4 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h4 className="font-medium text-text-primary">
                      {question?.prompt ?? `Pregunta ${feedback.question_id}`}
                    </h4>
                    {aiEvaluation && aiTone && (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${aiTone.container}`}>
                          <aiTone.Icon aria-hidden="true" className="h-3.5 w-3.5" />
                          {aiTone.label} · {aiEvaluation.score} / 100
                        </span>
                        {aiEvaluation.simulated && (
                          <Badge color="slate">Evaluación simulada (modo demo)</Badge>
                        )}
                      </div>
                    )}
                  </div>
                  {aiEvaluation?.feedback ? (
                    <div className="prose-study max-w-none text-sm text-text-primary">
                      <SafeMarkdown>{aiEvaluation.feedback}</SafeMarkdown>
                    </div>
                  ) : null}
                  {feedback.message && feedback.message !== aiEvaluation?.feedback && (
                    <div className="prose-study max-w-none text-sm text-text-muted">
                      <SafeMarkdown>{feedback.message}</SafeMarkdown>
                    </div>
                  )}
                  {aiEvaluation?.criterion_grades && aiEvaluation.criterion_grades.length > 0 && (
                    <div className="space-y-2">
                      <p className="text-sm font-medium text-text-primary">Desglose por criterio</p>
                      <ul className="space-y-2">
                        {aiEvaluation.criterion_grades.map((criterion) => (
                          <li key={criterion.criterion_id} className="rounded-control border border-line bg-surface-subtle p-3 space-y-1">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-sm font-medium text-text-primary">
                                {criterion.label ?? criterion.criterion_id}
                              </span>
                              <div className="flex items-center gap-2">
                                {criterion.met !== undefined && (
                                  <span
                                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                                      criterion.met
                                        ? "bg-state-correct-subtle text-state-correct"
                                        : "bg-state-warning-subtle text-state-warning"
                                    }`}
                                  >
                                    {criterion.met ? "Cumplido" : "Por mejorar"}
                                  </span>
                                )}
                                <span className="text-xs font-medium text-text-muted">
                                  {criterion.max_score !== undefined
                                    ? `${criterion.score} / ${criterion.max_score}`
                                    : `${criterion.score} %`}
                                </span>
                              </div>
                            </div>
                            {criterion.comment && (
                              <div className="prose-study max-w-none text-sm text-text-muted">
                                <SafeMarkdown>{criterion.comment}</SafeMarkdown>
                              </div>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {aiEvaluation?.weak_points && aiEvaluation.weak_points.length > 0 && (
                    <div className="space-y-2 rounded-control border border-state-warning/40 bg-state-warning-subtle p-3">
                      <p className="flex items-center gap-1.5 text-sm font-medium text-state-warning">
                        <AlertTriangle aria-hidden="true" className="h-4 w-4 shrink-0" />
                        Puntos a reforzar
                      </p>
                      <ul className="list-disc space-y-1 pl-5 text-sm text-text-primary">
                        {aiEvaluation.weak_points.map((point, index) => (
                          <li key={`${feedback.question_id}-weak-${index}`}>
                            <SafeMarkdown>{point}</SafeMarkdown>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {feedback.submitted_text !== null && feedback.submitted_text !== undefined && (
                    <div>
                      <p className="text-sm font-medium text-text-primary">Texto entregado</p>
                      <div className="whitespace-pre-wrap break-words text-sm text-text-muted">{feedback.submitted_text}</div>
                    </div>
                  )}
                  {feedback.submitted_final_answer !== null && feedback.submitted_final_answer !== undefined && (
                    <div>
                      <p className="text-sm font-medium text-text-primary">Respuesta final entregada</p>
                      <div className="whitespace-pre-wrap break-words text-sm text-text-muted">{feedback.submitted_final_answer}</div>
                    </div>
                  )}
                  {feedback.criteria && feedback.criteria.length > 0 && (
                    <ul className="space-y-2">
                      {feedback.criteria.map((criterion) => (
                        <li key={criterion.criterion_id}>
                          <p className="text-sm font-medium text-text-primary">{criterion.description}</p>
                          <p className="text-sm text-text-muted">{criterion.descriptors.join(" · ")}</p>
                          {ratingById[criterion.criterion_id] !== undefined && (
                            <p className="text-sm text-text-muted">
                              Autovaloración entregada: {ratingById[criterion.criterion_id]} de 2
                            </p>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                  {feedback.procedure_rubric_weights && (
                    <p className="text-sm text-text-muted">
                      Guía formativa de pesos: resultado {Math.round(feedback.procedure_rubric_weights.result * 100)} %,
                      procedimiento {Math.round(feedback.procedure_rubric_weights.procedure * 100)} %. Esta guía no modifica la nota objetiva.
                    </p>
                  )}
                  {feedback.exemplar && (
                    <div>
                      <p className="font-medium text-text-primary">Ejemplo de respuesta</p>
                      <div className="prose-study max-w-none text-sm text-text-muted">
                        <SafeMarkdown>{feedback.exemplar}</SafeMarkdown>
                      </div>
                    </div>
                  )}
                  {feedback.grounded_feedback && feedback.grounded_feedback.length > 0 && (
                    <div className="space-y-2 rounded-control bg-surface-subtle p-3">
                      <p className="font-medium text-text-primary">Feedback respaldado por el material</p>
                      {feedback.grounded_feedback.map((grounded, index) => (
                        <div key={`${grounded.mode}:${index}`} className="prose-study max-w-none text-sm text-text-muted">
                          <SafeMarkdown>{grounded.text}</SafeMarkdown>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              );
            })}
          </section>
        )}
      </Card>
    </section>
  );
}
