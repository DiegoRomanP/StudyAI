import { CartesianGrid, Line, LineChart, ResponsiveContainer, XAxis, YAxis } from "recharts";

import type { FunctionPlotStimulus } from "../../../api/adaptiveLearning";
import { textWidth } from "../../../lib/textWidth";

const AXIS_TICK = { fontSize: 12, fill: "rgb(var(--color-text-muted))" };
const AXIS_STROKE = "rgb(var(--color-line))";
const PREVIOUS_DASHES = ["8 4", "2 4", "12 4 2 4", "16 6", "5 2", "10 3 2 3 2 3"];
const COMPACT_NUMBER = new Intl.NumberFormat("es", {
  notation: "compact",
  maximumSignificantDigits: 4,
});

interface FunctionPlotProps {
  stimulus: FunctionPlotStimulus;
  step: number;
  reduceMotion: boolean;
  animate?: "none" | "step";
  hidden?: string[];
}

function lineStyle(index: number, current: boolean) {
  return current
    ? { stroke: "rgb(var(--color-action-text))", strokeWidth: 3.5 }
    : {
        stroke: "rgb(var(--color-text-muted))",
        strokeWidth: 1.5,
        strokeDasharray: PREVIOUS_DASHES[index % PREVIOUS_DASHES.length],
      };
}

function yDomain(series: FunctionPlotStimulus["series"]): [number, number] {
  const values = series
    .flat()
    .map((point) => point.y)
    .filter((value): value is number => typeof value === "number" && Number.isFinite(value));
  if (values.length === 0) return [0, 1];
  const min = Math.min(...values);
  const max = Math.max(...values);
  return min === max ? [min - 1, max + 1] : [min, max];
}

function formatTick(value: number): string {
  if (!Number.isFinite(value)) return "";
  if (value === 0) return "0";
  const abs = Math.abs(value);
  if (abs >= 1e-3 && abs < 1e12) return COMPACT_NUMBER.format(value);
  return value.toExponential(1);
}

export function FunctionPlot({
  stimulus,
  step,
  reduceMotion,
  animate = "step",
  hidden,
}: FunctionPlotProps) {
  const { parameter, values, series, x_min, x_max, y_min, y_max, x_label, y_label, steps } = stimulus;
  const current = Number(steps[step]?.focus);
  const cited = new Set(steps.slice(0, step + 1).map(({ focus }) => Number(focus)));
  const hiddenSet = new Set(hidden ?? []);
  const visible = values
    .map((_, index) => index)
    .filter((index) => cited.has(index) && !hiddenSet.has(String(index)));
  const currentOnTop = [...visible].sort((a, b) => Number(a === current) - Number(b === current));

  const hasServerBounds =
    typeof y_min === "number" &&
    Number.isFinite(y_min) &&
    typeof y_max === "number" &&
    Number.isFinite(y_max);
  const domain: [number, number] = hasServerBounds
    ? y_min === y_max
      ? [y_min - 1, y_max + 1]
      : [y_min, y_max]
    : yDomain(series);
  const [domainMin, domainMax] = domain;
  const mid = (domainMin + domainMax) / 2;
  const candidates = [
    domainMin,
    (domainMin + mid) / 2,
    mid,
    (mid + domainMax) / 2,
    domainMax,
    ...(domainMin <= 0 && domainMax >= 0 ? [0] : []),
  ];
  const maxTickWidth = Math.max(0, ...candidates.map((value) => textWidth(formatTick(value), 12)));
  const yAxisWidth = Math.max(40, Math.ceil(maxTickWidth) + 12);

  return (
    <div className="min-w-0 space-y-study-2 rounded-control border border-line bg-surface-paper p-study-2">
      <p className="break-words text-caption text-text-muted">Eje vertical: {y_label}</p>
      <div className="h-64 w-full" role="img" aria-label={`Gráfica de ${y_label} según ${x_label}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart margin={{ top: 8, right: 24, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={AXIS_STROKE} />
            <XAxis
              type="number"
              dataKey="x"
              domain={[x_min, x_max]}
              tick={AXIS_TICK}
              tickFormatter={formatTick}
              stroke={AXIS_STROKE}
            />
            <YAxis
              type="number"
              domain={domain}
              allowDataOverflow={hasServerBounds}
              width={yAxisWidth}
              tick={AXIS_TICK}
              tickFormatter={formatTick}
              stroke={AXIS_STROKE}
            />
            {currentOnTop.map((index) => (
              <Line
                key={index}
                data={series[index] ?? []}
                dataKey="y"
                connectNulls={false}
                dot={series[index]?.length === 1}
                isAnimationActive={!reduceMotion && animate === "step" && index === current}
                animationDuration={300}
                animationEasing="ease-out"
                {...lineStyle(index, index === current)}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="break-words text-right text-caption text-text-muted">Eje horizontal: {x_label}</p>
      <ul aria-label="Leyenda" className="!list-none !pl-0 flex flex-wrap gap-x-study-3 gap-y-study-1 text-small">
        {visible.map((index) => (
          <li
            key={index}
            aria-current={index === current ? "step" : undefined}
            className={`!my-0 flex items-center gap-study-1 ${
              index === current ? "font-semibold text-text-primary" : "text-text-muted"
            }`}
          >
            <svg aria-hidden="true" width="48" height="8" className="shrink-0">
              <line x1="0" y1="4" x2="48" y2="4" {...lineStyle(index, index === current)} />
            </svg>
            <span>
              {parameter} = {values[index]}
              {index === current ? " (actual)" : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
