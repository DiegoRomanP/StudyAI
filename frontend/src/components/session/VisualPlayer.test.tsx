import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { SvgStimulus } from "../../api/adaptiveLearning";
import { SvgFigure } from "./LessonBlocks";

const visual: SvgStimulus = {
  id: "visual",
  kind: "svg",
  title: "Ciclo",
  objective_ids: ["a"],
  origin: "generated_example",
  svg:
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 240'><g id='uno'><circle r='5'>" +
    "<animate attributeName='r' from='5' to='9' dur='1s'/></circle></g><g id='dos'><rect width='9' height='9'/></g></svg>",
  text_alternative: "Dos etapas en orden.",
  steps: [
    { group_id: "uno", caption: "Primero" },
    { group_id: "dos", caption: "Después" },
  ],
};

function frame(): string {
  const src = screen.getByRole("img").getAttribute("src") ?? "";
  expect(src.startsWith("data:image/svg+xml;base64,")).toBe(true);
  return atob(src.split(",")[1]);
}

function reducedMotion(matches: boolean) {
  vi.stubGlobal("matchMedia", () => ({ matches }));
}

afterEach(() => vi.unstubAllGlobals());

describe("VisualPlayer", () => {
  it("starts still on the first step and reveals later steps on demand", () => {
    const { container } = render(<SvgFigure stimulus={visual} />);

    expect(container.querySelector("svg")).toBeNull();
    expect(frame()).toContain('id="dos" display="none"');
    expect(frame()).not.toContain("<animate");
    expect(screen.getByText("Paso 1 de 2: Primero")).toHaveAttribute("aria-live", "polite");

    fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));

    expect(frame()).not.toContain('display="none"');
    expect(screen.getByRole("button", { name: "Siguiente" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByText("Paso 2 de 2: Después")).toBeInTheDocument();
  });

  it("animates only when asked and builds a new image on every replay", () => {
    render(<SvgFigure stimulus={visual} />);

    fireEvent.click(screen.getByRole("button", { name: "Reproducir" }));
    const first = frame();
    fireEvent.click(screen.getByRole("button", { name: "Reproducir" }));

    expect(first).toContain("<animate");
    expect(frame()).not.toBe(first);
  });

  it("moves with the arrow keys and stays inside the steps", () => {
    render(<SvgFigure stimulus={visual} />);
    const next = screen.getByRole("button", { name: "Siguiente" });

    fireEvent.keyDown(next, { key: "ArrowRight" });
    fireEvent.keyDown(next, { key: "ArrowRight" });
    expect(screen.getByText("Paso 2 de 2: Después")).toBeInTheDocument();
    fireEvent.keyDown(next, { key: "ArrowLeft" });
    expect(screen.getByText("Paso 1 de 2: Primero")).toBeInTheDocument();
  });

  it("offers steps without motion when the learner prefers reduced motion", () => {
    reducedMotion(true);
    render(<SvgFigure stimulus={visual} />);

    expect(screen.queryByRole("button", { name: "Reproducir" })).toBeNull();
    expect(frame()).not.toContain("<animate");
  });

  it("keeps a drawing without steps as a plain image", () => {
    render(<SvgFigure stimulus={{ ...visual, steps: [] }} />);

    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("img")).toHaveAttribute("alt", "Dos etapas en orden.");
  });
});
