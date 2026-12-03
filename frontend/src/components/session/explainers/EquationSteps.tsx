import katex, { type KatexOptions } from "katex";
import "katex/dist/katex.min.css";
import { useLayoutEffect, useMemo, useRef } from "react";

import type { EquationStepsStimulus } from "../../../api/adaptiveLearning";
import { PRESETS } from "../../motion/presets";

const KATEX_OPTIONS: KatexOptions = {
  displayMode: true,
  throwOnError: true,
  trust: false,
  maxSize: 10,
  maxExpand: 200,
};

function renderLatex(latex: string): string | null {
  try {
    return katex.renderToString(latex, KATEX_OPTIONS);
  } catch {
    return null;
  }
}

interface EquationStepsProps {
  stimulus: EquationStepsStimulus;
  step: number;
  reduceMotion: boolean;
  animate?: "none" | "step";
  hidden?: string[];
}

interface LineProps {
  line: EquationStepsStimulus["lines"][number];
  position: number;
  current: boolean;
  reduceMotion: boolean;
  animate: "none" | "step";
  isStepTarget: boolean;
  isHidden: boolean;
  showNumber: boolean;
}

function Line({
  line,
  position,
  current,
  reduceMotion,
  animate,
  isStepTarget,
  isHidden,
  showNumber,
}: LineProps) {
  const itemRef = useRef<HTMLLIElement>(null);
  const runningRef = useRef<Animation | null>(null);
  const hasMountedRef = useRef(false);
  const prevAnimateRef = useRef(animate);

  const html = useMemo(() => (isHidden ? null : renderLatex(line.latex)), [isHidden, line.latex]);

  useLayoutEffect(() => {
    const isMount = !hasMountedRef.current;
    hasMountedRef.current = true;
    const becameActive = prevAnimateRef.current === "none" && animate === "step";
    prevAnimateRef.current = animate;
    const el = itemRef.current;
    if (!el || typeof el.animate !== "function") return;
    if (reduceMotion || animate !== "step" || !isStepTarget) return;
    if (!isMount && !becameActive) return;
    runningRef.current?.cancel();
    const { keyframes, duration, easing } = PRESETS.reveal;
    runningRef.current = el.animate(keyframes, { duration, easing, fill: "none" });
  }, [animate, reduceMotion, isStepTarget]);

  return (
    <li
      ref={reduceMotion ? undefined : itemRef}
      aria-current={current ? "step" : undefined}
      className={`!my-0 min-w-0 space-y-study-1 rounded-control border-2 bg-surface-paper p-study-2 ${
        current ? "border-action" : "border-line"
      } ${reduceMotion ? "" : "transition-colors duration-step ease-flow"}`}
    >
      {current && <p className="text-caption font-semibold text-action">Línea actual</p>}
      <div className="flex items-center gap-study-2">
        <div
          role="group"
          aria-label={`Ecuación ${position}`}
          tabIndex={0}
          className="relative min-w-0 flex-1 overflow-x-auto text-text-primary"
        >
          {isHidden ? (
            <span className="font-mono text-base text-text-muted">?</span>
          ) : html !== null ? (
            <div dangerouslySetInnerHTML={{ __html: html }} />
          ) : (
            <code className="block overflow-x-auto font-mono text-small text-text-primary">{line.latex}</code>
          )}
        </div>
        {showNumber && (
          <span aria-hidden="true" className="shrink-0 font-mono text-caption text-text-muted">
            ({position})
          </span>
        )}
      </div>
      {!isHidden && (
        <p className={`break-words text-small ${current ? "text-text-primary" : "text-text-muted"}`}>
          {line.explanation}
        </p>
      )}
    </li>
  );
}

function maxCitedIndex(stimulus: EquationStepsStimulus, targetStep: number): number {
  if (targetStep < 0) return -1;
  return Math.max(
    -1,
    ...stimulus.steps
      .slice(0, targetStep + 1)
      .map(({ focus }) => stimulus.lines.findIndex((line) => line.id === focus)),
  );
}

export function EquationSteps({
  stimulus,
  step,
  reduceMotion,
  animate = "step",
  hidden,
}: EquationStepsProps) {
  const currMax = maxCitedIndex(stimulus, step);
  const prevMax = maxCitedIndex(stimulus, step - 1);
  const visible = stimulus.lines.slice(0, currMax + 1);
  const hiddenSet = new Set(hidden ?? []);
  const focus = stimulus.steps[step]?.focus;

  return (
    <ol className="!list-none space-y-study-2 !pl-0">
      {visible.map((line, index) => {
        const current = line.id === focus;
        const isStepTarget = index > prevMax || (currMax === prevMax && current);
        return (
          <Line
            key={line.id}
            line={line}
            position={index + 1}
            current={current}
            reduceMotion={reduceMotion}
            animate={animate}
            isStepTarget={isStepTarget}
            isHidden={hiddenSet.has(line.id)}
            showNumber={visible.length >= 2 && !line.latex.includes("\\tag")}
          />
        );
      })}
    </ol>
  );
}
