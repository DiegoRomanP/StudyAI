import type { ExplainerStimulus } from "../../../api/adaptiveLearning";
import { textWidth } from "../../../lib/textWidth";

export { textWidth };

type Node = ExplainerStimulus["nodes"][number];
type Edge = ExplainerStimulus["edges"][number];
type Row = (Node | null)[];
type Column = -1 | 0 | 1;

export interface DiagramBox {
  node: Node;
  row: number;
  column: Column;
  x: number;
  y: number;
  width: number;
  height: number;
  lines: string[];
}

export const DIAGRAM = {
  width: 300,
  fontSize: 16,
  lineHeight: 20,
  padX: 6,
  padY: 10,
  icon: 18,
  iconGap: 4,
  rowGap: 28,
  spineX: 12,
} as const;

const FONT_SIZES = [16, 15, 14, 13] as const;
const MIN_WIDTH = 240;
const PAIR_MARGIN = 8;
const PAIR_GUTTER = 22;
const SINGLE_MARGIN = 24;
const TIMELINE_LEFT = 32;

function wordsOf(text: string): string[] {
  return text.trim().split(/\s+/).filter(Boolean);
}

export function wrapLabel(label: string, maxWidth: number, fontSize: number = DIAGRAM.fontSize): string[] {
  const words = wordsOf(label);
  if (words.length === 0) return [""];
  const lines: string[] = [];
  let line = "";
  for (const word of words) {
    const joined = line ? `${line} ${word}` : word;
    if (textWidth(joined, fontSize) <= maxWidth) {
      line = joined;
    } else {
      if (line) lines.push(line);
      line = word;
    }
  }
  if (line) lines.push(line);
  return lines;
}

function pairs(nodes: Node[]): Row[] {
  return Array.from({ length: Math.ceil(nodes.length / 2) }, (_, index) => nodes.slice(index * 2, index * 2 + 2));
}

function levels(nodes: Node[], edges: Edge[]): Node[][] {
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const targets = new Set(edges.filter((edge) => edge.from_id !== edge.to_id).map((edge) => edge.to_id));
  const depth = new Map<string, number>();
  const roots = nodes.filter((node) => !targets.has(node.id));
  for (const start of [roots, ...nodes.map((node) => [node])]) {
    const queue = start.filter((node) => !depth.has(node.id));
    queue.forEach((node) => depth.set(node.id, 0));
    for (let index = 0; index < queue.length; index += 1) {
      for (const edge of edges) {
        const child = edge.from_id === queue[index].id ? byId.get(edge.to_id) : undefined;
        if (child && !depth.has(child.id)) {
          depth.set(child.id, depth.get(queue[index].id)! + 1);
          queue.push(child);
        }
      }
    }
  }
  const result: Node[][] = [];
  for (const node of nodes) (result[depth.get(node.id)!] ??= []).push(node);
  return result;
}

function toRows(layout: ExplainerStimulus["layout"], nodes: Node[], edges: Edge[]): Row[] {
  switch (layout) {
    case "cycle": {
      const half = Math.ceil(nodes.length / 2);
      return Array.from({ length: half }, (_, row) => [nodes[half + (half - 1 - row)] ?? null, nodes[row]]);
    }
    case "compare":
      return pairs(nodes).map(([left, right]) => [left, right ?? null]);
    case "parts":
      return [[nodes[0]], ...pairs(nodes.slice(1))];
    case "hierarchy":
      return levels(nodes, edges).flatMap(pairs);
    default:
      return nodes.map((node) => [node]);
  }
}

function horizontal(layout: ExplainerStimulus["layout"], column: Column, svgWidth: number) {
  if (column !== 0) {
    const width = (svgWidth - PAIR_MARGIN * 2 - PAIR_GUTTER) / 2;
    return { x: column === -1 ? PAIR_MARGIN : svgWidth - PAIR_MARGIN - width, width };
  }
  const x = layout === "timeline" ? TIMELINE_LEFT : SINGLE_MARGIN;
  return { x, width: svgWidth - x - SINGLE_MARGIN };
}

function fitsRows(
  rows: Row[],
  layout: ExplainerStimulus["layout"],
  svgWidth: number,
  fontSize: number,
): boolean {
  return rows.every((slots) =>
    slots.every((node, slot) => {
      if (!node) return true;
      const column: Column = slots.length === 1 ? 0 : slot === 0 ? -1 : 1;
      const maxWidth = horizontal(layout, column, svgWidth).width - DIAGRAM.padX * 2;
      return wordsOf(node.label).every((word) => textWidth(word, fontSize) <= maxWidth);
    }),
  );
}

