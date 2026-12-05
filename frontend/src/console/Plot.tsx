import { useLayoutEffect, useId, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { cyan } from "./model";

export type Series = {
  name: string;
  x: number[];
  y: number[];
  color: string;
  dots?: boolean;
  step?: boolean;
};
type Props = {
  series: Series[];
  title: string;
  xLabel: string;
  yLabel: string;
  height?: number;
  selected?: number;
  onSelect?: (index: number) => void;
  gate?: [number, number];
  area?: boolean;
  equalScale?: boolean;
  rangeX?: [number, number];
  rangeY?: [number, number];
  vectors?: boolean;
  fill?: boolean;
};
function bounds(values: number[], pad: number): [number, number] {
  const finite = values.filter(Number.isFinite);
  if (!finite.length) return [-1, 1];
  const min = Math.min(...finite),
    max = Math.max(...finite);
  const margin = max === min ? Math.max(0.05, Math.abs(min) * 0.08) : (max - min) * pad;
  return [min - margin, max + margin];
}
function ticks(lo: number, hi: number, count: number) {
  const rough = (hi - lo) / count,
    base = 10 ** Math.floor(Math.log10(rough));
  const step = base * ([1, 2, 2.5, 5, 10].find((k) => k * base >= rough * 0.999999) || 10);
  return Array.from(
    { length: Math.ceil((hi - lo) / step) + 1 },
    (_, i) => (Math.ceil(lo / step - 1e-8) + i) * step,
  )
    .filter((v) => v <= hi + step * 1e-8)
    .map((v) => ({
      value: v,
      label:
        Math.abs(v) >= 1e5 || (Math.abs(v) > 1e-14 && Math.abs(v) < 0.001)
          ? v.toExponential(1)
          : Number(v.toFixed(Math.min(12, Math.max(0, -Math.floor(Math.log10(step)) + 1)))).toString(),
    }));
}
export default function Plot(props: Props) {
  const { series, title, xLabel, yLabel, selected, onSelect, gate, area, equalScale, vectors, fill } = props;
  const container = useRef<HTMLDivElement>(null),
    [width, setWidth] = useState(480);
  const [boxHeight, setBoxHeight] = useState(220);
  const height = fill ? Math.max(155, boxHeight - 19) : props.height || 193;
  const gradient = "shade" + useId().replace(/:/g, "");
  useLayoutEffect(() => {
    if (!container.current) return;
    setWidth(Math.max(160, Math.floor(container.current.clientWidth)));
    setBoxHeight(Math.floor(container.current.clientHeight));
    const observer = new ResizeObserver((entries) => {
      setWidth(Math.max(160, Math.floor(entries[0].contentRect.width)));
      setBoxHeight(Math.floor(entries[0].contentRect.height));
    });
    if (container.current) observer.observe(container.current);
    return () => observer.disconnect();
  }, []);
  const left = 50,
    right = width - 17,
    top = 15,
    bottom = height - 27;
  let [x0, x1] =
    props.rangeX ||
    bounds(
      series.flatMap((s) => s.x),
      0.015,
    );
  let [y0, y1] =
    props.rangeY ||
    bounds(
      series.flatMap((s) => s.y),
      0.12,
    );
  if (equalScale) {
    const scale = Math.max((x1 - x0) / (right - left), (y1 - y0) / (bottom - top));
    const cx = (x0 + x1) / 2,
      cy = (y0 + y1) / 2,
      hx = ((right - left) * scale) / 2,
      hy = ((bottom - top) * scale) / 2;
    x0 = cx - hx;
    x1 = cx + hx;
    y0 = cy - hy;
    y1 = cy + hy;
  }
  const sx = (v: number) => left + ((v - x0) / (x1 - x0)) * (right - left);
  const sy = (v: number) => bottom - ((v - y0) / (y1 - y0)) * (bottom - top);
  const first = series[0];
  function line(s: Series) {
    return s.y
      .map((v, i) =>
        !Number.isFinite(v)
          ? ""
          : i === 0 || !Number.isFinite(s.y[i - 1])
            ? `M${sx(s.x[i]).toFixed(2)},${sy(v).toFixed(2)}`
            : s.step
              ? `H${sx(s.x[i]).toFixed(2)}V${sy(v).toFixed(2)}`
              : `L${sx(s.x[i]).toFixed(2)},${sy(v).toFixed(2)}`,
      )
      .join(" ");
  }
  function pick(e: PointerEvent<SVGSVGElement>) {
    if (!onSelect) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left,
      y = e.clientY - rect.top;
    let best = 0,
      distance = Infinity;
    first.x.forEach((v, i) => {
      const d = (sx(v) - x) ** 2 + (equalScale ? (sy(first.y[i]) - y) ** 2 : 0);
      if (d < distance) {
        distance = d;
        best = i;
      }
    });
    onSelect(best);
  }
  return (
    <div className={"plot" + (fill ? " fill" : "")} ref={container}>
      <div className="plot-units">
        <span>{yLabel}</span>
        <span>{xLabel}</span>
      </div>
      <svg
        role="img"
        aria-label={title}
        viewBox={`0 0 ${width} ${height}`}
        height={height}
        onPointerDown={pick}
        className={onSelect ? "pickable" : ""}
      >
        <title>{title}</title>
        <defs>
          <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={first.color} stopOpacity=".16" />
            <stop offset="1" stopColor={first.color} stopOpacity=".01" />
          </linearGradient>
          <clipPath id={gradient + "clip"}>
            <rect x={left} y={top - 1} width={right - left} height={bottom - top + 2} />
          </clipPath>
        </defs>
        {ticks(x0, x1, width < 420 ? 4 : 6).map((t) => (
          <g key={t.value}>
            <line className="gridline" x1={sx(t.value)} x2={sx(t.value)} y1={top} y2={bottom} />
            <text x={sx(t.value)} y={bottom + 17} textAnchor="middle">
              {t.label}
            </text>
          </g>
        ))}
        {ticks(y0, y1, 5).map((t) => (
          <g key={t.value}>
            <line className="gridline" x1={left} x2={right} y1={sy(t.value)} y2={sy(t.value)} />
            <text x={left - 8} y={sy(t.value) + 3} textAnchor="end">
              {t.label}
            </text>
          </g>
        ))}
        <g clipPath={`url(#${gradient}clip)`}>
          {gate && (
            <g className="gate">
              <rect x={sx(gate[0])} width={sx(gate[1]) - sx(gate[0])} y={top} height={bottom - top} />
              <path d={`M${sx(gate[0])} ${top}V${bottom} M${sx(gate[1])} ${top}V${bottom}`} />
            </g>
          )}
          {area && (
            <path
              d={line(first) + ` L${sx(first.x.at(-1)!)} ${bottom} L${sx(first.x[0])} ${bottom} Z`}
              fill={`url(#${gradient})`}
            />
          )}
          {series.map((s, n) => (
            <g key={s.name} className={"series series-" + n}>
              {s.dots ? (
                s.x.map((x, i) => <circle key={i} cx={sx(x)} cy={sy(s.y[i])} r="2.9" fill={s.color} />)
              ) : (
                <path
                  d={line(s)}
                  fill="none"
                  stroke={s.color}
                  strokeWidth="2.2"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              )}
              {vectors && <circle cx={sx(s.x.at(-1)!)} cy={sy(s.y.at(-1)!)} r="4" fill={s.color} />}
            </g>
          ))}
          {selected !== undefined &&
            first.x[selected] !== undefined &&
            Number.isFinite(first.y[selected]) && (
              <g>
                {!equalScale && (
                  <line
                    x1={sx(first.x[selected])}
                    x2={sx(first.x[selected])}
                    y1={top}
                    y2={bottom}
                    stroke={cyan}
                    opacity=".6"
                    strokeDasharray="3 4"
                  />
                )}
                <circle
                  cx={sx(first.x[selected])}
                  cy={sy(first.y[selected])}
                  r="7"
                  fill={first.color}
                  opacity=".19"
                />
                <circle
                  cx={sx(first.x[selected])}
                  cy={sy(first.y[selected])}
                  r="3.5"
                  fill={first.color}
                  stroke="#122227"
                  strokeWidth="1.2"
                />
              </g>
            )}
        </g>
      </svg>
    </div>
  );
}
export function Legend({ items }: { items: { name: string; color: string }[] }) {
  return (
    <div className="legend">
      {items.map((item) => (
        <span key={item.name}>
          <i style={{ background: item.color }} />
          {item.name}
        </span>
      ))}
    </div>
  );
}
