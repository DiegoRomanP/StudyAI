import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EquationStepsStimulus, ExplainerStimulus, FunctionPlotStimulus } from "../../api/adaptiveLearning";
import { StimulusCard } from "./LessonBlocks";

const mounted = vi.fn();

function Probe({
  name,
  step,
  reduceMotion,
  animate,
  hidden,
}: {
  name: string;
  step: number;
  reduceMotion: boolean;
  animate?: "none" | "step";
  hidden?: string[];
}) {
  useEffect(() => mounted(name), [name]);
  return (
    <div>
      <p data-testid={name}>{`${step} ${reduceMotion} ${animate ?? ""} ${hidden?.join(",") ?? ""}`.trim()}</p>
      <div
        data-testid={`${name}-scroll`}
        role="group"
        aria-label={`Ecuación ${step + 1}`}
        tabIndex={0}
        className="overflow-x-auto"
      >
        x+1=2
      </div>
    </div>
  );
}

vi.mock("./explainers/EquationSteps", () => ({
  EquationSteps: (props: { step: number; reduceMotion: boolean; animate?: "none" | "step"; hidden?: string[] }) => (
    <Probe name="equation" {...props} />
  ),
}));
vi.mock("./explainers/FunctionPlot", () => ({
  FunctionPlot: (props: { step: number; reduceMotion: boolean; animate?: "none" | "step"; hidden?: string[] }) => (
    <Probe name="plot" {...props} />
  ),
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

const equationThree: EquationStepsStimulus = {
  ...equation,
  id: "despeje-3",
  steps: [
    { focus: "uno", caption: "Primero" },
    { focus: "dos", caption: "Segundo" },
    { focus: "tres", caption: "Tercero" },
  ],
  lines: [
    { id: "uno", latex: "2x+1=3", explanation: "Inicio" },
    { id: "dos", latex: "2x=2", explanation: "Resta" },
    { id: "tres", latex: "x=1", explanation: "Fin" },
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
  vi.useRealTimers();
  vi.unstubAllGlobals();
  mounted.mockClear();
});

describe("VisualPlayer", () => {
  it("starts still on the first step and moves only on demand, staying inside the steps", () => {
    render(<StimulusCard stimulus={equation} />);

    const figure = screen.getByRole("figure", { name: "Visual por pasos: Despeje" });
    expect(figure).toHaveAttribute("tabindex", "0");
    expect(figure).toHaveAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight Home End 1 2 3 4 5 6");
    expect(probe()).toBe("0 false none");
    expect(screen.getByText("Paso 1 de 2: Primero")).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Seguir el despeje.")).toBeVisible();
    expect(screen.getByText("Dos pasos en orden.")).toBeVisible();
    expect(screen.getByText("← → para cambiar de paso")).toBeVisible();
    expect(button("Paso anterior")).toHaveAttribute("aria-disabled", "true");
    expect(button("Paso siguiente")).toHaveClass("min-h-11", "min-w-11");

    fireEvent.click(button("Paso siguiente"));
    fireEvent.click(button("Paso siguiente"));

    expect(probe()).toBe("1 false step");
    expect(button("Paso siguiente")).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText("Paso 2 de 2: Después")).toBeInTheDocument();
    expect(mounted).toHaveBeenCalledTimes(1);
  });

  it("moves with arrow keys, Home, End, and number keys while respecting modifiers and scrollable math", () => {
    render(<StimulusCard stimulus={equationThree} />);
    const next = button("Paso siguiente");
    const scroller = screen.getByTestId("equation-scroll");

    fireEvent.keyDown(next, { key: "ArrowRight", altKey: true });
    fireEvent.keyDown(next, { key: "ArrowRight", ctrlKey: true });
    fireEvent.keyDown(next, { key: "ArrowRight", metaKey: true });
    fireEvent.keyDown(next, { key: "ArrowRight", shiftKey: true });
    expect(screen.getByText("Paso 1 de 3: Primero")).toBeInTheDocument();

    Object.defineProperty(scroller, "scrollWidth", { configurable: true, value: 400 });
    Object.defineProperty(scroller, "clientWidth", { configurable: true, value: 200 });
    fireEvent.keyDown(scroller, { key: "ArrowRight" });
    expect(screen.getByText("Paso 1 de 3: Primero")).toBeInTheDocument();

    Object.defineProperty(scroller, "scrollWidth", { configurable: true, value: 200 });
    fireEvent.keyDown(scroller, { key: "ArrowRight" });
    expect(screen.getByText("Paso 2 de 3: Segundo")).toBeInTheDocument();

    fireEvent.keyDown(next, { key: "End" });
    expect(screen.getByText("Paso 3 de 3: Tercero")).toBeInTheDocument();
    fireEvent.keyDown(next, { key: "Home" });
    expect(screen.getByText("Paso 1 de 3: Primero")).toBeInTheDocument();

    fireEvent.keyDown(next, { key: "2" });
    expect(screen.getByText("Paso 2 de 3: Segundo")).toBeInTheDocument();
    fireEvent.keyDown(next, { key: "6" });
    expect(screen.getByText("Paso 2 de 3: Segundo")).toBeInTheDocument();
    fireEvent.keyDown(next, { key: "ArrowLeft" });
    expect(screen.getByText("Paso 1 de 3: Primero")).toBeInTheDocument();
  });

  it("replays only the current step on Animar paso without remounting", () => {
    vi.useFakeTimers();
    const first = render(<StimulusCard stimulus={equation} />);

    fireEvent.click(button("Animar paso"));
    expect(probe()).toBe("0 false step");
    expect(mounted).toHaveBeenCalledTimes(1);

    fireEvent.click(button("Animar paso"));
    expect(probe()).toBe("0 false none");
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(probe()).toBe("0 false step");
    expect(mounted).toHaveBeenCalledTimes(1);

    first.unmount();
    mounted.mockClear();

    render(<StimulusCard stimulus={equation} />);
    fireEvent.click(button("Animar paso"));
    expect(mounted).toHaveBeenCalledTimes(1);
    expect(probe()).toBe("0 false step");
  });

  it("plays through all steps with Animar todo and Pausa, stopping at the end or on manual action", () => {
    vi.useFakeTimers();
    render(<StimulusCard stimulus={equationThree} />);

    fireEvent.click(button("Animar todo"));
    expect(probe()).toBe("0 false step");
    expect(button("Pausa")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(probe()).toBe("1 false step");
    expect(button("Pausa")).toBeInTheDocument();

    fireEvent.click(button("Pausa"));
    expect(button("Animar todo")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(probe()).toBe("1 false step");

    fireEvent.click(button("Animar todo"));
    expect(button("Pausa")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(probe()).toBe("2 false step");
    expect(button("Animar todo")).toBeInTheDocument();

    fireEvent.click(button("Animar todo"));
    expect(probe()).toBe("0 false step");
    expect(button("Pausa")).toBeInTheDocument();

    fireEvent.click(button("Ir al paso 2"));
    expect(probe()).toBe("1 false step");
    expect(button("Animar todo")).toBeInTheDocument();
    expect(mounted).toHaveBeenCalledTimes(1);
  });

  it("jumps to steps with clickable progress dots that meet 44px touch targets", () => {
    render(<StimulusCard stimulus={equationThree} />);

    const dot1 = button("Ir al paso 1");
    const dot2 = button("Ir al paso 2");
    const dot3 = button("Ir al paso 3");

    expect(dot1).toHaveAttribute("aria-current", "step");
    expect(dot2).not.toHaveAttribute("aria-current");
    expect(dot2).toHaveClass("min-h-11", "min-w-11");

    fireEvent.click(dot3);
    expect(probe()).toBe("2 false step");
    expect(dot3).toHaveAttribute("aria-current", "step");
    expect(dot1).not.toHaveAttribute("aria-current");
  });

  it("navigates on horizontal swipe gestures", async () => {
    const pointer = (type: string, target: Element | Window, x: number, y: number) => {
      const event = new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0 });
      Object.defineProperties(event, {
        pageX: { value: x },
        pageY: { value: y },
        isPrimary: { value: true },
        pointerType: { value: "touch" },
      });
      fireEvent(target, event);
    };

    render(<StimulusCard stimulus={equation} />);
    const swipeSurface = screen.getByTestId("equation").parentElement!.parentElement!;
    expect(swipeSurface).toHaveClass("touch-pan-y");

    pointer("pointerdown", swipeSurface, 200, 100);
    pointer("pointermove", window, 120, 105);
    pointer("pointerup", window, 120, 105);
    await waitFor(() => expect(probe()).toBe("1 false step"));

    pointer("pointerdown", swipeSurface, 100, 100);
    pointer("pointermove", window, 180, 102);
    pointer("pointerup", window, 180, 102);
    await waitFor(() => expect(probe()).toBe("0 false step"));
  });

  it("offers steps without motion when the learner prefers reduced motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    render(<StimulusCard stimulus={plot} />);

    expect(screen.queryByRole("button", { name: "Animar paso" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Animar todo" })).toBeNull();
    fireEvent.click(button("Paso siguiente"));
    expect(probe("plot")).toBe("1 true none");
  });

  it("renders static schema mode without caption, controls, hints, or text alternative", () => {
    render(<StimulusCard stimulus={equationThree} mode="schema" hidden={["tres"]} />);

    expect(probe()).toBe("2 true none tres");
    expect(screen.getByRole("figure", { name: "Esquema: Despeje" })).not.toHaveAttribute("tabindex");
    expect(screen.getByText("Seguir el despeje.")).toBeVisible();
    expect(screen.queryByText(/Paso \d+ de/)).toBeNull();
    expect(screen.queryByText("Dos pasos en orden.")).toBeNull();
    expect(screen.queryByText("← → para cambiar de paso")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("starts over when another visual takes its place", () => {
    const view = render(<StimulusCard stimulus={equation} />);
    fireEvent.click(button("Paso siguiente"));

    view.rerender(<StimulusCard stimulus={plot} />);

    expect(probe("plot")).toBe("0 false none");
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
    expect(probe()).toBe("0 false none");
    expect(screen.queryByRole("button", { name: "Anterior" })).toBeNull();
  });
});
