import { domMax, LazyMotion, type PanInfo } from "motion/react";
import * as m from "motion/react-m";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import type { EquationStepsStimulus, ExplainerStimulus, FunctionPlotStimulus } from "../../api/adaptiveLearning";
import { Button } from "../ui";
import { DiagramExplainer } from "./explainers/DiagramExplainer";
import { EquationSteps } from "./explainers/EquationSteps";
import { FunctionPlot } from "./explainers/FunctionPlot";

type VisualStimulus = ExplainerStimulus | EquationStepsStimulus | FunctionPlotStimulus;

const AUTO_PLAY_MS = 2000;
const SWIPE_THRESHOLD = 40;
const CONTROL =
  "aria-disabled:cursor-not-allowed aria-disabled:bg-surface-disabled aria-disabled:text-text-muted";

function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || target.isContentEditable;
}

function isHorizontallyScrollable(target: EventTarget | null, boundary: EventTarget): boolean {
  let node = target instanceof HTMLElement ? target : null;
  while (node && node !== boundary) {
    if (node.scrollWidth > node.clientWidth) {
      const overflowX = window.getComputedStyle(node).overflowX;
      if (
        overflowX === "auto" ||
        overflowX === "scroll" ||
        node.classList.contains("overflow-x-auto") ||
        node.classList.contains("overflow-x-scroll")
      ) {
        return true;
      }
    }
    node = node.parentElement;
  }
  return false;
}

