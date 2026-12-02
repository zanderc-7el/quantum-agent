import { useEffect, useRef, useState, type ReactNode } from "react";
import { finitePulseValue, pulseNumber } from "../lib/pulseWaveform";

export interface PulseFigureParameters {
  label: string;
  amplitude?: number | null;
  frequencyHz?: number | null;
  widthNs?: number | null;
  phase?: number | null;
  phaseUnit: "deg" | "rad";
  channel?: "XY" | "Read in" | "Read out" | "Wait";
}

function frequency(value: number) {
  const hz = Math.abs(value);
  const [divisor, unit] =
    hz >= 1e9
      ? ([1e9, "GHz"] as const)
      : hz >= 1e6
        ? ([1e6, "MHz"] as const)
        : hz >= 1e3
          ? ([1e3, "kHz"] as const)
          : ([1, "Hz"] as const);
  return `${pulseNumber(value / divisor)} ${unit}`;
}

function readings(p: PulseFigureParameters, numerical: boolean) {
  const missing = p.channel === "Wait" ? "不适用" : "未提供";
  const format = (value: unknown, unit: string) => (finitePulseValue(value) ? pulseNumber(value || 0) + unit : missing);
  const adc = p.channel === "Read out";
  return [
    ["幅度", format(p.amplitude, " a.u.")],
    [
      adc ? "读出参考频率" : numerical ? "数值载波频率" : "频率",
      finitePulseValue(p.frequencyHz) ? frequency(p.frequencyHz) : missing,
    ],
    [adc ? "采集窗宽" : p.channel === "Wait" ? "等待时长" : numerical ? "整段脉宽" : "脉宽", format(p.widthNs, " ns")],
    [adc ? "回波初相" : numerical ? "包络起点初相" : "初相", format(p.phase, p.phaseUnit === "deg" ? "°" : " rad")],
  ];
}

interface Props {
  width: number;
  height: number;
  label: string;
  className?: string;
  parameters?: PulseFigureParameters;
  numerical?: boolean;
  onMouseLeave?: () => void;
  children: ReactNode;
}

// Reserve space inside the SVG. Keep text at screen size even when the same
// diagram is shown in the narrow blueprint inspector or a full-width dialog.
export default function AnnotatedPulseChart({
  width,
  height,
  label,
  className,
  parameters,
  numerical = false,
  onMouseLeave,
  children,
}: Props) {
  const ref = useRef<SVGSVGElement>(null);
  const [screenWidth, setScreenWidth] = useState(width);
  useEffect(() => {
    const svg = ref.current;
    if (!svg) return;
    const measure = () => {
      const measured = Math.round(svg.getBoundingClientRect().width);
      if (measured > 0) setScreenWidth(measured);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(svg);
    return () => observer.disconnect();
  }, []);
  const columns = screenWidth < 440 ? 2 : 4;
  const bandHeight = parameters ? (columns === 2 ? 116 : 74) : 0;
  const scale = width / screenWidth;
  const top = bandHeight * scale;
  const values = parameters ? readings(parameters, numerical) : [];
  return (
    <svg
      ref={ref}
      role="img"
      aria-label={label}
      className={className}
      onMouseLeave={onMouseLeave}
      aria-description={parameters && [parameters.label, ...values.map(v => v.join(" "))].join("，")}
      viewBox={`0 ${-top} ${width} ${height + top}`}
    >
      {parameters && (
        <g className="pw-annotation" transform={`translate(0 ${-top}) scale(${scale})`}>
          <text className="pw-param-name" x="12" y="17">
            {parameters.label}
          </text>
          {values.map(([name, value], i) => {
            const x = 12 + ((i % columns) * (screenWidth - 24)) / columns;
            const y = 36 + Math.floor(i / columns) * 42;
            return (
              <g key={name} className="pw-param" transform={`translate(${x} ${y})`}>
                <text className="pw-param-key">{name}</text>
                <text className="pw-param-value" y="20">
                  {value}
                </text>
              </g>
            );
          })}
          <path className="pw-param-rule" d={`M12 ${bandHeight - 5}H${screenWidth - 12}`} />
        </g>
      )}
      {children}
    </svg>
  );
}
