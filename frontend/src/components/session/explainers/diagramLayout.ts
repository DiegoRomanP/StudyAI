import type { ExplainerStimulus } from "../../../api/adaptiveLearning";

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

const { width: WIDTH } = DIAGRAM;
const PAIR_MARGIN = 8;
const PAIR_GUTTER = 22;
const SINGLE_MARGIN = 24;
const TIMELINE_LEFT = 32;

export function textWidth(text: string): number {
  let em = 0;
  for (const char of text) {
    if (/[ .,:;'!|()ijlI[\]]/.test(char)) em += 0.36;
    else if (/[mwMW@%—]/.test(char)) em += 1;
    else if (char.codePointAt(0)! >= 0x2e80) em += 1.25;
    else if (/[\p{Lu}\d]/u.test(char)) em += 0.74;
    else em += 0.62;
  }
  return em * DIAGRAM.fontSize;
}

export function wrapLabel(label: string, maxWidth: number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of label.trim().split(/\s+/)) {
    const joined = line ? `${line} ${word}` : word;
    if (textWidth(joined) <= maxWidth) {
      line = joined;
      continue;
    }
    if (line) lines.push(line);
    line = "";
    for (const char of word) {
      if (line && textWidth(line + char) > maxWidth) {
        lines.push(line);
        line = "";
      }
      line += char;
    }
  }
  return [...lines, line];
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

function horizontal(layout: ExplainerStimulus["layout"], column: Column) {
  if (column !== 0) {
    const width = (WIDTH - PAIR_MARGIN * 2 - PAIR_GUTTER) / 2;
    return { x: column === -1 ? PAIR_MARGIN : WIDTH - PAIR_MARGIN - width, width };
  }
  const x = layout === "timeline" ? TIMELINE_LEFT : SINGLE_MARGIN;
  return { x, width: WIDTH - x - SINGLE_MARGIN };
}

function edgePath(from: DiagramBox, to: DiagramBox): string {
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
    const outer = left ? 0 : WIDTH;
    const loop = from === to ? 10 : 0;
    const start = middle(from) - loop;
    const end = middle(to) + loop;
    return `M ${side(from)} ${start} C ${outer} ${start} ${outer} ${end} ${side(to)} ${end}`;
  }
  const gutter = WIDTH / 2;
  const anchor = (box: DiagramBox, other: DiagramBox) =>
    box.column === 0
      ? { x: gutter, y: box.y + (other.row > box.row ? box.height : 0) }
      : { x: box.x + (box.column === -1 ? box.width : 0), y: middle(box) };
  const start = anchor(from, to);
  const end = anchor(to, from);
  return `M ${start.x} ${start.y} C ${gutter} ${start.y} ${gutter} ${end.y} ${end.x} ${end.y}`;
}

export function layoutDiagram({ layout, nodes, edges }: Pick<ExplainerStimulus, "layout" | "nodes" | "edges">) {
  const boxes: DiagramBox[] = [];
  let top = 2;
  toRows(layout, nodes, edges).forEach((slots, row) => {
    const placed = slots.flatMap((node, slot) => {
      if (!node) return [];
      const column: Column = slots.length === 1 ? 0 : slot === 0 ? -1 : 1;
      const { x, width } = horizontal(layout, column);
      const lines = wrapLabel(node.label, width - DIAGRAM.padX * 2);
      const iconHeight = node.icon ? DIAGRAM.icon + DIAGRAM.iconGap : 0;
      const height = DIAGRAM.padY * 2 + iconHeight + lines.length * DIAGRAM.lineHeight;
      return [{ node, row, column, x, y: top, width, height, lines }];
    });
    const height = Math.max(...placed.map((box) => box.height));
    boxes.push(...placed.map((box) => ({ ...box, height })));
    top += height + DIAGRAM.rowGap;
  });

  const byId = new Map(boxes.map((box) => [box.node.id, box]));
  const links = edges.flatMap((edge) => {
    const from = byId.get(edge.from_id);
    const to = byId.get(edge.to_id);
    return from && to ? [{ ...edge, path: edgePath(from, to) }] : [];
  });
  return { width: WIDTH, height: top - DIAGRAM.rowGap + 2, boxes, edges: links };
}
