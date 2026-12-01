import { useState, type KeyboardEvent } from "react";

import type { SvgStimulus, VisualStep } from "../../api/adaptiveLearning";
import { hasAnimation, stepFrame } from "../../lib/svgImage";
import { Button } from "../ui";

const CONTROL = "min-h-11 min-w-11 aria-disabled:cursor-not-allowed aria-disabled:opacity-50";

export function VisualPlayer({ stimulus, steps }: { stimulus: SvgStimulus; steps: VisualStep[] }) {
  const [view, setView] = useState({ step: 0, play: 0 });
  const [plays, setPlays] = useState(0);
  const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  const last = steps.length - 1;
  const step = Math.min(view.step, last);
  const src = stepFrame(
    stimulus.svg,
    steps.slice(step + 1).map((item) => item.group_id),
    reduceMotion ? 0 : view.play,
  );

  function show(target: number) {
    if (target >= 0 && target <= last) setView({ step: target, play: 0 });
  }

  function replay() {
    setPlays(plays + 1);
    setView({ step, play: plays + 1 });
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    show(step + (event.key === "ArrowRight" ? 1 : -1));
  }

  return (
    <figure className="space-y-2" aria-label={`Visual por pasos: ${stimulus.title}`} onKeyDown={onKeyDown}>
      {stimulus.purpose ? <p className="text-sm text-text-primary">{stimulus.purpose}</p> : null}
      <img
        key={`${step}:${view.play}`}
        src={src}
        alt={stimulus.text_alternative}
        className="mx-auto max-h-[28rem] w-full rounded-control bg-white object-contain p-2"
      />
      <p aria-live="polite" className="font-medium text-text-primary">
        Paso {step + 1} de {steps.length}: {steps[step].caption}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" className={CONTROL} aria-disabled={step === 0} onClick={() => show(step - 1)}>
          Anterior
        </Button>
        {!reduceMotion && hasAnimation(stimulus.svg) ? (
          <Button type="button" variant="secondary" className={CONTROL} onClick={replay}>
            Reproducir
          </Button>
        ) : null}
        <Button type="button" variant="secondary" className={CONTROL} aria-disabled={step === last} onClick={() => show(step + 1)}>
          Siguiente
        </Button>
      </div>
      <figcaption className="text-sm text-text-muted">{stimulus.text_alternative}</figcaption>
    </figure>
  );
}
