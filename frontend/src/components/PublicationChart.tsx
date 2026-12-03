import { useState, type PointerEvent } from "react";
import "./comparison-series.css";

export interface PublishedTrace {
  id: string;
  label: string;
  measured_label?: string;
  experiment: string;
  x: number[];
  y: (number | null)[];
  x_unit: string;
  y_unit: string;
  x_label?: string;
  y_label?: string;
  y_error?: (number | null)[];
  chart_kind?: string;
  bin_edges?: number[];
  bin_width?: number;
  comparison: ComparedModel;
  authorComparison?: ComparedModel;
}
interface ComparedModel {
  engine?: string;
  available: boolean;
  model?: string;
  method?: string;
  reason?: string;
  metrics?: Record<string, unknown>;
  simulation: (number | null)[];
  residual: (number | null)[];
  simulation_x?: number[];
  simulation_y?: (number | null)[];
  role: string[];
  calibration_curve_id?: string;
}

const valid = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
export function cellEdges(centers: number[]) {
  const middle = centers.slice(1).map((v, i) => (centers[i] + v) / 2);
  return [2 * centers[0] - middle[0], ...middle, 2 * centers[centers.length - 1] - middle[middle.length - 1]];
}
export const numeric = (n: number) =>
  n === 0 ? "0" : Math.abs(n) < 0.001 || Math.abs(n) >= 1e6 ? n.toExponential(3) : Number(n.toPrecision(5)).toString();

function limits(values: (number | null | undefined)[]) {
  let lo = Infinity,
    hi = -Infinity;
  for (const v of values)
    if (valid(v)) {
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
    }
  if (!Number.isFinite(lo)) return [0, 1];
  const pad = (hi - lo || Math.abs(lo) || 1) * 0.055;
  return [lo - pad, hi + pad];
}
function ticks(lo: number, hi: number, parts: number) {
  const rough = (hi - lo) / parts;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = ([1, 2, 2.5, 5, 10].find(v => v * power >= rough) ?? 10) * power;
  const digits = Math.max(0, Math.min(12, 1 - Math.floor(Math.log10(step))));
  const fmt = (n: number) => {
    if (Math.abs(n) < step * 1e-8) return "0";
    if (Math.abs(n) >= 1e6 || Math.abs(n) < 0.001) {
      const precision = Math.max(1, Math.min(10, Math.ceil(Math.log10(Math.abs(n) / step)) + 1));
      return n.toExponential(precision);
    }
    return Number(n.toFixed(digits)).toString();
  };
  const first = Math.ceil(lo / step);
  return Array.from({ length: Math.max(0, Math.floor(hi / step) - first + 1) }, (_, i) => {
    const n = (first + i) * step;
    return { n, label: fmt(n) };
  });
}
const axis = (name: string | undefined, unit: string) =>
  [name, unit === "1" ? "无量纲" : unit].filter(Boolean).join(" · ");
const roleLabel = (role?: string) =>
  ({ calibration: "校准点", holdout: "留出点", repeat: "复测点" })[role ?? ""] ?? "实测点";

