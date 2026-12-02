import { useState, type PointerEvent } from "react";

export interface PublishedTrace {
  x: number[];
  y: number[];
  x_unit: string;
  y_unit: string;
  x_label?: string;
  y_label?: string;
  y_error?: (number | null)[];
  chart_kind?: string;
  bin_edges?: number[];
  bin_width?: number;
  comparison: {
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
  };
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
export default function PublicationChart({ trace }: { trace: PublishedTrace }) {
  const [mode, setMode] = useState<Mode>("overlay");
  const [selected, setSelected] = useState<number>();
  const [errors, setErrors] = useState(true);
  const c = trace.comparison;
  const author = c.role?.includes("published");
  const repeat = c.role?.includes("repeat");
  const heldout = c.role?.includes("holdout");
  const canCompare = c.available && c.simulation?.some(valid) && c.residual?.some(valid);
  const modelName = author ? "论文模型" : repeat ? "首测冻结预测" : "重建模型";
  const displayYUnit = trace.y_unit === "1" ? "" : trace.y_unit;
  const uncertainty = trace.y_error?.some(v => valid(v) && v > 0);
  const residual = mode === "residual",
    parity = mode === "parity";
  const x = parity ? c.simulation : trace.x;
  const y = residual ? c.residual : trace.y;
  const histogram =
    trace.chart_kind === "histogram" &&
    mode === "overlay" &&
    trace.x.length > 1 &&
    trace.x.every((v, i) => !i || v > trace.x[i - 1]);
  const suppliedEdges = trace.bin_edges?.length === trace.x.length + 1;
  const edges = histogram
    ? suppliedEdges
      ? trace.bin_edges!
      : trace.bin_width
        ? [...trace.x.map(v => v - trace.bin_width! / 2), trace.x[trace.x.length - 1] + trace.bin_width / 2]
        : cellEdges(trace.x)
    : [];
  // Author predictions can have a finer native grid than the measurements.
  const native = c.simulation_x?.length && c.simulation_x.length === c.simulation_y?.length;
  const lineX = native ? c.simulation_x! : trace.x;
  const lineY = native ? c.simulation_y! : c.simulation;
  const withLine = mode === "overlay" && canCompare;
  const showErrors = !!uncertainty && errors && !residual;
  const observedY = y.flatMap((v, i) => {
    if (!valid(v) || !valid(x[i])) return [];
    const e = showErrors && valid(trace.y_error?.[i]) ? trace.y_error![i]! : 0;
    return [v - e, v + e];
  });
  const common = parity ? limits([...x, ...observedY]) : undefined;
  const [x0, x1] = common ?? limits([...x, ...edges, ...(withLine ? lineX : [])]);
  if (histogram) observedY.push(0);
  const [low, high] = common ?? limits(withLine ? [...observedY, ...lineY] : observedY);
  const span = Math.max(Math.abs(low), Math.abs(high));
  const [y0, y1] = residual ? [-span, span] : [histogram && observedY.every(v => v >= 0) ? 0 : low, high];
  const left = parity ? 232 : 96,
    right = parity ? 490 : 656,
    top = 32,
    bottom = 290;
  const px = (n: number) => left + ((n - x0) / (x1 - x0)) * (right - left);
  const py = (n: number) => bottom - ((n - y0) / (y1 - y0)) * (bottom - top);
  const pointPath: Record<string, string[]> = { measured: [], holdout: [] };
  const bars: string[] = [];
  const indices: number[] = [];
  for (let i = 0; i < x.length; i++) {
    const a = x[i],
      b = y[i];
    if (!valid(a) || !valid(b)) continue;
    indices.push(i);
    const u = px(a),
      v = py(b);
    const e = trace.y_error?.[i];
    if (showErrors && valid(e) && e > 0) bars.push(`M${u},${py(b - e)}V${py(b + e)}`);
    // Draw dots and diamonds in separate paths so long traces remain responsive.
    if (c.role?.[i] === "holdout") pointPath.holdout.push(`M${u},${v - 3.5}l3.5,3.5l-3.5,3.5l-3.5,-3.5Z`);
    else if (histogram) pointPath.measured.push(`M${px(edges[i])},${py(0)}V${v}H${px(edges[i + 1])}V${py(0)}Z`);
    else pointPath.measured.push(`M${u - 2.45},${v}a2.45,2.45 0 1,0 4.9,0a2.45,2.45 0 1,0 -4.9,0Z`);
  }
  let joined = false;
  const model = withLine
    ? lineX
        .map((a, i) => {
          const b = lineY[i];
          if (!valid(a) || !valid(b)) {
            joined = false;
            return "";
          }
          const command = joined ? "L" : "M";
          joined = true;
          return `${command}${px(a)},${py(b)}`;
        })
        .join(" ")
    : "";
  const pickAt = (e: PointerEvent<SVGSVGElement>) => {
    const transform = e.currentTarget.getScreenCTM();
    if (!transform) return;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(transform.inverse());
    let nearest: number | undefined,
      distance = Infinity;
    for (const i of indices) {
      const dx = px(x[i]!) - p.x,
        dy = py(y[i]!) - p.y;
      const dist = dx * dx + dy * dy;
      if (dist < distance) {
        distance = dist;
        nearest = i;
      }
    }
    setSelected(nearest);
  };
  const current = selected !== undefined && valid(x[selected]) && valid(y[selected]) ? selected : undefined;
  const title = residual
    ? "残差 · 实测减模型"
    : parity
      ? "一致性 · 实测对模型"
      : canCompare
        ? "实测与模型"
        : histogram
          ? "实测直方图"
          : "实测数据";
  return (
    <section className="pub-chart">
      <div className="pub-chart-controls">
        {canCompare && (
          <div role="group" aria-label="图表视图" className="qutip-engine">
            {(
              [
                ["overlay", "实测与模型"],
                ["residual", "残差"],
                ["parity", "一致性图"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                aria-pressed={mode === id}
                onClick={() => {
                  setMode(id);
                  setSelected(undefined);
                }}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {uncertainty && !residual && (
          <label>
            <input type="checkbox" checked={errors} onChange={e => setErrors(e.target.checked)} /> 实测误差棒
          </label>
        )}
      </div>
      <figure aria-label={title}>
        <figcaption>{title}</figcaption>
        <div className="pub-legend">
          <span>
            <i className={histogram ? "pub-bin-key" : "pub-dot"} />
            {heldout ? "校准点" : repeat ? "复测实测" : histogram ? "分箱实测" : "论文实测"}
          </span>
          {heldout && (
            <span>
              <i className="pub-diamond" />
              留出点
            </span>
          )}
          {withLine && (
            <span>
              <i className="pub-line" />
              {modelName}
            </span>
          )}
          {parity && (
            <span>
              <i className="pub-dash" />
              实测 = 模型
            </span>
          )}
          {residual && (
            <span>
              <i className="pub-dash" />
              零偏差
            </span>
          )}
        </div>
        <svg
          viewBox="0 0 690 350"
          role="img"
          tabIndex={0}
          aria-label={title + "，左右方向键逐点查看"}
          onPointerMove={pickAt}
          onKeyDown={e => {
            if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
            e.preventDefault();
            const idx = current === undefined ? -1 : indices.indexOf(current);
            const next = Math.max(0, Math.min(indices.length - 1, idx + (e.key === "ArrowRight" ? 1 : -1)));
            setSelected(indices[next]);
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
          {histogram && <path d={pointPath.measured.join("")} className="pub-bin" />}
          {model && <path d={model} className="pub-model" />}
          {showErrors && <path d={bars.join("")} className="pub-errors" />}
          {!histogram && <path d={pointPath.measured.join("")} className="pub-observed" />}
          <path d={pointPath.holdout.join("")} className="pub-heldout" />
          {current !== undefined && <circle cx={px(x[current]!)} cy={py(y[current]!)} r="6.5" className="pub-cursor" />}
          <text textAnchor="middle" x={(left + right) / 2} y={bottom + 46}>
            {axis(parity ? "模型" : trace.x_label, parity ? trace.y_unit : trace.x_unit)}
          </text>
        </svg>
        {histogram && !suppliedEdges && !trace.bin_width && <small>分箱边界取相邻箱中心的中点。</small>}
        {current !== undefined && (
          <div className="pub-inspect">
            {roleLabel(c.role?.[current])} · {numeric(trace.x[current])} {trace.x_unit}
            {" · 实测 "}
            {numeric(trace.y[current])} {displayYUnit}
            {valid(c.simulation?.[current]) && ` · 模型 ${numeric(c.simulation[current])} ${displayYUnit}`}
            {valid(c.residual?.[current]) && ` · 残差 ${numeric(c.residual[current])} ${displayYUnit}`}
          </div>
        )}
      </figure>
    </section>
  );
}
