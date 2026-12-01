import { render, screen } from "@testing-library/react";
import { cloneElement, type ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";

import type { FunctionPlotStimulus } from "../../../api/adaptiveLearning";
import { FunctionPlot } from "./FunctionPlot";

vi.mock("recharts", async (importOriginal) => ({
  ...(await importOriginal<typeof import("recharts")>()),
  ResponsiveContainer: ({ children }: { children: ReactElement }) =>
    cloneElement(children, { width: 320, height: 240 }),
}));

const points = (a: number) => [0, 1, 2].map((x) => ({ x, y: a * x }));

const stimulus: FunctionPlotStimulus = {
  id: "plot",
  kind: "function_plot",
  title: "Pendiente",
  objective_ids: ["o1"],
  origin: "generated_example",
  purpose: "Ver el efecto de a",
  text_alternative: "Rectas",
  expression: "a*x",
  parameter: "a",
  values: [1, 2, 50],
  x_min: 0,
  x_max: 2,
  x_label: "tiempo",
  y_label: "distancia",
  series: [points(1), points(2), points(50)],
  steps: [
    { focus: "0", caption: "uno" },
    { focus: "1", caption: "dos" },
    { focus: "0", caption: "repaso" },
    { focus: "2", caption: "cincuenta" },
  ],
};

const draw = (step: number, reduceMotion = true, value = stimulus) => (
  <FunctionPlot stimulus={value} step={step} reduceMotion={reduceMotion} />
);
const curves = (container: HTMLElement) => [...container.querySelectorAll("path.recharts-line-curve")];
const ticks = (container: HTMLElement) =>
  [...container.querySelectorAll(".recharts-cartesian-axis-tick")].map((tick) => tick.textContent);
const legend = () => screen.queryAllByRole("listitem").map((item) => item.textContent);

describe("FunctionPlot", () => {
  it("reveals the cited series, highlights the current one by stroke and keeps the axes stable", () => {
    const { container, rerender } = render(draw(0));
    expect(legend()).toEqual(["a = 1 (actual)"]);
    expect(curves(container)).toHaveLength(1);
    const initialTicks = ticks(container);
    expect(initialTicks).toContain("100");
    expect(screen.getByText("Eje horizontal: tiempo")).toBeInTheDocument();
    expect(screen.getByText("Eje vertical: distancia")).toBeInTheDocument();

    rerender(draw(2));
    expect(legend()).toEqual(["a = 1 (actual)", "a = 2"]);
    const [previous, current] = curves(container);
    expect(previous).toHaveAttribute("stroke-width", "1.5");
    expect(previous).toHaveAttribute("stroke-dasharray", "2 4");
    expect(current).toHaveAttribute("stroke-width", "3.5");
    expect(current).not.toHaveAttribute("stroke-dasharray");

    rerender(draw(3));
    expect(curves(container)).toHaveLength(3);
    expect(ticks(container)).toEqual(initialTicks);
  });

  it("animates only when motion is allowed", () => {
    const still = render(draw(0));
    expect(curves(still.container)[0]).not.toHaveAttribute("stroke-dasharray");
    still.unmount();

    const moving = render(draw(0, false));
    expect(curves(moving.container)[0]).toHaveAttribute("stroke-dasharray");
  });

  it.each([
    ["no series", []],
    ["empty series", [[], [], []]],
    ["a constant", [[{ x: 1, y: 5 }]]],
    ["extreme values", [[{ x: 0, y: -1e308 }, { x: 2, y: 1e308 }]]],
    ["tiny values", [[{ x: 0, y: 1e-300 }, { x: 2, y: 2e-300 }]]],
  ])("survives %s", (_name, series) => {
    render(draw(3, true, { ...stimulus, series }));
    expect(legend()).toHaveLength(3);
    expect(screen.getByRole("img", { name: "Gráfica de distancia según tiempo" })).toBeInTheDocument();
  });
});