function resolveFit(
  layout: ExplainerStimulus["layout"],
  nodes: Node[],
  edges: Edge[],
  containerWidth: number,
) {
  const initialWidth =
    Number.isFinite(containerWidth) && containerWidth > 0 ? Math.max(MIN_WIDTH, Math.round(containerWidth)) : DIAGRAM.width;
  const baseRows = toRows(layout, nodes, edges);

  for (const fontSize of FONT_SIZES) {
    if (fitsRows(baseRows, layout, initialWidth, fontSize)) {
      return { rows: baseRows, svgWidth: initialWidth, fontSize };
    }
  }

  const hasTwoColumns = baseRows.some((slots) => slots.length > 1);
  const singleRows = hasTwoColumns
    ? (layout === "hierarchy" ? levels(nodes, edges).flat() : nodes).map((node) => [node] as Row)
    : baseRows;

  if (hasTwoColumns) {
    for (const fontSize of FONT_SIZES) {
      if (fitsRows(singleRows, layout, initialWidth, fontSize)) {
        return { rows: singleRows, svgWidth: initialWidth, fontSize };
      }
    }
  }

  const minFontSize = FONT_SIZES[FONT_SIZES.length - 1];
  const marginLeft = layout === "timeline" ? TIMELINE_LEFT : SINGLE_MARGIN;
  const maxWord = Math.max(0, ...nodes.flatMap((node) => wordsOf(node.label)).map((word) => textWidth(word, minFontSize)));
  const svgWidth = Math.max(initialWidth, Math.ceil(maxWord + marginLeft + SINGLE_MARGIN + DIAGRAM.padX * 2));
  return { rows: singleRows, svgWidth, fontSize: minFontSize };
}

function edgePath(from: DiagramBox, to: DiagramBox, svgWidth: number): string {
  const middle = (box: DiagramBox) => box.y + box.height / 2;
  const center = (box: DiagramBox) => box.x + box.width / 2;
  const distance = to.row - from.row;

  if (Math.abs(distance) === 1) {
    const down = distance > 0;
    return `M ${center(from)} ${from.y + (down ? from.height : 0)} L ${center(to)} ${to.y + (down ? 0 : to.height)}`;
  }
  if (distance === 0 && from !== to) {
    const rightward = to.x > from.x;
    return `M ${from.x + (rightward ? from.width : 0)} ${middle(from)} L ${to.x + (rightward ? 0 : to.width)} ${middle(to)}`;
  }
  if (from.column === to.column) {
    const left = from.column === -1;
    const side = (box: DiagramBox) => box.x + (left ? 0 : box.width);
    const outer = left ? 0 : svgWidth;
    const loop = from === to ? 10 : 0;
    const start = middle(from) - loop;
    const end = middle(to) + loop;
    return `M ${side(from)} ${start} C ${outer} ${start} ${outer} ${end} ${side(to)} ${end}`;
  }
  const gutter = svgWidth / 2;
  const anchor = (box: DiagramBox, other: DiagramBox) =>
    box.column === 0
      ? { x: gutter, y: box.y + (other.row > box.row ? box.height : 0) }
      : { x: box.x + (box.column === -1 ? box.width : 0), y: middle(box) };
  const start = anchor(from, to);
  const end = anchor(to, from);
  return `M ${start.x} ${start.y} C ${gutter} ${start.y} ${gutter} ${end.y} ${end.x} ${end.y}`;
}

export function layoutDiagram(
  { layout, nodes, edges }: Pick<ExplainerStimulus, "layout" | "nodes" | "edges">,
  containerWidth: number = DIAGRAM.width,
) {
  const { rows, svgWidth, fontSize } = resolveFit(layout, nodes, edges, containerWidth);
  const lineHeight = fontSize + 4;
  const boxes: DiagramBox[] = [];
  let top = 2;

  rows.forEach((slots, row) => {
    const placed = slots.flatMap((node, slot) => {
      if (!node) return [];
      const column: Column = slots.length === 1 ? 0 : slot === 0 ? -1 : 1;
      const { x, width } = horizontal(layout, column, svgWidth);
      const lines = wrapLabel(node.label, width - DIAGRAM.padX * 2, fontSize);
      const iconHeight = node.icon ? DIAGRAM.icon + DIAGRAM.iconGap : 0;
      const height = DIAGRAM.padY * 2 + iconHeight + lines.length * lineHeight;
      return [{ node, row, column, x, y: top, width, height, lines }];
    });
    if (placed.length === 0) return;
    const height = Math.max(...placed.map((box) => box.height));
    boxes.push(...placed.map((box) => ({ ...box, height })));
    top += height + DIAGRAM.rowGap;
  });

  const byId = new Map(boxes.map((box) => [box.node.id, box]));
  const links = edges.flatMap((edge) => {
    const from = byId.get(edge.from_id);
    const to = byId.get(edge.to_id);
    return from && to ? [{ ...edge, path: edgePath(from, to, svgWidth) }] : [];
  });
  return {
    width: svgWidth,
    height: boxes.length === 0 ? 0 : top - DIAGRAM.rowGap + 2,
    fontSize,
    lineHeight,
    boxes,
    edges: links,
  };
}
