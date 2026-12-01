import katex from "katex";
import "katex/dist/katex.min.css";
import { useLayoutEffect, useRef } from "react";

import type { EquationStepsStimulus } from "../../../api/adaptiveLearning";
import { useEnterAnimation } from "../../motion/useEnterAnimation";

const KATEX_OPTIONS = {
  displayMode: true,
  throwOnError: false,
  trust: false,
  maxSize: 10,
  maxExpand: 200,
  errorColor: "rgb(var(--color-state-error))",
};

interface EquationStepsProps {
  stimulus: EquationStepsStimulus;
  step: number;
  reduceMotion: boolean;
}

interface LineProps {
  line: EquationStepsStimulus["lines"][number];
  position: number;
  current: boolean;
  reduceMotion: boolean;
}

function Line({ line, position, current, reduceMotion }: LineProps) {
  const itemRef = useRef<HTMLLIElement>(null);
  const mathRef = useRef<HTMLDivElement>(null);
  useEnterAnimation(itemRef, "reveal");

  useLayoutEffect(() => {
    if (mathRef.current) katex.render(line.latex, mathRef.current, KATEX_OPTIONS);
  }, [line.latex]);

  return (
    <li
      ref={reduceMotion ? undefined : itemRef}
      aria-current={current ? "step" : undefined}
      className={`min-w-0 space-y-study-1 rounded-control border-2 bg-surface-paper p-study-2 ${
        current ? "border-action" : "border-line"
      } ${reduceMotion ? "" : "transition-colors duration-step ease-flow"}`}
    >
      {current && <p className="text-caption font-semibold text-action">Línea actual</p>}
      <div
        ref={mathRef}
        role="group"
        aria-label={`Ecuación ${position}`}
        tabIndex={0}
        className="relative overflow-x-auto text-text-primary"
      />
      <p className={`break-words text-small ${current ? "text-text-primary" : "text-text-muted"}`}>
        {line.explanation}
      </p>
    </li>
  );
}

export function EquationSteps({ stimulus, step, reduceMotion }: EquationStepsProps) {
  const cited = stimulus.steps
    .slice(0, step + 1)
    .map(({ focus }) => stimulus.lines.findIndex((line) => line.id === focus));
  const visible = stimulus.lines.slice(0, Math.max(-1, ...cited) + 1);

  return (
    <ol className="space-y-study-2">
      {visible.map((line, index) => (
        <Line
          key={line.id}
          line={line}
          position={index + 1}
          current={line.id === stimulus.steps[step]?.focus}
          reduceMotion={reduceMotion}
        />
      ))}
    </ol>
  );
}
