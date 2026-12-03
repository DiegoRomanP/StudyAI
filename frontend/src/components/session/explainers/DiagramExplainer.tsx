import {
  Activity, Atom, BookOpen, Brain, Calculator, Calendar, Check, Circle, CircleAlert, Clock, Cloud, Cog, Cpu,
  Database, Dna, Droplet, Factory, FileText, Flag, Flame, FlaskConical, Globe, HeartPulse, Landmark, Leaf,
  Lightbulb, Link, MapPin, Microscope, RefreshCw, Scale, Search, Shield, Sun, Target, Users, Zap, type LucideIcon,
} from "lucide-react";
import * as m from "motion/react-m";
import { useId, useLayoutEffect, useRef, useState } from "react";

import type { ExplainerIcon, ExplainerStimulus } from "../../../api/adaptiveLearning";
import { DIAGRAM, layoutDiagram } from "./diagramLayout";

const ICONS: Record<ExplainerIcon, LucideIcon> = {
  activity: Activity, atom: Atom, "book-open": BookOpen, brain: Brain, calculator: Calculator, calendar: Calendar,
  check: Check, "circle-alert": CircleAlert, clock: Clock, cloud: Cloud, cog: Cog, cpu: Cpu, database: Database,
  dna: Dna, droplet: Droplet, factory: Factory, "file-text": FileText, flag: Flag, flame: Flame,
  "flask-conical": FlaskConical, globe: Globe, "heart-pulse": HeartPulse, landmark: Landmark, leaf: Leaf,
  lightbulb: Lightbulb, link: Link, "map-pin": MapPin, microscope: Microscope, "refresh-cw": RefreshCw,
  scale: Scale, search: Search, shield: Shield, sun: Sun, target: Target, users: Users, zap: Zap,
};

const REVEAL = { duration: 0.2, ease: [0.22, 1, 0.36, 1] as const };
const FOLLOW = { ...REVEAL, delay: 0.08 };

interface DiagramExplainerProps {
  stimulus: ExplainerStimulus;
  step: number;
  reduceMotion: boolean;
  animate?: "none" | "step";
  hidden?: string[];
}