type Mode = "overlay" | "residual" | "parity";
type Values = (number | null)[];
export type OverlayTrace = Omit<PublishedTrace, "comparison"> & { comparison?: ComparedModel };
interface Layer {
  id: string;
  label: string;
  color: string;
  x: Values;
  y: Values;
  kind: "line" | "dots" | "bins";
  error?: Values;
  edges?: number[];
  roles?: string[];
  dashed?: boolean;
  hollow?: boolean;
}
const normalized = (s?: string) => (s ?? "").trim().replaceAll("µ", "μ");
type OverlayAxes = Pick<PublishedTrace, "x_unit" | "y_unit" | "x_label" | "y_label"> & { experiment?: string };
export function supportsOverlay(a: OverlayAxes, b: OverlayAxes) {
  return (
    !!a.x_label &&
    !!a.y_label &&
    [a.x_label, a.y_label, a.x_unit, a.y_unit].every(
      (v, i) => normalized(v) === normalized([b.x_label, b.y_label, b.x_unit, b.y_unit][i]),
    ) &&
    (!a.experiment || !b.experiment || a.experiment === b.experiment)
  );
}
function models(trace: PublishedTrace) {
  return [trace.comparison, trace.authorComparison].flatMap(c => {
    if (!c?.available || !c.simulation?.some(valid)) return [];
    const author = c.engine === "author" || c.role?.includes("published");
    const qutip = c.engine === "QuTiP";
    const id = author ? "author" : qutip ? "qutip" : "response";
    const label = author ? "作者模型" : qutip ? "本地 QuTiP" : c.engine === "RB model" ? "RB 衰减模型" : "响应模型";
    return [{ c, id, label, color: author ? "var(--cmp-author)" : "var(--pub-model)", dashed: !!author }];
  });
}
function measured(trace: OverlayTrace, id: string, label: string, color: string, hollow = false): Layer {
  let edges: number[] | undefined;
  if (trace.chart_kind === "histogram" && trace.x.length > 1 && trace.x.every((x, i) => !i || x > trace.x[i - 1])) {
    edges =
      trace.bin_edges?.length === trace.x.length + 1
        ? trace.bin_edges
        : trace.bin_width
          ? [...trace.x.map(v => v - trace.bin_width! / 2), trace.x.at(-1)! + trace.bin_width / 2]
          : cellEdges(trace.x);
  }
  return {
    id,
    label,
    color,
    x: trace.x,
    y: trace.y,
    kind: edges ? "bins" : "dots",
    edges,
    error: trace.y_error,
    roles: hollow ? undefined : trace.comparison?.role,
    hollow,
  };
}
function layerPath(series: Layer, px: (n: number) => number, py: (n: number) => number) {
  const path: string[] = [],
    diamonds: string[] = [];
  let connected = false;
  for (let i = 0; i < series.x.length; i++) {
    const rawX = series.x[i],
      rawY = series.y[i];
    if (!valid(rawX) || !valid(rawY)) {
      connected = false;
      continue;
    }
    const x = px(rawX),
      y = py(rawY);
    if (series.kind === "line") {
      path.push(`${connected ? "L" : "M"}${x},${y}`);
      connected = true;
    } else if (series.edges) {
      path.push(`M${px(series.edges[i])},${py(0)}V${y}H${px(series.edges[i + 1])}V${py(0)}Z`);
    } else if (series.roles?.[i] === "holdout") {
      diamonds.push(`M${x},${y - 3.2}l3.2,3.2l-3.2,3.2l-3.2,-3.2Z`);
    } else if (series.hollow) {
      path.push(`M${x - 2.5},${y - 2.5}h5v5h-5Z`);
    } else path.push(`M${x - 2.55},${y}a2.55,2.55 0 1,0 5.1,0a2.55,2.55 0 1,0 -5.1,0Z`);
  }
  return { path: path.join(""), diamonds: diamonds.join("") };
}
export default function PublicationChart({
  trace,
  overlays = [],
}: {
  trace: PublishedTrace;
  overlays?: OverlayTrace[];
}) {
  const [chosen, setMode] = useState<Mode>("overlay");
  const [selected, setSelected] = useState<{ series: string; i: number }>();
  const [errors, setErrors] = useState(true);
  const fitted = models(trace);
  const mode = fitted.length ? chosen : "overlay";
  const residual = mode === "residual",
    parity = mode === "parity",
    overlay = mode === "overlay";
  const sameAxes = overlays.filter(t => supportsOverlay(trace, t));
  const observation = measured(
    trace,
    "measured",
    trace.measured_label || (sameAxes.length && trace.label ? "实测 · " + trace.label : "实测"),
    "var(--pub-ink)",
  );
  const companions = sameAxes.map((s, i) =>
    measured(
      s,
      `overlay-${i}`,
      s.measured_label || "实测 · " + (s.label ?? s.id ?? "对照采集"),
      `var(--cmp-extra-${i % 3})`,
      true,
    ),
  );
  const data = [observation, ...companions];
  const modelLayers: Layer[] = fitted.map(({ c, id, label, color, dashed }) => {
    const dense = overlay && c.simulation_x?.length && c.simulation_x.length === c.simulation_y?.length;
    return {
      id,
      label: residual ? "实测 − " + label : parity ? "实测 / " + label : label,
      color,
      dashed,
      hollow: dashed,
      kind: overlay ? "line" : "dots",
      x: parity ? c.simulation : dense ? c.simulation_x! : trace.x,
      y: residual ? c.residual : parity ? trace.y : dense ? c.simulation_y! : c.simulation,
      roles: overlay ? undefined : c.role,
    };
  });
  const layers = overlay ? [...modelLayers, ...data] : modelLayers;
  const xValues = layers.flatMap(s => [...s.x, ...(s.edges ?? [])]);
  const yValues = layers.flatMap(s =>
    s.y.flatMap((v, i) => {
      if (!valid(v) || !valid(s.x[i])) return [];
      const e = errors && overlay && valid(s.error?.[i]) ? s.error![i]! : 0;
      return e ? [v - e, v + e] : [v];
    }),
  );
  const histogram = overlay && data.some(s => s.kind === "bins");
  if (histogram) yValues.push(0);
  const common = parity ? limits([...xValues, ...yValues]) : undefined;
  const [x0, x1] = common ?? limits(xValues);
  const [lo, hi] = common ?? limits(yValues);
  const bound = Math.max(Math.abs(lo), Math.abs(hi));
  const [y0, y1] = residual ? [-bound, bound] : [histogram && yValues.every(v => v >= 0) ? 0 : lo, hi];
  const left = parity ? 232 : 96,
    right = parity ? 490 : 656,
    top = 32,
    bottom = 290;
  const px = (n: number) => left + ((n - x0) / (x1 - x0)) * (right - left);
  const py = (n: number) => bottom - ((n - y0) / (y1 - y0)) * (bottom - top);
  const points = (overlay ? data : layers)
    .flatMap(s =>
      s.x.flatMap((x, i) => {
        const y = s.y[i];
        if (!valid(x) || !valid(y)) return [];
        return [{ series: s.id, i, x, y, scan: overlay ? s.x[i]! : trace.x[i] }];
      }),
    )
    .sort((a, b) => a.scan - b.scan);
  const current = points.find(p => p.series === selected?.series && p.i === selected.i);
  const chooseAt = (event: PointerEvent<SVGSVGElement>) => {
    const matrix = event.currentTarget.getScreenCTM();
    if (!matrix) return;
    const pos = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    let best: typeof current,
      dist = Infinity;
    for (const p of points) {
      const d = (px(p.x) - pos.x) ** 2 + (py(p.y) - pos.y) ** 2;
      if (d < dist) {
        best = p;
        dist = d;
      }
    }
    if (best && !(current?.series === best.series && current.i === best.i))
      setSelected({ series: best.series, i: best.i });
  };
  const primaryIndex = current ? trace.x.indexOf(current.scan) : -1;
  const unit = trace.y_unit === "1" ? "" : trace.y_unit;
  const formatY = (v: number) => numeric(v) + (unit ? " " + unit : "");
  const title = residual
    ? "残差 · 实测减模型"
    : parity
      ? "一致性 · 实测对模型"
      : fitted.length
        ? "实测与模型"
        : histogram
          ? "实测直方图"
          : "实测数据";
  const unaligned = overlays.length - sameAxes.length;
  const holdout = trace.comparison?.role?.includes("holdout");
  return (
    <section className="pub-chart">
      <div className="pub-chart-controls">
        {!!fitted.length && (
          <div role="group" aria-label="图表视图" className="qutip-engine">
            {(
              [
                ["overlay", "实测与模型"],
                ["residual", "残差"],
                ["parity", "一致性图"],
              ] as const
            ).map(([k, name]) => (
              <button
                key={k}
                aria-pressed={mode === k}
                onClick={() => {
                  setMode(k);
                  setSelected(undefined);
                }}
              >
                {name}
              </button>
            ))}
          </div>
        )}
        {overlay && data.some(s => s.error?.some(v => valid(v) && v > 0)) && (
          <label>
            <input type="checkbox" checked={errors} onChange={e => setErrors(e.target.checked)} /> 实测误差棒
          </label>
        )}
      </div>
      {unaligned > 0 && <p>{unaligned} 条额外曲线的坐标、观测量或单位不同，无法按原单位叠加。</p>}
      <figure aria-label={title}>
        <figcaption>{title}</figcaption>
        <div className="pub-legend" aria-label="图例">
          {(overlay ? [...data, ...modelLayers] : modelLayers).map(s => (
            <span key={s.id} data-legend={s.id}>
              <i
                className={
                  s.kind === "line"
                    ? s.dashed
                      ? "cmp-key dashed"
                      : "cmp-key"
                    : s.hollow
                      ? "cmp-key square"
                      : "cmp-key dot"
                }
                style={{ color: s.color }}
              />
              {s.label}
            </span>
          ))}
          {holdout && (
            <span>
              <i className="pub-diamond" />
              菱形为留出点
            </span>
          )}
          {!overlay && (
            <span>
              <i className="pub-dash" />
              {parity ? "实测 = 模型" : "零偏差"}
            </span>
          )}
        </div>
        <svg
          viewBox="0 0 690 350"
          role="img"
          tabIndex={0}
          aria-label={title + "，左右方向键逐点查看"}
          onPointerMove={chooseAt}
          onKeyDown={e => {
            if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
            e.preventDefault();
            const at = current ? points.indexOf(current) : -1;
            const p = points[Math.max(0, Math.min(points.length - 1, at + (e.key === "ArrowRight" ? 1 : -1)))];
            if (p) setSelected({ series: p.series, i: p.i });
          }}
        >
          <text x={left} y={17}>
            {axis(residual ? "实测 − 模型" : parity ? "实测" : trace.y_label, trace.y_unit)}
          </text>
          {ticks(x0, x1, parity ? 3 : 5).map(t => (
            <g key={t.n}>
              <line className="pub-grid" x1={px(t.n)} x2={px(t.n)} y1={top} y2={bottom} />
              <text textAnchor="middle" x={px(t.n)} y={bottom + 20}>
                {t.label}
              </text>
            </g>
          ))}
          {ticks(y0, y1, 4).map(t => (
            <g key={t.n}>
              <line className="pub-grid" x1={left} x2={right} y1={py(t.n)} y2={py(t.n)} />
              <text textAnchor="end" x={left - 8} y={py(t.n) + 4}>
                {t.label}
              </text>
            </g>
          ))}
          {parity && <line className="pub-reference" x1={left} y1={bottom} x2={right} y2={top} />}
          {residual && <line className="pub-reference" x1={left} y1={py(0)} x2={right} y2={py(0)} />}
          {layers.map(s => {
            const { path, diamonds } = layerPath(s, px, py);
            const line = s.kind === "line",
              bar = s.kind === "bins";
            const bars =
              errors && overlay
                ? s.error
                    ?.map((v, i) =>
                      valid(v) && valid(s.y[i]) && valid(s.x[i])
                        ? `M${px(s.x[i])},${py(s.y[i] - v)}V${py(s.y[i] + v)}`
                        : "",
                    )
                    .join("")
                : "";
            return (
              <g key={s.id} data-series={s.id} aria-label={s.label}>
                <title>{s.label}</title>
                {!!bars && <path className="pub-errors" d={bars} style={{ stroke: s.color }} />}
                <path
                  d={path}
                  className={line ? "pub-model" : bar ? "pub-bin" : "pub-observed"}
                  style={{
                    stroke: line || s.hollow ? s.color : undefined,
                    fill: line || s.hollow ? "none" : s.color,
                    strokeDasharray: line && s.dashed ? "6 4" : undefined,
                    strokeWidth: s.hollow && !line ? 1.3 : undefined,
                  }}
                />
                {diamonds && (
                  <path
                    d={diamonds}
                    className="pub-heldout"
                    style={{ fill: residual || parity ? s.color : undefined }}
                  />
                )}
              </g>
            );
          })}
          {current && <circle cx={px(current.x)} cy={py(current.y)} r="6.5" className="pub-cursor" />}
          <text textAnchor="middle" x={(left + right) / 2} y={bottom + 46}>
            {axis(parity ? "模型" : trace.x_label, parity ? trace.y_unit : trace.x_unit)}
          </text>
        </svg>
        {histogram && observation.kind === "bins" && !trace.bin_edges && !trace.bin_width && (
          <small>分箱边界取相邻箱中心的中点。</small>
        )}
        {current && (
          <div className="pub-inspect" role="status">
            <b>
              {primaryIndex >= 0 ? roleLabel(trace.comparison.role?.[primaryIndex]) : "对照实测点"} ·{" "}
              {numeric(current.scan)} {trace.x_unit}
            </b>
            {data.map(s => {
              const v = s.y[s.x.indexOf(current.scan)];
              return valid(v) ? (
                <span key={s.id}>
                  {s.label} {formatY(v)}
                </span>
              ) : null;
            })}
            {fitted.map(({ c, id, label }) => {
              const v = c.simulation[primaryIndex],
                err = c.residual[primaryIndex];
              return valid(v) ? (
                <span key={id}>
                  {label} {formatY(v)}
                  {valid(err) && ` · 实测 − ${label} ${formatY(err)}`}
                </span>
              ) : null;
            })}
          </div>
        )}
      </figure>
    </section>
  );
}
