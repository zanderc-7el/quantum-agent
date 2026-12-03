import { useState, type ComponentType } from "react";
import { finite, formatScience as format, type PlotSeries } from "../lib/scienceModels";

type Axis = { name: string; label?: string; unit: string; values: number[] };
export interface GridPoint {
  coordinate: number[];
  observables?: Record<string, number>;
  population?: number;
  measured?: number | null;
  predicted?: number | null;
  residual?: number | null;
  exclusionReason?: string | null;
  captures?: { capture?: number; archiveRow?: number; counts?: number[] }[];
}

export const observableLabels: Record<string, string> = {
  population: "激发态布居 P₁",
  p1: "激发态布居 P₁",
  p2: "高能级布居 P₂",
  p01: "P₀₁",
  p10: "P₁₀",
  P01: "P₀₁",
  P10: "P₁₀",
  p1Control0: "控制位为 0 · 目标位 P₁",
  p1Control1: "控制位为 1 · 目标位 P₁",
  conditionalPhaseRad: "条件相位 (rad)",
  conditionalPhaseErrorRad: "条件相位误差 (rad)",
  leakage: "泄漏概率",
  responseMagnitude: "线性端口响应幅度",
  responseI: "线性端口响应 I",
  responseQ: "线性端口响应 Q",
  differentialP1: "驱动开关布居差",
  referenceP1: "参考态布居",
};

export function observableUnit(name: string) {
  if (name.endsWith("Rad")) return "rad";
  if (name.endsWith("Hz")) return "Hz";
  if (name.startsWith("response")) return "归一化";
  return "概率";
}

function color(value: number | undefined | null, min: number, max: number, diverging: boolean) {
  if (!finite(value)) return "var(--science-line)";
  const f = Math.max(0, Math.min(1, (value - min) / (max - min || 1)));
  return diverging
    ? f < 0.5
      ? `hsl(229 62% ${36 + f * 86}%)`
      : `hsl(16 70% ${79 - (f - 0.5) * 94}%)`
    : `hsl(${256 - 219 * f} 69% ${30 + 34 * f}%)`;
}

