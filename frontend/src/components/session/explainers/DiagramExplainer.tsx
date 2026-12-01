import {
  Activity, Atom, BookOpen, Brain, Calculator, Calendar, Check, Circle, CircleAlert, Clock, Cloud, Cog, Cpu,
  Database, Dna, Droplet, Factory, FileText, Flag, Flame, FlaskConical, Globe, HeartPulse, Landmark, Leaf,
  Lightbulb, Link, MapPin, Microscope, RefreshCw, Scale, Search, Shield, Sun, Target, Users, Zap, type LucideIcon,
} from "lucide-react";
import * as m from "motion/react-m";
import { useId } from "react";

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
}

export function DiagramExplainer({ stimulus, step, reduceMotion }: DiagramExplainerProps) {
  const arrowId = `arrow-${useId().replace(/:/g, "")}`;
  const diagram = layoutDiagram(stimulus);
  const focus = stimulus.steps[step]?.focus;
  const revealedAt = new Map(
    stimulus.nodes.map((node) => [node.id, stimulus.steps.findIndex((item) => item.focus === node.id)]),
  );
  const boxes = diagram.boxes.filter((box) => revealedAt.get(box.node.id)! <= step);
  const labelById = new Map(boxes.map((box) => [box.node.id, box.node.label]));
  const edges = diagram.edges.filter((edge) => labelById.has(edge.from_id) && labelById.has(edge.to_id));
  const entering = (...ids: string[]) =>
    !reduceMotion && Math.max(...ids.map((id) => revealedAt.get(id)!)) === step;
  const timing = (transition: typeof REVEAL | typeof FOLLOW) => (reduceMotion ? { duration: 0 } : transition);

  return (
    <div className="space-y-3">
      <svg
        viewBox={`0 0 ${diagram.width} ${diagram.height}`}
        role="img"
        aria-label={`${stimulus.title}: ${boxes.map((box) => box.node.label).join("; ")}`}
        className="mx-auto block w-full max-w-xs font-ui"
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
        {edges.map((edge) => (
          <m.path
            key={`${edge.from_id} ${edge.to_id} ${edge.label}`}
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
        ))}
        {boxes.map(({ node, x, y, width, height, lines }) => {
          const current = node.id === focus;
          const Icon = node.icon ? (Object.prototype.hasOwnProperty.call(ICONS, node.icon) ? ICONS[node.icon] : Circle) : null;
          const contentHeight = lines.length * DIAGRAM.lineHeight + (Icon ? DIAGRAM.icon + DIAGRAM.iconGap : 0);
          const contentTop = y + (height - contentHeight) / 2;
          const textTop = contentTop + contentHeight - lines.length * DIAGRAM.lineHeight;
          return (
            <m.g
              key={node.id}
              data-node={node.id}
              data-current={current || undefined}
              initial={entering(node.id) ? { opacity: 0, y: 6 } : false}
              animate={{ opacity: 1, y: 0 }}
              transition={timing(REVEAL)}
            >
              <rect x={x} y={y} width={width} height={height} rx="10" className="fill-surface-paper stroke-control" />
              {current && (
                <m.rect
                  x={x}
                  y={y}
                  width={width}
                  height={height}
                  rx="10"
                  strokeWidth="4"
                  className="fill-surface-action-subtle stroke-action"
                  initial={reduceMotion ? false : { opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={timing(REVEAL)}
                />
              )}
              {Icon && <Icon x={x + (width - DIAGRAM.icon) / 2} y={contentTop} size={DIAGRAM.icon} className="text-action" />}
              <text textAnchor="middle" fontSize={DIAGRAM.fontSize} className={`fill-text-primary ${current ? "font-bold" : "font-medium"}`}>
                {lines.map((line, index) => (
                  <tspan key={index} x={x + width / 2} y={textTop + index * DIAGRAM.lineHeight + DIAGRAM.fontSize}>
                    {line}
                  </tspan>
                ))}
              </text>
            </m.g>
          );
        })}
      </svg>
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
