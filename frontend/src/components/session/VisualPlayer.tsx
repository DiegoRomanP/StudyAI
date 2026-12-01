import { useState, type KeyboardEvent } from "react";

import type { EquationStepsStimulus, ExplainerStimulus, FunctionPlotStimulus } from "../../api/adaptiveLearning";
import { Button } from "../ui";
import { DiagramExplainer } from "./explainers/DiagramExplainer";
import { EquationSteps } from "./explainers/EquationSteps";
import { FunctionPlot } from "./explainers/FunctionPlot";

type VisualStimulus = ExplainerStimulus | EquationStepsStimulus | FunctionPlotStimulus;

const CONTROL =
  "aria-disabled:cursor-not-allowed aria-disabled:bg-surface-disabled aria-disabled:text-text-muted";

export function VisualPlayer({ stimulus }: { stimulus: VisualStimulus }) {
  const [view, setView] = useState({ step: 0, replay: 0, started: false });
  const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  const last = stimulus.steps.length - 1;
  const step = Math.min(view.step, last);
  const props = { step, reduceMotion: reduceMotion || !view.started };

  function show(target: number) {
    if (target >= 0 && target <= last) setView({ ...view, step: target, started: true });
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    show(step + (event.key === "ArrowRight" ? 1 : -1));
  }

  return (
    <figure className="space-y-3" aria-label={`Visual por pasos: ${stimulus.title}`} onKeyDown={onKeyDown}>
      <p className="text-sm text-text-primary">{stimulus.purpose}</p>
      <div key={view.replay}>
        {stimulus.kind === "explainer" ? (
          <DiagramExplainer stimulus={stimulus} {...props} />
        ) : stimulus.kind === "equation_steps" ? (
          <EquationSteps stimulus={stimulus} {...props} />
        ) : (
          <FunctionPlot stimulus={stimulus} {...props} />
        )}
      </div>
      <p aria-live="polite" className="font-medium text-text-primary">
        Paso {step + 1} de {stimulus.steps.length}: {stimulus.steps[step].caption}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" className={CONTROL} aria-disabled={step === 0} onClick={() => show(step - 1)}>
          Paso anterior
        </Button>
        {!reduceMotion && (
          <Button
            type="button"
            variant="secondary"
            onClick={() => setView({ step, replay: view.replay + 1, started: true })}
          >
            Reproducir
          </Button>
        )}
        <Button type="button" variant="secondary" className={CONTROL} aria-disabled={step === last} onClick={() => show(step + 1)}>
          Paso siguiente
        </Button>
      </div>
      <figcaption className="text-sm text-text-muted">{stimulus.text_alternative}</figcaption>
    </figure>
  );
}