export default function QutipGrid({
  axes,
  rows,
  Plot,
  unit,
  onMask,
  busy = false,
}: {
  axes: Axis[];
  rows: GridPoint[];
  unit?: string;
  onMask?: (coordinate: number[], reason: string | null) => void;
  busy?: boolean;
  Plot: ComponentType<{ series: PlotSeries[]; label: string; cursor?: number; onPoint?: (index: number) => void }>;
}) {
  const [selected, setSelected] = useState<[number, number]>([0, 0]);
  const [choice, setChoice] = useState("");
  const [reason, setReason] = useState("");
  const [x, y] = axes;
  const allKeys = Array.from(new Set(rows.flatMap(row => Object.keys(row.observables ?? {}))));
  const selectedKey = choice || allKeys[0];
  const matched = rows.some(row => finite(row.measured) && finite(row.predicted));
  const units = matched ? (unit ?? "") : observableUnit(selectedKey ?? "population");
  const model = (r: GridPoint | undefined) =>
    matched ? r?.predicted : (r?.observables?.[selectedKey] ?? r?.population);
  const current = new Map(rows.map(row => [row.coordinate.join("|"), row]));
  const at = (ix: number, iy: number) => current.get(`${x.values[ix]}|${y.values[iy]}`);
  const point = at(selected[0], selected[1]);
  const actual = rows.flatMap(r => [r.measured, model(r)].filter(finite));
  const low = actual.length ? Math.min(...actual) : 0;
  const high = actual.length ? Math.max(...actual) : 1;
  const residualMax = Math.max(1e-12, ...rows.map(r => Math.abs(r.residual ?? 0)));
  const width = 448,
    height = 242;
  const px = width / x.values.length,
    py = height / y.values.length;
  const axisTitle = (axis: Axis) => `${axis.label ?? axis.name} (${axis.unit})`;
  const flag = (ix: number, iy: number) => selected[0] === ix && selected[1] === iy;
  const heatmap = (
    title: string,
    read: (r: GridPoint | undefined) => number | null | undefined,
    min: number,
    max: number,
    diverging = false,
  ) => (
    <figure className="qutip-heatmap">
      <figcaption>{title}</figcaption>
      <svg viewBox="0 0 535 310" role="img" aria-label={title}>
        <text x="8" y="15">
          {axisTitle(y)}
        </text>
        {y.values.flatMap((coordY, iy) =>
          x.values.map((coordX, ix) => {
            const v = read(at(ix, iy));
            return (
              <rect
                key={`${ix}-${iy}`}
                x={48 + ix * px}
                y={26 + (y.values.length - iy - 1) * py}
                width={px}
                height={py}
                stroke={flag(ix, iy) ? "currentColor" : undefined}
                strokeWidth={flag(ix, iy) ? 2 : 0}
                fill={color(v, min, max, diverging)}
                onClick={() => setSelected([ix, iy])}
              >
                <title>
                  {format(coordX)} · {format(coordY)} · {finite(v) ? format(v) : "缺点"}
                </title>
              </rect>
            );
          }),
        )}
        <text x="43" y="28" textAnchor="end">
          {format(y.values.at(-1))}
        </text>
        <text x="43" y="266" textAnchor="end">
          {format(y.values[0])}
        </text>
        <text x="48" y="282">
          {format(x.values[0])}
        </text>
        <text x="495" y="282" textAnchor="end">
          {format(x.values.at(-1))}
        </text>
        <text x="270" y="302" textAnchor="middle">
          {axisTitle(x)}
        </text>
      </svg>
      <div className="qutip-color-scale">
        <span>{format(min)}</span>
        <i
          style={{
            background: `linear-gradient(90deg,${[0, 0.25, 0.5, 0.75, 1].map(f => color(min + f * (max - min), min, max, diverging)).join(",")})`,
          }}
        />
        <span>{format(max)}</span>
        <span>{units}</span>
      </div>
    </figure>
  );
  const sliceSeries = (
    name: string,
    unit: string,
    read: (r: GridPoint | undefined) => number | null | undefined,
  ): PlotSeries => ({
    name,
    x: x.values,
    y: x.values.map((_, ix) => read(at(ix, selected[1])) ?? null),
    xUnit: x.unit,
    yUnit: unit,
  });
  return (
    <section className="qutip-grid-result">
      {!matched && allKeys.length > 1 && (
        <label className="science-field">
          <span>模型观测量</span>
          <select value={selectedKey} onChange={e => setChoice(e.currentTarget.value)}>
            {allKeys.map(id => (
              <option key={id} value={id}>
                {observableLabels[id] ?? id}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="qutip-grid">
        {heatmap(
          `QuTiP 预测 · ${matched ? "预期读数" : (observableLabels[selectedKey] ?? selectedKey ?? "布居")}`,
          model,
          low,
          high,
        )}
        {matched && heatmap("实测 · 同色标", r => r?.measured, low, high)}
        {rows.some(row => finite(row.residual)) &&
          heatmap("残差 · 实测 − 预测", r => r?.residual, -residualMax, residualMax, true)}
      </div>
      <label className="science-field">
        <span>切片 · {axisTitle(y)}</span>
        <select value={selected[1]} onChange={e => setSelected([selected[0], Number(e.currentTarget.value)])}>
          {y.values.map((v, iy) => (
            <option key={v} value={iy}>
              {format(v)}
            </option>
          ))}
        </select>
      </label>
      <Plot
        label={`切片 · ${y.label ?? y.name} ${format(y.values[selected[1]])} ${y.unit}`}
        cursor={selected[0]}
        onPoint={ix => setSelected([ix, selected[1]])}
        series={[
          sliceSeries("QuTiP 预测", units, model),
          ...(matched ? [sliceSeries("实测", units, r => r?.measured)] : []),
        ]}
      />
      {rows.some(row => finite(row.residual)) && (
        <Plot
          label="当前切片残差"
          cursor={selected[0]}
          onPoint={ix => setSelected([ix, selected[1]])}
          series={[sliceSeries("实测 − 预测", units, r => r?.residual)]}
        />
      )}
      {onMask && point && (
        <section className="qutip-point">
          <h4>
            当前坐标 {format(point.coordinate[0])} {x.unit} · {format(point.coordinate[1])} {y.unit}
          </h4>
          {point.captures?.length ? (
            <ul>
              {point.captures.map((c, i) => (
                <li key={i}>
                  capture {c.capture ?? i}
                  {c.archiveRow != null && ` · 归档行 ${c.archiveRow}`}
                  {c.counts?.length && ` · 联合计数 ${c.counts.join(" / ")}`}
                </li>
              ))}
            </ul>
          ) : (
            <p>暂无采集分组。</p>
          )}
          {point.exclusionReason ? (
            <div className="science-actions">
              <span>已排除 · {point.exclusionReason}</span>
              <button disabled={busy} onClick={() => onMask(point.coordinate, null)}>
                恢复此点
              </button>
            </div>
          ) : (
            <div className="science-actions">
              <label>
                排除原因 <input value={reason} onChange={e => setReason(e.target.value)} maxLength={250} />
              </label>
              <button
                disabled={busy || !reason.trim()}
                onClick={() => {
                  onMask(point.coordinate, reason.trim());
                  setReason("");
                }}
              >
                排除此点
              </button>
            </div>
          )}
        </section>
      )}
    </section>
  );
}
