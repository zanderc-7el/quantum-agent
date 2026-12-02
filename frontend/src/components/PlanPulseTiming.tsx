import { useId, useState } from "react";
import type { PulsePreviewSegment } from "../lib/manualPulsePreview";
import { pulseNumber } from "../lib/pulseWaveform";
import type { DisplayPulse } from "../lib/pulseWaveform";
import { PulseGlyph, SequenceWaveLegend } from "./PulseWaveform";
import AnnotatedPulseChart, { type PulseFigureParameters } from "./AnnotatedPulseChart";

export function pulseFromPlan(s: PulsePreviewSegment): DisplayPulse {
  return {
    label: s.label,
    readout: s.channel === "Read in",
    amplitude: s.amplitude,
    durationNs: (s.envelopeDurationS ?? s.durationS) * 1e9,
    shape: s.shape,
    frequencyHz: s.carrier?.frequencyHz,
    phaseRad: s.carrier?.phaseAtEnvelopeStartRad,
  };
}

export function parametersFromPlan(
  segment: PulsePreviewSegment,
  segments: PulsePreviewSegment[],
): PulseFigureParameters {
  const xyIndex =
    segment.channel === "XY" ? segments.filter(s => s.channel === "XY").findIndex(s => s.id === segment.id) : -1;
  return {
    label: xyIndex >= 0 ? `XY ${xyIndex + 1} · ${segment.label}` : segment.label,
    channel: segment.channel,
    amplitude: segment.amplitude,
    frequencyHz: segment.frequencyHz,
    widthNs: (segment.envelopeDurationS ?? segment.durationS) * 1e9,
    phase: segment.phaseRad,
    phaseUnit: "rad",
  };
}

type Props = {
  segments: PulsePreviewSegment[];
  origin: number;
  selected?: PulsePreviewSegment;
  onSelect: (s: PulsePreviewSegment) => void;
  clockHz?: number | null;
  zSetting?: number | null;
};