export function DiagramExplainer({
  stimulus,
  step,
  reduceMotion,
  animate = "step",
  hidden,
}: DiagramExplainerProps) {
  const arrowId = `arrow-${useId().replace(/:/g, "")}`;
  const containerRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState<number>(DIAGRAM.width);
  const [prevAnimate, setPrevAnimate] = useState(animate);
  const [stepEpochs, setStepEpochs] = useState<Record<number, number>>({});

  if (prevAnimate !== animate) {
    setPrevAnimate(animate);
    if (!reduceMotion && prevAnimate === "none" && animate === "step") {
      setStepEpochs((current) => ({ ...current, [step]: (current[step] ?? 0) + 1 }));
    }
  }

  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const updateWidth = (raw: number) => {
      if (raw > 0) setContainerWidth(Math.round(raw));
    };
    updateWidth(el.getBoundingClientRect().width || el.clientWidth);
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver((entries) => {
      updateWidth(entries[0]?.contentRect.width ?? el.getBoundingClientRect().width);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const hiddenSet = new Set(hidden ?? []);
  const displayNodes = stimulus.nodes.map((node) =>
    hiddenSet.has(node.id) ? { ...node, label: "?", icon: null } : node,
  );
  const diagram = layoutDiagram(
    { layout: stimulus.layout, nodes: displayNodes, edges: stimulus.edges },
    containerWidth,
  );
  const focus = stimulus.steps[step]?.focus;
  const revealedAt = new Map(
    displayNodes.map((node) => [node.id, stimulus.steps.findIndex((item) => item.focus === node.id)]),
  );
  const boxes = diagram.boxes.filter((box) => revealedAt.get(box.node.id)! <= step);
  const labelById = new Map(boxes.map((box) => [box.node.id, box.node.label]));
  const edges = diagram.edges.filter((edge) => labelById.has(edge.from_id) && labelById.has(edge.to_id));
  const shouldAnimate = !reduceMotion && animate === "step";
  const entering = (...ids: string[]) =>
    shouldAnimate && Math.max(...ids.map((id) => revealedAt.get(id)!)) === step;
  const timing = (transition: typeof REVEAL | typeof FOLLOW) => (shouldAnimate ? transition : { duration: 0 });

  return (
    <div className="space-y-3">
      <div ref={containerRef} className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${diagram.width} ${diagram.height}`}
          role="img"
          aria-label={`${stimulus.title}: ${boxes.map((box) => box.node.label).join("; ")}`}
          className="mx-auto block w-full font-ui"
          style={{ minWidth: diagram.width }}
        >
          <defs>
            <marker id={arrowId} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto-start-reverse">
              <path d="M 0 0 L 8 4 L 0 8 z" className="fill-control" />
            </marker>
          </defs>
          {stimulus.layout === "timeline" && boxes.length > 0 && (
            <g className="fill-control stroke-control">
              <line
                x1={DIAGRAM.spineX}
                x2={DIAGRAM.spineX}
                y1={boxes[0].y + boxes[0].height / 2}
                y2={boxes[boxes.length - 1].y + boxes[boxes.length - 1].height / 2}
                strokeWidth="2"
              />
              {boxes.map((box) => (
                <circle key={box.node.id} cx={DIAGRAM.spineX} cy={box.y + box.height / 2} r="5" />
              ))}
            </g>
          )}
          {edges.map((edge) => {
            const edgeStep = Math.max(revealedAt.get(edge.from_id)!, revealedAt.get(edge.to_id)!);
            return (
              <m.path
                key={`${edge.from_id} ${edge.to_id} ${edge.label}:${stepEpochs[edgeStep] ?? 0}`}
                data-edge={`${edge.from_id} ${edge.to_id}`}
                d={edge.path}
                fill="none"
                strokeWidth="1.5"
                markerEnd={`url(#${arrowId})`}
                className="stroke-control"
                initial={entering(edge.from_id, edge.to_id) ? { opacity: 0 } : false}
                animate={{ opacity: 1 }}
                transition={timing(FOLLOW)}
              />
            );
          })}
          {boxes.map(({ node, x, y, width, height, lines }) => {
            const current = node.id === focus;
            const nodeStep = revealedAt.get(node.id)!;
            const Icon = node.icon ? (Object.prototype.hasOwnProperty.call(ICONS, node.icon) ? ICONS[node.icon] : Circle) : null;
            const contentHeight = lines.length * diagram.lineHeight + (Icon ? DIAGRAM.icon + DIAGRAM.iconGap : 0);
            const contentTop = y + (height - contentHeight) / 2;
            const textTop = contentTop + contentHeight - lines.length * diagram.lineHeight;
            return (
              <m.g
                key={`${node.id}:${stepEpochs[nodeStep] ?? 0}`}
                data-node={node.id}
                data-current={current || undefined}
                initial={entering(node.id) ? { opacity: 0, y: 6 } : false}
                animate={{ opacity: 1, y: 0 }}
                transition={timing(REVEAL)}
              >
                <rect x={x} y={y} width={width} height={height} rx="10" className="fill-surface-paper stroke-control" />
                {current && (
                  <m.rect
                    key={`ring:${stepEpochs[step] ?? 0}`}
                    x={x}
                    y={y}
                    width={width}
                    height={height}
                    rx="10"
                    strokeWidth="4"
                    className="fill-surface-action-subtle stroke-action"
                    initial={shouldAnimate ? { opacity: 0 } : false}
                    animate={{ opacity: 1 }}
                    transition={timing(REVEAL)}
                  />
                )}
                {Icon && <Icon x={x + (width - DIAGRAM.icon) / 2} y={contentTop} size={DIAGRAM.icon} className="text-action" />}
                <text textAnchor="middle" fontSize={diagram.fontSize} className={`fill-text-primary ${current ? "font-bold" : "font-medium"}`}>
                  {lines.map((line, index) => (
                    <tspan key={index} x={x + width / 2} y={textTop + index * diagram.lineHeight + diagram.fontSize}>
                      {line}
                    </tspan>
                  ))}
                </text>
              </m.g>
            );
          })}
        </svg>
      </div>
      {edges.length > 0 && (
        <ul aria-label={`Relaciones de ${stimulus.title}`} className="list-disc space-y-1 break-words pl-5 text-sm text-text-primary">
          {edges.map((edge) => (
            <li key={`${edge.from_id} ${edge.to_id} ${edge.label}`}>
              {labelById.get(edge.from_id)} — {edge.label} → {labelById.get(edge.to_id)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
