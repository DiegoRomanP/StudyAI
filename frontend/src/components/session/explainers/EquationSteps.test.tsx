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

const draw = (
  step: number,
  reduceMotion = false,
  value = stimulus,
  animate?: "none" | "step",
  hidden?: string[],
) => (
  <EquationSteps
    stimulus={value}
    step={step}
    reduceMotion={reduceMotion}
    animate={animate}
    hidden={hidden}
  />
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

  it("renders untrusted LaTeX with KaTeX limits and falls back to readable monospace without .katex-error", () => {
    const renderToString = vi.spyOn(katex, "renderToString");
    const hostile = {
      ...stimulus,
      lines: [
        { id: "a", latex: "\\href{https://evil.test}{x} \\includegraphics{https://evil.test/a.png}", explanation: "1" },
        { id: "b", latex: "\\def\\f{\\f\\f}\\f", explanation: "2" },
        { id: "c", latex: "\\rule{9999em}{9999em}", explanation: "3" },
      ],
    };
    const { container } = render(draw(1, false, hostile));

    expect(renderToString).toHaveBeenCalledWith(
      hostile.lines[0].latex,
      expect.objectContaining({ trust: false, throwOnError: true, maxSize: 10, maxExpand: 200 }),
    );
    expect(container.querySelector("a, img, [href], [src]")).toBeNull();
    expect(container.querySelector(".katex-error")).toBeNull();
    expect(container.querySelector("code")?.textContent).toBe(hostile.lines[1].latex);
    expect(container.innerHTML).not.toContain("9999em;");
  });

  it("animates only newly revealed lines when motion is allowed and animate='step'", () => {
    const animate = vi.fn(() => ({ cancel: vi.fn() }) as unknown as Animation);
    HTMLElement.prototype.animate = animate;

    const still = render(draw(1, true));
    expect(animate).not.toHaveBeenCalled();
    expect(screen.getAllByRole("listitem")[0].className).not.toContain("transition");
    still.unmount();

    const staticMode = render(draw(0, false, stimulus, "none"));
    expect(animate).not.toHaveBeenCalled();
    staticMode.rerender(draw(0, false, stimulus, "step"));
    expect(animate).toHaveBeenCalledTimes(1);
    staticMode.rerender(draw(1, false, stimulus, "step"));
    expect(animate).toHaveBeenCalledTimes(3);
  });

  it("hides hidden lines completely and replaces them with '?'", () => {
    const renderToString = vi.spyOn(katex, "renderToString");
    const { container } = render(draw(2, true, stimulus, "none", ["c"]));

    expect(renderToString).toHaveBeenCalledTimes(2);
    expect(container.textContent).not.toContain("x = 3");
    expect(container.textContent).not.toContain("Dividimos");
    expect(screen.getByText("?")).toBeInTheDocument();
  });

  it("uses list-none and shows (n) numbering only when 2+ lines are visible without \\tag", () => {
    const tagged: EquationStepsStimulus = {
      ...stimulus,
      lines: [
        { id: "a", latex: "2x + 4 = 10", explanation: "Ecuación inicial" },
        { id: "b", latex: "x = 3 \\tag{*}", explanation: "Solución" },
      ],
      steps: [
        { focus: "a", caption: "Inicio" },
        { focus: "b", caption: "Fin" },
      ],
    };

    const { container, rerender } = render(draw(0, true, tagged, "none"));
    const list = container.querySelector("ol")!;
    expect(list.className).toContain("list-none");
    expect(list.textContent).not.toContain("(1)");

    rerender(draw(1, true, tagged, "none"));
    expect(list.textContent).toContain("(1)");
    expect(list.textContent).not.toContain("(2)");
  });
});
