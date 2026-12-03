import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ExplainerIcon, ExplainerStimulus } from "../../../api/adaptiveLearning";
import { DiagramExplainer } from "./DiagramExplainer";

const stimulus: ExplainerStimulus = {
  id: "ciclo",
  kind: "explainer",
  title: "Ciclo del agua",
  objective_ids: ["a"],
  origin: "generated_example",
  purpose: "Ver el orden.",
  layout: "process",
  nodes: [
    { id: "sol", label: "Sol", icon: "sun" },
    { id: "vapor", label: "<img src=x onerror=alert(1)>" },
    { id: "nube", label: "Nube", icon: "constructor" as ExplainerIcon },
  ],
  edges: [
    { from_id: "sol", to_id: "vapor", label: "evapora" },
    { from_id: "vapor", to_id: "nube", label: "condensa" },
  ],
  steps: [
    { focus: "vapor", caption: "Sube" },
    { focus: "nube", caption: "Condensa" },
    { focus: "vapor", caption: "Repaso" },
  ],
  text_alternative: "Del sol a la nube.",
};

function draw(step: number, reduceMotion = false, animate?: "none" | "step", hidden?: string[]) {
  const view = render(
    <DiagramExplainer
      stimulus={stimulus}
      step={step}
      reduceMotion={reduceMotion}
      animate={animate}
      hidden={hidden}
    />,
  );
  const node = (id: string) => view.container.querySelector<SVGGElement>(`[data-node="${id}"]`);
  return { ...view, node };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("DiagramExplainer", () => {
  it("shows uncited nodes from the start and reveals the rest without hiding what was seen", () => {
    const { node, rerender, container } = draw(0);

    expect(node("sol")).not.toBeNull();
    expect(node("vapor")).toHaveAttribute("data-current", "true");
    expect(node("nube")).toBeNull();
    expect(container.querySelectorAll("[data-edge]")).toHaveLength(1);
    expect(screen.queryByText(/condensa/)).toBeNull();

    rerender(<DiagramExplainer stimulus={stimulus} step={2} reduceMotion={false} />);

    expect(node("nube")).not.toBeNull();
    expect(node("nube")).not.toHaveAttribute("data-current");
    expect(container.querySelectorAll("[data-edge]")).toHaveLength(2);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("marks the current node with weight and a thicker outline, not only colour", () => {
    const { node } = draw(0);

    expect(node("vapor")?.querySelector("rect[stroke-width='4']")).not.toBeNull();
    expect(node("vapor")?.querySelector("text")).toHaveClass("font-bold");
    expect(node("sol")?.querySelector("rect[stroke-width='4']")).toBeNull();
    expect(node("sol")?.querySelector("text")).not.toHaveClass("font-bold");
  });

  it("renders AI text only as text nodes and falls back on an unknown icon", () => {
    const { container, node } = draw(1);

    expect(container.querySelector("img")).toBeNull();
    expect(node("vapor")?.querySelector("text")?.textContent).toContain("onerror=alert(1)>");
    expect(node("sol")?.querySelector("svg.lucide-sun")).not.toBeNull();
    expect(node("nube")?.querySelector("svg.lucide-circle")).not.toBeNull();
  });

  it("animates only what the step brings, and nothing with reduced motion or animate='none'", () => {
    const moving = draw(1);
    expect(moving.node("nube")?.style.opacity).toBe("0");
    expect(moving.node("sol")?.style.opacity).not.toBe("0");
    moving.unmount();

    const staticStep = draw(1, false, "none");
    expect(staticStep.container.querySelector('[style*="opacity: 0"]')).toBeNull();
    staticStep.unmount();

    const still = draw(1, true);
    expect(still.container.querySelector('[style*="opacity: 0"]')).toBeNull();
    still.unmount();

    const replay = draw(0, false, "none");
    expect(replay.node("vapor")?.style.opacity).not.toBe("0");
    const solBefore = replay.node("sol");
    replay.rerender(<DiagramExplainer stimulus={stimulus} step={0} reduceMotion={false} animate="step" />);
    expect(replay.node("vapor")?.style.opacity).toBe("0");
    expect(replay.node("sol")).toBe(solBefore);
  });

  it("hides hidden node labels and icons everywhere in the DOM", () => {
    const { container, node } = draw(2, true, "none", ["sol", "vapor"]);
    const svg = container.querySelector("svg[role='img']")!;

    expect(node("sol")?.querySelector("text")?.textContent).toBe("?");
    expect(node("sol")?.querySelector("svg")).toBeNull();
    expect(node("vapor")?.querySelector("text")?.textContent).toBe("?");
    expect(svg.getAttribute("aria-label")).not.toContain("Sol");
    expect(svg.getAttribute("aria-label")).not.toContain("onerror");
    expect(container.textContent).not.toContain("Sol");
    expect(container.textContent).not.toContain("onerror=alert(1)");
    expect(screen.getAllByRole("listitem")[0].textContent).toBe("? — evapora → ?");
  });

  it("adapts viewBox width to the measured container without max-w-xs", () => {
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
      width: 360,
      height: 200,
      top: 0,
      left: 0,
      right: 360,
      bottom: 200,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });
    const { container } = draw(1, true, "none");
    const svg = container.querySelector("svg[role='img']")!;

    expect(svg.getAttribute("class")).not.toContain("max-w-xs");
    expect(svg.getAttribute("viewBox")).toMatch(/^0 0 360 /);
    expect(svg.parentElement?.className).toContain("overflow-x-auto");
  });
});
