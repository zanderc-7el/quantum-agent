import { useEffect, useState } from "react";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import { cellEdges, numeric } from "./PublicationChart";

interface Grid {
  id: string;
  x: number[];
  x_label: string;
  x_unit: string;
  axis_label: string;
  axis_unit: string;
  y_label: string;
  y_unit: string;
  rows: { id: string; coordinate: number; y: (number | null)[] }[];
}
const palette = ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"];
function cellColor(value: number, lo: number, hi: number) {
  const t = Math.max(0, Math.min(1, (value - lo) / (hi - lo || 1))) * (palette.length - 1);
  const i = Math.min(Math.floor(t), palette.length - 2);
  const rgb = [1, 3, 5].map(pos => {
    const channel = (color: string) => parseInt(color.slice(pos, pos + 2), 16);
    return Math.round(channel(palette[i]) * (1 - (t - i)) + channel(palette[i + 1]) * (t - i));
  });
  return "rgb(" + rgb.join(",") + ")";
}
function labels(values: number[], n: number) {
  return Array.from(new Set(Array.from({ length: n }, (_, i) => Math.round((i * (values.length - 1)) / (n - 1))))).map(
    i => values[i],
  );
}

export default function PublicationGrid({
  gridId,
  curveId,
  gateway,
  onSelect,
}: {
  gridId?: string;
  curveId?: string;
  gateway: WorkspaceGateway;
  onSelect: (id: string) => void;
}) {
  const [open, setOpen] = useState("");
  const [grid, setGrid] = useState<Grid>();
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  // Keep the grid visible while a clicked row's individual curve is loading.
  const activeId = gridId ?? (grid?.rows.some(r => r.id === curveId) ? grid.id : undefined);
  useEffect(() => {
    if (!activeId || open !== activeId || grid?.id === activeId) return;
    let live = true;
    setError("");
    gateway
      .get<Grid>("/science/qutip/publications/grids/" + encodeURIComponent(activeId))
      .then(result => {
        if (live) setGrid(result);
      })
      .catch(err => {
        if (live) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      live = false;
    };
  }, [activeId, open, grid?.id, gateway, retry]);
  if (!activeId) return null;
  const shown = open === activeId;
  return (
    <section className="pub-sweep" aria-label="二维实测扫描">
      <button aria-expanded={shown} onClick={() => setOpen(shown ? "" : activeId)}>
        功率 × 时长热图
      </button>
      {shown &&
        (grid?.id === activeId ? (
          <Heatmap grid={grid} curveId={curveId} onSelect={onSelect} />
        ) : error ? (
          <p role="alert" className="science-error">
            {error} <button onClick={() => setRetry(v => v + 1)}>重新加载热图</button>
          </p>
        ) : (
          <p role="status">正在读取扫描矩阵…</p>
        ))}
    </section>
  );
}
function Heatmap({ grid, curveId, onSelect }: { grid: Grid; curveId?: string; onSelect: (id: string) => void }) {
  const power = grid.rows.map(r => r.coordinate),
    xe = cellEdges(grid.x),
    ye = cellEdges(power);
  const x = (t: number) => 72 + ((t - xe[0]) / (xe[xe.length - 1] - xe[0])) * 530;
  const y = (t: number) => 250 - ((t - ye[0]) / (ye[ye.length - 1] - ye[0])) * 210;
  let lo = Infinity,
    hi = -Infinity;
  for (const row of grid.rows)
    for (const v of row.y)
      if (v != null && Number.isFinite(v)) {
        lo = Math.min(lo, v);
        hi = Math.max(hi, v);
      }
  return (
    <figure className="pub-heatmap">
      <figcaption>
        {grid.axis_label} × {grid.x_label} · {grid.y_label}
      </figcaption>
      <svg viewBox="0 0 635 309" role="img" aria-label="功率与脉冲时长实测热图">
        <text x="72" y="23">
          {grid.axis_label} · {grid.axis_unit}
        </text>
        {grid.rows.map((row, j) => (
          <g key={row.id} onClick={() => onSelect(row.id)} data-curve={row.id}>
            {row.y.map((v, i) => (
              <rect
                key={i}
                x={x(xe[i])}
                y={y(ye[j + 1])}
                width={x(xe[i + 1]) - x(xe[i])}
                height={y(ye[j]) - y(ye[j + 1])}
                fill={v == null ? "var(--science-line)" : cellColor(v, lo, hi)}
              >
                <title>
                  {numeric(row.coordinate)} {grid.axis_unit} · {numeric(grid.x[i])} {grid.x_unit} ·{" "}
                  {v == null ? "缺点" : v + " " + grid.y_unit}
                </title>
              </rect>
            ))}
            {row.id === curveId && (
              <rect
                fill="none"
                stroke="white"
                strokeWidth="1.5"
                strokeDasharray="5 3"
                x={72}
                y={y(ye[j + 1])}
                width={530}
                height={y(ye[j]) - y(ye[j + 1])}
              />
            )}
          </g>
        ))}
        {labels(grid.x, 5).map(v => (
          <text key={v} x={x(v)} y={270} textAnchor="middle">
            {numeric(v)}
          </text>
        ))}
        {labels(power, 6).map(v => (
          <text key={v} x={64} y={y(v) + 4} textAnchor="end">
            {numeric(v)}
          </text>
        ))}
        <text x={337} y={296} textAnchor="middle">
          {grid.x_label} · {grid.x_unit}
        </text>
      </svg>
      <div className="qutip-color-scale">
        <span>{numeric(lo)}</span>
        <i style={{ background: "linear-gradient(90deg," + palette.join(",") + ")" }} />
        <span>{numeric(hi)}</span>
        <span>
          {grid.y_label} · {grid.y_unit}
        </span>
      </div>
      <label className="science-field">
        <span>热图功率切片</span>
        <select value={curveId} onChange={e => onSelect(e.target.value)}>
          {grid.rows.map(row => (
            <option key={row.id} value={row.id}>
              {numeric(row.coordinate)} {grid.axis_unit}
            </option>
          ))}
        </select>
      </label>
    </figure>
  );
}
