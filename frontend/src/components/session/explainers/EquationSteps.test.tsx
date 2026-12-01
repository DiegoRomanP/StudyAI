import { render, screen } from "@testing-library/react";
import katex from "katex";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { EquationStepsStimulus } from "../../../api/adaptiveLearning";
import { EquationSteps } from "./EquationSteps";

const stimulus: EquationStepsStimulus = {
  id: "eq",
  kind: "equation_steps",
  title: "Despeje",
  objective_ids: ["o1"],
  origin: "generated_example",
  purpose: "Despejar x",
  text_alternative: "Despeje de x",
  lines: [
    { id: "a", latex: "2x + 4 = 10", explanation: "Ecuación inicial" },
    { id: "b", latex: "2x = 6", explanation: "Restamos 4" },
    { id: "c", latex: "x = 3", explanation: "<b>Dividimos</b>" },
  ],
  steps: [
    { focus: "a", caption: "Inicio" },
    { focus: "c", caption: "Salto" },
    { focus: "b", caption: "Repaso" },
  ],
};

const draw = (step: number, reduceMotion = false, value = stimulus) => (
  <EquationSteps stimulus={value} step={step} reduceMotion={reduceMotion} />
);

afterEach(() => {
  vi.restoreAllMocks();
  delete (HTMLElement.prototype as Partial<HTMLElement>).animate;
});

describe("EquationSteps", () => {
  it("reveals up to the furthest cited line, highlights the current one and never hides", () => {
    const { rerender } = render(draw(0));
    expect(screen.getAllByRole("listitem")).toHaveLength(1);

    rerender(draw(1));
    expect(screen.getAllByRole("listitem")).toHaveLength(3);

    rerender(draw(2));
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[1]).toHaveAttribute("aria-current", "step");
    expect(items[1]).toHaveTextContent("Línea actual");
    expect(screen.getAllByText("Línea actual")).toHaveLength(1);
    expect(screen.getByText("<b>Dividimos</b>")).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Ecuación 2" })).toHaveAttribute("tabindex", "0");
  });

  it("renders untrusted LaTeX with KaTeX limits and without links, images or HTML", () => {
    const katexRender = vi.spyOn(katex, "render");
    const hostile = {
      ...stimulus,
      lines: [
        { id: "a", latex: "\\href{https://evil.test}{x} \\includegraphics{https://evil.test/a.png}", explanation: "1" },
        { id: "b", latex: "\\def\\f{\\f\\f}\\f", explanation: "2" },
        { id: "c", latex: "\\rule{9999em}{9999em}", explanation: "3" },
      ],
    };
    const { container } = render(draw(1, false, hostile));

    expect(katexRender).toHaveBeenCalledWith(
      hostile.lines[0].latex,
      expect.any(HTMLElement),
      expect.objectContaining({ trust: false, throwOnError: false, maxSize: 10, maxExpand: 200 }),
    );
    expect(container.querySelector("a, img, [href], [src]")).toBeNull();
    expect(container.querySelector(".katex-error")).not.toBeNull();
    expect(container.innerHTML).not.toContain("9999em;");
  });

  it("animates a revealed line only when motion is allowed", () => {
    const animate = vi.fn(() => ({ cancel: vi.fn() }) as unknown as Animation);
    HTMLElement.prototype.animate = animate;

    const still = render(draw(1, true));
    expect(animate).not.toHaveBeenCalled();
    expect(screen.getAllByRole("listitem")[0].className).not.toContain("transition");
    still.unmount();

    render(draw(0));
    expect(animate).toHaveBeenCalledTimes(1);
  });
});
