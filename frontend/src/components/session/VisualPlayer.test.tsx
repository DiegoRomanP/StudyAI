import { fireEvent, render, screen, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EquationStepsStimulus, ExplainerStimulus, FunctionPlotStimulus } from "../../api/adaptiveLearning";
import { StimulusCard } from "./LessonBlocks";

const mounted = vi.fn();

function Probe({ name, step, reduceMotion }: { name: string; step: number; reduceMotion: boolean }) {
  useEffect(() => mounted(name), [name]);
  return <p data-testid={name}>{`${step} ${reduceMotion}`}</p>;
}

vi.mock("./explainers/EquationSteps", () => ({
  EquationSteps: (props: { step: number; reduceMotion: boolean }) => <Probe name="equation" {...props} />,
}));
vi.mock("./explainers/FunctionPlot", () => ({
  FunctionPlot: (props: { step: number; reduceMotion: boolean }) => <Probe name="plot" {...props} />,
}));

const base = {
  objective_ids: ["a"],
  origin: "generated_example" as const,
  purpose: "Seguir el despeje.",
  steps: [
    { focus: "uno", caption: "Primero" },
    { focus: "dos", caption: "Después" },
  ],
  text_alternative: "Dos pasos en orden.",
};

const equation: EquationStepsStimulus = {
  ...base,
  id: "despeje",
  title: "Despeje",
  kind: "equation_steps",
  lines: [
    { id: "uno", latex: "x+1=2", explanation: "Inicio" },
    { id: "dos", latex: "x=1", explanation: "Fin" },
  ],
};

const plot: FunctionPlotStimulus = {
  ...base,
  id: "recta",
  title: "Recta",
  kind: "function_plot",
  expression: "a*x",
  parameter: "a",
  values: [1, 2],
  x_min: 0,
  x_max: 1,
  x_label: "x",
  y_label: "y",
  series: [[{ x: 0, y: 0 }], [{ x: 0, y: 0 }]],
};

const explainer: ExplainerStimulus = {
  ...base,
  id: "partes",
  title: "Partes",
  kind: "explainer",
  layout: "parts",
  nodes: [
    { id: "uno", label: "Raíz" },
    { id: "dos", label: "Hoja" },
  ],
  edges: [],
};

const button = (name: string) => screen.getByRole("button", { name });
const probe = (name = "equation") => screen.getByTestId(name).textContent;

afterEach(() => {
  vi.unstubAllGlobals();
  mounted.mockClear();
});

describe("VisualPlayer", () => {
  it("starts still on the first step and moves only on demand, staying inside the steps", () => {
    render(<StimulusCard stimulus={equation} />);

    expect(probe()).toBe("0 true");
    expect(screen.getByText("Paso 1 de 2: Primero")).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Seguir el despeje.")).toBeVisible();
    expect(screen.getByText("Dos pasos en orden.")).toBeVisible();
    expect(button("Paso anterior")).toHaveAttribute("aria-disabled", "true");
    expect(button("Paso siguiente")).toHaveClass("min-h-11", "min-w-11");

    fireEvent.click(button("Paso siguiente"));
    fireEvent.click(button("Paso siguiente"));

    expect(probe()).toBe("1 false");
    expect(button("Paso siguiente")).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText("Paso 2 de 2: Después")).toBeInTheDocument();
    expect(mounted).toHaveBeenCalledTimes(1);
  });

  it("moves with the arrow keys", () => {
    render(<StimulusCard stimulus={equation} />);
    const next = button("Paso siguiente");

    fireEvent.keyDown(next, { key: "ArrowRight" });
    fireEvent.keyDown(next, { key: "ArrowRight" });
    expect(screen.getByText("Paso 2 de 2: Después")).toBeInTheDocument();
    fireEvent.keyDown(next, { key: "ArrowLeft" });
    expect(screen.getByText("Paso 1 de 2: Primero")).toBeInTheDocument();
  });

  it("replays the current step every time, also after leaving and coming back", () => {
    const first = render(<StimulusCard stimulus={equation} />);
    fireEvent.click(button("Reproducir"));
    fireEvent.click(button("Reproducir"));

    expect(mounted).toHaveBeenCalledTimes(3);
    expect(probe()).toBe("0 false");
    first.unmount();
    mounted.mockClear();

    render(<StimulusCard stimulus={equation} />);
    fireEvent.click(button("Reproducir"));

    expect(mounted).toHaveBeenCalledTimes(2);
    expect(probe()).toBe("0 false");
  });

  it("offers steps without motion when the learner prefers reduced motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    render(<StimulusCard stimulus={plot} />);

    expect(screen.queryByRole("button", { name: "Reproducir" })).toBeNull();
    fireEvent.click(button("Paso siguiente"));
    expect(probe("plot")).toBe("1 true");
  });

  it("starts over when another visual takes its place", () => {
    const view = render(<StimulusCard stimulus={equation} />);
    fireEvent.click(button("Paso siguiente"));

    view.rerender(<StimulusCard stimulus={plot} />);

    expect(probe("plot")).toBe("0 true");
  });

  it("keeps two players independent and named after their visual", () => {
    render(
      <>
        <StimulusCard stimulus={equation} />
        <StimulusCard stimulus={explainer} />
      </>,
    );
    const diagram = screen.getByRole("figure", { name: "Visual por pasos: Partes" });

    fireEvent.click(within(diagram).getByRole("button", { name: "Paso siguiente" }));

    expect(within(diagram).getByText("Paso 2 de 2: Después")).toBeInTheDocument();
    expect(within(diagram).getByRole("img", { name: "Partes: Raíz; Hoja" })).toBeInTheDocument();
    expect(probe()).toBe("0 true");
    expect(screen.queryByRole("button", { name: "Anterior" })).toBeNull();
  });
});
