import { describe, expect, it } from "vitest";

import type { ExplainerLayout, ExplainerStimulus } from "../../../api/adaptiveLearning";
import { DIAGRAM, layoutDiagram, textWidth, wrapLabel } from "./diagramLayout";

const LAYOUTS: ExplainerLayout[] = ["process", "cycle", "parts", "compare", "timeline", "hierarchy"];
const LABELS = [
  "W".repeat(60),
  "Fotosíntesis de las plantas verdes en presencia de luz solar",
  "Electroencefalografistamente".repeat(2),
  "Sol",
];

function graph(count: number, edgeCount: number) {
  const nodes = Array.from({ length: count }, (_, index) => ({
    id: `n${index}`,
    label: LABELS[index % LABELS.length],
    icon: index % 2 ? ("sun" as const) : null,
  }));
  const all = nodes.flatMap((from) => nodes.map((to) => ({ from_id: from.id, to_id: to.id, label: "causa" })));
  const ring = nodes.map((node, index) => ({ from_id: node.id, to_id: nodes[(index + 1) % count].id, label: "sigue" }));
  const edges = [...ring, ...all.reverse()].slice(0, edgeCount) as ExplainerStimulus["edges"];
  return { nodes, edges };
}

describe("wrapLabel", () => {
  it("wraps at whitespace within maxWidth and never splits a single word", () => {
    const multi = "Fotosíntesis de las plantas verdes en presencia de luz solar";
    const wrapped = wrapLabel(multi, 130);
    expect(wrapped.join(" ")).toBe(multi);
    expect(Math.max(...wrapped.map((line) => textWidth(line)))).toBeLessThanOrEqual(130);

    for (const singleWord of ["W".repeat(60), "Electroencefalografistamente".repeat(2), "Sol"]) {
      expect(wrapLabel(singleWord, 110)).toEqual([singleWord]);
    }
  });
});

describe.each(LAYOUTS)("layoutDiagram %s", (layout) => {
  it("places 2 to 8 nodes inside the drawing without overlaps, with 0 to 10 relations", () => {
    for (let count = 2; count <= 8; count += 1) {
      for (let edgeCount = 0; edgeCount <= 10; edgeCount += 1) {
        const input = graph(count, edgeCount);
        const { width, height, fontSize, lineHeight, boxes, edges } = layoutDiagram({ layout, ...input });

        expect(fontSize).toBeGreaterThanOrEqual(13);
        expect(fontSize).toBeLessThanOrEqual(16);
        expect(boxes.map((box) => box.node.id).sort()).toEqual(input.nodes.map((node) => node.id));
        expect(edges).toHaveLength(input.edges.length);
        for (const box of boxes) {
          expect(box.x).toBeGreaterThanOrEqual(0);
          expect(box.y).toBeGreaterThanOrEqual(0);
          expect(box.x + box.width).toBeLessThanOrEqual(width);
          expect(box.y + box.height).toBeLessThanOrEqual(height);
          expect(Math.max(...box.lines.map((line) => textWidth(line, fontSize)))).toBeLessThanOrEqual(
            box.width - DIAGRAM.padX * 2,
          );
          expect(box.height).toBeGreaterThanOrEqual(box.lines.length * lineHeight + DIAGRAM.padY * 2);
        }
        boxes.forEach((a, index) =>
          boxes.slice(index + 1).forEach((b) => {
            const apart =
              a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
            expect(apart).toBe(true);
          }),
        );
        for (const edge of edges) {
          const numbers = edge.path.match(/-?[\d.]+/g)!.map(Number);
          numbers.forEach((value, index) => {
            expect(value).toBeGreaterThanOrEqual(0);
            expect(value).toBeLessThanOrEqual(index % 2 ? height : width);
          });
        }
      }
    }
  });
});

describe("layoutDiagram responsive sizing", () => {
  it("shrinks font down to 13px before collapsing two columns to one at 320px", () => {
    const word14 = "Comunicación";
    const mild = layoutDiagram(
      {
        layout: "compare",
        nodes: [
          { id: "a", label: word14 },
          { id: "b", label: "Respuesta" },
        ],
        edges: [],
      },
      260,
    );
    expect(mild.fontSize).toBeGreaterThanOrEqual(13);
    expect(mild.width).toBe(260);

    const longWord = "Desoxirribonucleico";
    const collapsed = layoutDiagram(
      {
        layout: "compare",
        nodes: [
          { id: "a", label: longWord },
          { id: "b", label: "ARN" },
        ],
        edges: [],
      },
      320,
    );
    expect(collapsed.width).toBe(320);
    expect(collapsed.fontSize).toBeGreaterThanOrEqual(13);
    expect(new Set(collapsed.boxes.map((box) => box.x)).size).toBe(1);
    expect(collapsed.boxes[0].lines).toEqual([longWord]);
  });

  it("widens the svg when a single word still exceeds single-column width at 13px", () => {
    const huge = "Electroencefalografistamente".repeat(2);
    const wide = layoutDiagram(
      {
        layout: "process",
        nodes: [{ id: "a", label: huge }],
        edges: [],
      },
      320,
    );
    expect(wide.fontSize).toBe(13);
    expect(wide.width).toBeGreaterThan(320);
    expect(wide.boxes[0].lines).toEqual([huge]);
  });
});

describe("layoutDiagram arrangement", () => {
  const nodes = ["a", "b", "c", "d"].map((id) => ({ id, label: id }));
  const link = (from_id: string, to_id: string) => ({ from_id, to_id, label: "x" });
  const place = (layout: ExplainerLayout, edges: ExplainerStimulus["edges"] = []) =>
    Object.fromEntries(layoutDiagram({ layout, nodes, edges }).boxes.map((box) => [box.node.id, box]));

  it("puts each hierarchy child below its parent", () => {
    const boxes = place("hierarchy", [link("c", "a"), link("c", "b"), link("a", "d")]);

    expect(boxes.c.y).toBeLessThan(boxes.a.y);
    expect(boxes.a.y).toBe(boxes.b.y);
    expect(boxes.d.y).toBeGreaterThan(boxes.a.y);
  });

  it("finishes a hierarchy made only of cycles", () => {
    const boxes = place("hierarchy", [link("a", "b"), link("b", "a"), link("c", "d"), link("d", "c"), link("a", "a")]);

    expect(Object.keys(boxes)).toHaveLength(4);
    expect(boxes.a.y).toBeLessThan(boxes.b.y);
  });

  it("closes a cycle clockwise: down the right column and back up the left one", () => {
    const boxes = place("cycle");

    expect(boxes.b.x).toBe(boxes.a.x);
    expect(boxes.b.y).toBeGreaterThan(boxes.a.y);
    expect(boxes.c.x).toBeLessThan(boxes.b.x);
    expect(boxes.c.y).toBe(boxes.b.y);
    expect(boxes.d.y).toBe(boxes.a.y);
  });

  it("puts the whole above its parts, compared items side by side and timelines in one column", () => {
    const parts = place("parts");
    const compare = place("compare");
    const timeline = place("timeline");

    expect(parts.a.width).toBeGreaterThan(parts.b.width);
    expect(parts.b.y).toBeGreaterThan(parts.a.y);
    expect(compare.a.y).toBe(compare.b.y);
    expect(new Set(Object.values(timeline).map((box) => box.x)).size).toBe(1);
    expect(timeline.a.x).toBeGreaterThan(DIAGRAM.spineX);
  });
});