export default function PlanPulseTiming({ segments, origin, selected, onSelect, clockHz, zSetting }: Props) {
  const [focus, setFocus] = useState(false);
  const clip = useId();
  if (!segments.length) return null;
  const xy = segments.filter(s => s.channel === "XY");
  const neighbor =
    selected?.channel === "XY" ? (xy[xy.indexOf(selected) + 1] ?? xy[xy.indexOf(selected) - 1]) : undefined;
  const shown = focus && selected ? [selected, ...(neighbor ? [neighbor] : [])] : segments;
  const min = Math.min(...shown.map(s => s.startS)),
    max = Math.max(...shown.map(s => s.startS + s.durationS));
  const margin = (max - min) * 0.035,
    left = min - margin,
    span = Math.max(1e-12, max - min + margin * 2);
  const x = (t: number) => 115 + (700 * (t - left)) / span;
  const labels = [
    "CLK",
    "XY 驱动",
    "Z 偏置",
    ...(segments.some(s => s.channel === "Wait") ? ["等待"] : []),
    "Read in · 发射",
    "Read out · ADC",
  ];
  const lane = (ch: PulsePreviewSegment["channel"]) =>
    ({ XY: "XY 驱动", "Read in": "Read in · 发射", "Read out": "Read out · ADC", Wait: "等待" })[ch];
  const yFor = (label: string) => 26 + labels.indexOf(label) * 43;
  const ticksY = labels.length * 43 + 17;
  const laneScale = (channel: PulsePreviewSegment["channel"]) =>
    Math.max(0, ...segments.filter(s => s.channel === channel).map(s => Math.abs(s.amplitude ?? 0))) || 1;
  const xyScale = laneScale("XY"),
    readScale = laneScale("Read in");
  const clockCycles = (clockHz ?? 0) * span;
  return (
    <div className="mpulse-diagram">
      <div className="mpulse-toolbar">
        <span>时间零点为读出起始沿 · ns</span>
        <button type="button" aria-pressed={focus} onClick={() => setFocus(!focus)}>
          {focus ? "查看全序列" : "放大所选脉冲及相邻段"}
        </button>
      </div>
      <AnnotatedPulseChart
        width={835}
        height={ticksY + 10}
        label="当前实际计划的脉冲与采集边沿"
        parameters={selected && parametersFromPlan(selected, segments)}
      >
        <defs>
          <clipPath id={clip}>
            <path d={`M115 2h700v${ticksY - 16}H115z`} />
          </clipPath>
        </defs>
        {labels.map(label => (
          <g key={label}>
            <text x="3" y={yFor(label) + 4}>
              {label}
            </text>
            <line x1="115" x2="815" y1={yFor(label)} y2={yFor(label)} />
          </g>
        ))}
        <text x="120" y={yFor("CLK") - 7}>
          {clockHz ? `${pulseNumber(clockHz / 1e6)} MHz` : "参考频率未提供"}
        </text>
        {clockHz != null && clockHz > 0 && clockCycles > 0 && clockCycles < 95 && (
          <path
            clipPath={`url(#${clip})`}
            className="mp-clock"
            d={Array.from({ length: Math.ceil(clockCycles * 2) + 2 }, (_, i) => {
              const half = 0.5 / clockHz,
                k = Math.floor(left / half) + i;
              return (i ? "H" : "M") + x(k * half) + (i ? "V" : " ") + (yFor("CLK") + (k % 2 === 0 ? 4 : 12));
            }).join(" ")}
          />
        )}
        <text x="120" y={yFor("Z 偏置") - 7}>
          {zSetting == null ? "维持当前偏置 · 数值未提供" : `恒定 ${pulseNumber(zSetting)} a.u.`}
        </text>
        <g clipPath={`url(#${clip})`}>
          {segments
            .filter(s => s.startS + s.durationS >= left && s.startS <= left + span)
            .map(s => {
              const y = yFor(lane(s.channel)),
                leftX = x(s.startS),
                rightX = x(s.startS + s.durationS);
              const active = s.id === selected?.id,
                envS = s.envelopeStartS ?? s.startS;
              const tx = s.channel === "XY" || s.channel === "Read in";
              return (
                <g
                  key={s.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`查看 ${s.label} ${s.id}`}
                  onClick={() => onSelect(s)}
                  onKeyDown={e => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelect(s);
                    }
                  }}
                >
                  <rect
                    className={`mp-hit ${tx ? "transmit" : "window"} ${active ? "chosen" : ""}`}
                    x={leftX}
                    y={y - 15}
                    width={Math.max(1.25, rightX - leftX)}
                    height="30"
                    rx="2"
                  />
                  {tx && (
                    <PulseGlyph
                      overview
                      pulse={pulseFromPlan(s)}
                      x={x(envS)}
                      y={y}
                      width={(700 * (s.envelopeDurationS ?? s.durationS)) / span}
                      height={26}
                      amplitudeScale={s.channel === "XY" ? xyScale : readScale}
                    />
                  )}
                  {s.channel === "XY" && rightX - leftX > 18 && (
                    <text x={(leftX + rightX) / 2} y={y - 17} textAnchor="middle">
                      {xy.indexOf(s) + 1}
                    </text>
                  )}
                  <title>
                    {s.label} · {pulseNumber((s.startS - origin) * 1e9)}–
                    {pulseNumber((s.startS + s.durationS - origin) * 1e9)} ns
                  </title>
                </g>
              );
            })}
        </g>
        {[0, 0.25, 0.5, 0.75, 1].map(f => (
          <text key={f} x={115 + 700 * f} y={ticksY} textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"}>
            {pulseNumber((left + span * f - origin) * 1e9)}
          </text>
        ))}
      </AnnotatedPulseChart>
      <SequenceWaveLegend />
    </div>
  );
}
