import { useState } from "react";
import { finite, type PlotSeries } from "../lib/scienceModels";
import { plotAxis } from "../lib/sciencePlotAxis";

// Both traces use the frozen scan coordinates. A missing readout calibration
// leaves model population and measured ADC in distinct physical quantities.
function extent(series: PlotSeries[], axis: "x" | "y") {
  let low = Infinity, high = -Infinity;
  for (const trace of series) {
    for (const value of trace[axis]) {
      if (!finite(value)) continue;
      low = Math.min(low, value);
      high = Math.max(high, value);
    }
  }
  if (!finite(low)) return [0, 1] as const;
  const pad = high === low ? Math.max(Math.abs(low) * 0.05, 1e-12) : 0;
  return [low - pad, high + pad] as const;
}

export default function NativeObservableChart({ observed, simulated, cursor, onPoint, xLabel }: {
  observed: PlotSeries[];
  simulated: PlotSeries[];
  cursor?: number;
  onPoint?: (index: number) => void;
  xLabel?: string;
}) {
  const [hover, setHover] = useState<number>();
  const traces = [...observed, ...simulated];
  const samples = traces[0]?.x ?? [];
  if (!samples.length) return null;
  const [xmin, xmax] = extent(traces, "x");
  const [leftMin, leftMax] = extent(observed, "y");
  const modelRange = extent(simulated, "y");
  const [rightMin, rightMax] = simulated[0]?.yUnit === "概率" && modelRange[0] >= 0 && modelRange[1] <= 1
    ? [0, 1] : modelRange;
  const xAxis = plotAxis(xmin, xmax, traces[0].xUnit);
  const leftAxis = plotAxis(leftMin, leftMax, observed[0]?.yUnit);
  const rightAxis = plotAxis(rightMin, rightMax, simulated[0]?.yUnit);
  const left = 94, right = 706, top = 38, bottom = 244;
  const px = (x: number) => left + (right - left) * (x - xmin) / (xmax - xmin);
  const py = (y: number, model: boolean) => bottom - (bottom - top) *
    (model ? (y - rightMin) / (rightMax - rightMin) : (y - leftMin) / (leftMax - leftMin));
  const index = hover ?? cursor;
  const selectedX = index === undefined ? undefined : samples[index];
  const colors = ["#078ca2", "#9765ca"];
  const color = (i: number) => i < observed.length ? colors[i % colors.length] : "#d77f20";
  const label = "独立复测与 QuTiP 预测";
  const xDescription = [xLabel ?? "扫描坐标", xAxis.unit].filter(Boolean).join(" / ");
  const positions = samples.map((x, i) => ({ x, i })).filter(p => finite(p.x)).sort((a,b) => a.x - b.x);
  return (
    <figure className="science-plot" data-chart="native-observable-overlay">
      <figcaption>{label}</figcaption>
      <svg viewBox="0 0 800 303" role="img" aria-label={label} tabIndex={0}
        onMouseLeave={() => setHover(undefined)}
        onKeyDown={event => {
          if (!positions.length) return;
          const at = positions.findIndex(p => p.i === index);
          if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
            event.preventDefault();
            const next = at < 0 ? 0 : Math.min(positions.length - 1, Math.max(0, at + (event.key === "ArrowLeft" ? -1 : 1)));
            setHover(positions[next].i);
          } else if (event.key === "Enter" && index !== undefined) onPoint?.(index);
        }}>
        <text x={left} y={23}>实测 / {leftAxis.unit}</text>
        <text x={right} y={23} textAnchor="end">QuTiP · {simulated[0]?.name} / {rightAxis.unit}</text>
        {[0, 0.25, 0.5, 0.75, 1].map(t => {
          const y = bottom - t * (bottom - top);
          return <g key={t}>
            <line x1={left} x2={right} y1={y} y2={y} className="science-grid" />
            <text x={left - 8} y={y + 4} textAnchor="end">{leftAxis.format(leftMin + t * (leftMax - leftMin))}</text>
            <text x={right + 8} y={y + 4}>{rightAxis.format(rightMin + t * (rightMax - rightMin))}</text>
            <text x={left + t * (right-left)} y={bottom + 20} textAnchor="middle">{xAxis.format(xmin + t * (xmax - xmin))}</text>
          </g>;
        })}
        {traces.map((trace, n) => {
          const model = n >= observed.length;
          let path = "", connected = false;
          const markers = trace.x.map((x, i) => {
            const y = trace.y[i];
            if (!finite(y) || !finite(x)) { connected = false; return null; }
            const cx = px(x), cy = py(y, model);
            path += `${connected ? "L" : "M"}${cx},${cy} `;
            connected = true;
            return !model || trace.x.length === 1 || x === selectedX
              ? <circle key={i} cx={cx} cy={cy} r={x === selectedX ? 4.5 : 2.7} fill={color(n)} /> : null;
          });
          return <g key={trace.name} data-series={model ? "model" : "measured"}>
            {model && <path d={path} fill="none" stroke={color(n)} strokeWidth={2.3} />}{markers}
          </g>;
        })}
        {finite(selectedX) && <line x1={px(selectedX)} x2={px(selectedX)} y1={top} y2={bottom} className="science-cursor" />}
        {positions.map(({x, i}, k) => {
          const start = k ? (px(positions[k - 1].x) + px(x)) / 2 : left;
          const end = k + 1 < positions.length ? (px(x) + px(positions[k + 1].x)) / 2 : right;
          const tooltip = [`${xAxis.format(x)} ${xAxis.unit}`, ...traces.map(s => {
            const y = s.y[i];
            return `${s.name} ${finite(y) ? Number(y.toPrecision(6)) : "—"} ${s.yUnit}`;
          })].join(" · ");
          return <rect key={i} x={start} y={top} width={end-start} height={bottom-top} fill="transparent"
            onMouseEnter={() => setHover(i)} onClick={() => onPoint?.(i)}><title>{tooltip}</title></rect>;
        })}
        <text x={(left + right) / 2} y={290} textAnchor="middle">{xDescription}</text>
      </svg>
      <div className="science-legend">{traces.map((s, n) => <span key={s.name}>
        <i style={{ background: color(n), ...(n < observed.length ? { width: 7, height: 7, borderRadius: "50%" } : {}) }} />
        {n < observed.length ? "左轴" : "右轴"} · {s.name}
      </span>)}</div>
    </figure>
  );
}