export function VisualPlayer({
  stimulus,
  mode = "lesson",
  hidden,
}: {
  stimulus: VisualStimulus;
  mode?: "lesson" | "schema";
  hidden?: string[];
}) {
  const [step, setStep] = useState(0);
  const [animate, setAnimate] = useState<"none" | "step">("none");
  const [playing, setPlaying] = useState(false);
  const replayTimerRef = useRef<number | null>(null);

  const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ?? false;
  const isSchema = mode === "schema";
  const last = Math.max(0, stimulus.steps.length - 1);
  const activeStep = isSchema ? last : Math.min(step, last);
  const effectiveReduceMotion = isSchema || reduceMotion;
  const effectiveAnimate: "none" | "step" = effectiveReduceMotion ? "none" : animate;

  function cancelReplayTimer() {
    if (replayTimerRef.current !== null) {
      window.clearTimeout(replayTimerRef.current);
      replayTimerRef.current = null;
    }
  }

  useEffect(() => cancelReplayTimer, []);

  useEffect(() => {
    if (!playing || effectiveReduceMotion || isSchema) return;
    if (activeStep >= last) {
      setPlaying(false);
      return;
    }
    const id = window.setTimeout(() => {
      const next = Math.min(activeStep + 1, last);
      setStep(next);
      setAnimate("step");
      if (next >= last) setPlaying(false);
    }, AUTO_PLAY_MS);
    return () => window.clearTimeout(id);
  }, [playing, activeStep, last, effectiveReduceMotion, isSchema]);

  function triggerStepAnimation() {
    if (effectiveReduceMotion) return;
    cancelReplayTimer();
    if (animate === "none") {
      setAnimate("step");
      return;
    }
    setAnimate("none");
    replayTimerRef.current = window.setTimeout(() => {
      replayTimerRef.current = null;
      setAnimate("step");
    }, 0);
  }

  function show(target: number) {
    if (target < 0 || target > last) return;
    cancelReplayTimer();
    setPlaying(false);
    setStep(target);
    if (!effectiveReduceMotion && target !== activeStep) {
      setAnimate("step");
    }
  }

  function replayStep() {
    setPlaying(false);
    triggerStepAnimation();
  }

  function togglePlayAll() {
    if (effectiveReduceMotion) return;
    if (playing) {
      setPlaying(false);
      return;
    }
    if (last === 0) {
      triggerStepAnimation();
      return;
    }
    if (activeStep >= last) {
      cancelReplayTimer();
      setStep(0);
      setAnimate("step");
      setPlaying(true);
      return;
    }
    triggerStepAnimation();
    setPlaying(true);
  }

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (isEditableTarget(event.target)) return;

    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      if (isHorizontallyScrollable(event.target, event.currentTarget)) return;
      event.preventDefault();
      show(activeStep + (event.key === "ArrowRight" ? 1 : -1));
      return;
    }
    if (event.key === "Home") {
      event.preventDefault();
      show(0);
      return;
    }
    if (event.key === "End") {
      event.preventDefault();
      show(last);
      return;
    }
    if (/^[1-6]$/.test(event.key)) {
      const index = Number(event.key) - 1;
      if (index <= last) {
        event.preventDefault();
        show(index);
      }
    }
  }

  function onPanEnd(_event: MouseEvent | TouchEvent | PointerEvent, info: PanInfo) {
    if (Math.abs(info.offset.x) <= Math.abs(info.offset.y)) return;
    if (info.offset.x < -SWIPE_THRESHOLD) {
      show(activeStep + 1);
    } else if (info.offset.x > SWIPE_THRESHOLD) {
      show(activeStep - 1);
    }
  }

  const explainerProps = {
    step: activeStep,
    reduceMotion: effectiveReduceMotion,
    animate: effectiveAnimate,
    hidden,
  };

  const visual =
    stimulus.kind === "explainer" ? (
      <DiagramExplainer stimulus={stimulus} {...explainerProps} />
    ) : stimulus.kind === "equation_steps" ? (
      <EquationSteps stimulus={stimulus} {...explainerProps} />
    ) : (
      <FunctionPlot stimulus={stimulus} {...explainerProps} />
    );

  if (isSchema) {
    return (
      <figure className="space-y-3" aria-label={`Esquema: ${stimulus.title}`}>
        <p className="text-sm text-text-primary">{stimulus.purpose}</p>
        <div>{visual}</div>
      </figure>
    );
  }

  return (
    <figure
      tabIndex={0}
      aria-keyshortcuts="ArrowLeft ArrowRight Home End 1 2 3 4 5 6"
      className="space-y-3 rounded-control"
      aria-label={`Visual por pasos: ${stimulus.title}`}
      onKeyDown={onKeyDown}
    >
      <p className="text-sm text-text-primary">{stimulus.purpose}</p>
      <LazyMotion features={domMax} strict>
        <m.div className="touch-pan-y" style={{ touchAction: "pan-y" }} onPanEnd={onPanEnd}>
          {visual}
        </m.div>
      </LazyMotion>
      <p aria-live="polite" className="font-medium text-text-primary">
        Paso {activeStep + 1} de {stimulus.steps.length}: {stimulus.steps[activeStep]?.caption ?? ""}
      </p>
      {stimulus.steps.length > 0 && (
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Progreso de pasos">
          {stimulus.steps.map((item, index) => {
            const current = index === activeStep;
            return (
              <button
                key={`${item.focus}-${index}`}
                type="button"
                aria-label={`Ir al paso ${index + 1}`}
                aria-current={current ? "step" : undefined}
                onClick={() => show(index)}
                className="group inline-flex min-h-11 min-w-11 items-center justify-center rounded-full"
              >
                <span
                  aria-hidden="true"
                  className={`rounded-full transition-colors duration-micro motion-reduce:transition-none ${
                    current
                      ? "h-3 w-3 bg-action-fill"
                      : "h-2.5 w-2.5 border border-control bg-surface-muted group-hover:border-action-hover"
                  }`}
                />
              </button>
            );
          })}
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" className={CONTROL} aria-disabled={activeStep === 0} onClick={() => show(activeStep - 1)}>
          Paso anterior
        </Button>
        {!reduceMotion && (
          <>
            <Button type="button" variant="secondary" onClick={replayStep}>
              Animar paso
            </Button>
            <Button type="button" variant="secondary" onClick={togglePlayAll}>
              {playing ? "Pausa" : "Animar todo"}
            </Button>
          </>
        )}
        <Button type="button" variant="secondary" className={CONTROL} aria-disabled={activeStep === last} onClick={() => show(activeStep + 1)}>
          Paso siguiente
        </Button>
      </div>
      <p className="text-caption text-text-muted">← → para cambiar de paso</p>
      <figcaption className="text-sm text-text-muted">{stimulus.text_alternative}</figcaption>
    </figure>
  );
}
