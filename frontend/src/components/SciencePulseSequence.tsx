import { useId } from "react";
import type { ScienceInput } from "../lib/scienceGateway";
import { finite, formatScience, pulseEdges } from "../lib/scienceModels";
import PulseWaveform, { PulseGlyph, SequenceWaveLegend } from "./PulseWaveform";
import AnnotatedPulseChart, { type PulseFigureParameters } from "./AnnotatedPulseChart";

interface Props {
  input: ScienceInput;
  selected: string;
  zoom: boolean;
  onSelect: (id: string) => void;
}

// The workbench edits a target model. ADC is a receiving window, with no
// independent output amplitude or phase in the model.
export default function SciencePulseSequence({ input, selected, zoom, onSelect }: Props) {
  const clip = useId();
  const {
    durationNs: w,
    xyGapNs: gap,
    delayNs: delay,
    readoutDurationNs: ro,
    acquisitionDurationNs: adc,
    acquisitionDelayNs: lag,
  } = input;
  if (![w, gap, delay, ro, adc, lag].every(n => finite(n) && n >= 0) || !w || !ro || !adc) {
    return <p className="science-note">填入 XY 脉宽、读出脉宽和采集窗口后可查看时序。</p>;
  }
  const edges = pulseEdges({
    xyWidthNs: w,
    gapNs: gap,
    readoutStartNs: delay + 2 * w + gap,
    readoutWidthNs: ro,
    captureDelayNs: lag,
  });
  const rows = [
    ...edges.xy.map(([s, e], i) => ({ id: `XY${i + 1}`, start: delay + s, end: delay + e, y: 83 })),
    { id: "Read in", start: edges.readIn[0], end: edges.readIn[1], y: 181 },
    { id: "Read out", start: edges.readOut[0], end: edges.readOut[0] + adc, y: 230 },
  ];
  function pulse(r: (typeof rows)[number]) {
    const read = r.id === "Read in";
    const phase = read ? input.readoutPhaseDeg : input.phaseDeg;
    return {
      label: r.id,
      readout: read,
      amplitude: read ? input.readoutAmplitude : input.amplitude,
      frequencyHz: read ? input.readoutFrequencyHz : input.frequencyHz,
      durationNs: r.end - r.start,
      shape: read ? "square" : input.shape,
      sigmaNs: read ? undefined : input.sigmaNs,
      phaseRad: finite(phase) ? (phase * Math.PI) / 180 : null,
    };
  }
  const chosen = rows.find(r => r.id === selected);
  const adcSelected = selected === "Read out";
  const xySelected = selected.startsWith("XY");
  const parameters: PulseFigureParameters | undefined = chosen && {
    label: chosen.id,
    channel: xySelected ? "XY" : adcSelected ? "Read out" : "Read in",
    amplitude: adcSelected ? null : xySelected ? input.amplitude : input.readoutAmplitude,
    frequencyHz: xySelected ? input.frequencyHz : input.readoutFrequencyHz,
    widthNs: chosen.end - chosen.start,
    phase: adcSelected ? null : xySelected ? input.phaseDeg : input.readoutPhaseDeg,
    phaseUnit: "deg",
  };
  const xmin = zoom ? delay : 0;
  const xmax = zoom ? rows[1].end + Math.max(w * 0.15, gap) : Math.max(rows[2].end, rows[3].end);
  const x = (t: number) => 108 + ((t - xmin) / (xmax - xmin)) * 694;
  const fromClockTick = Math.floor(xmin / 5);
  const clockReadable = x(5) - x(0) >= 1.5;
  // When the 10 ns reference is too dense to resolve, draw its occupied band.
  const clockPath = clockReadable
    ? Array.from({ length: Math.ceil((xmax - xmin) / 5) + 2 }, (_, i) => {
        const t = (fromClockTick + i) * 5,
          y = (fromClockTick + i) % 2 === 0 ? 26 : 40;
        return i === 0 ? `M ${x(t)} ${y}` : `H ${x(t)} V ${y}`;
      }).join(" ")
    : undefined;
  return (
    <>
      <AnnotatedPulseChart
        className="science-timing"
        width={850}
        height={286}
        label="脉冲时序，点选脉冲编辑"
        parameters={parameters}
      >
        <defs>
          <clipPath id={clip}>
            <rect x="108" y="12" width="694" height="243" />
          </clipPath>
        </defs>
        {["CLK", "XY", "Z", "Read in", "Read out"].map((name, i) => (
          <g key={name}>
            <text x="14" y={38 + i * 49}>
              {name}
            </text>
            <line x1="108" x2="802" y1={34 + i * 49} y2={34 + i * 49} className="science-grid" />
          </g>
        ))}
        <g clipPath={`url(#${clip})`}>
          {clockPath ? (
            <path d={clockPath} fill="none" stroke="#6a899e" strokeWidth="1.2" />
          ) : (
            <rect x="108" width="694" y="27" height="12" fill="#6a899e" opacity=".45" />
          )}
          <line x1="108" x2="802" y1="132" y2="132" stroke="#cc943c" strokeWidth="2" />
          {rows
            .filter(r => r.end >= xmin && r.start <= xmax)
            .map(r => {
              const width = x(r.end) - x(r.start),
                active = r.id === selected;
              return (
                <g
                  key={r.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`选择 ${r.id}`}
                  aria-pressed={active}
                  onClick={() => onSelect(r.id)}
                  onKeyDown={e => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelect(r.id);
                    }
                  }}
                >
                  <title>
                    {r.id}：{formatScience(r.start)}–{formatScience(r.end)} ns
                  </title>
                  <rect
                    x={x(r.start)}
                    y={r.y - 20}
                    width={Math.max(1, width)}
                    height="40"
                    rx="2"
                    fill="currentColor"
                    fillOpacity={active ? 0.06 : 0}
                    stroke={active ? "currentColor" : "none"}
                    strokeOpacity=".45"
                    strokeDasharray="3 3"
                  />
                  {r.id === "Read out" ? (
                    <rect
                      x={x(r.start)}
                      y={r.y - 7}
                      width={width}
                      height="14"
                      fill="#439b89"
                      fillOpacity=".33"
                      stroke="#439b89"
                    />
                  ) : (
                    <PulseGlyph overview pulse={pulse(r)} x={x(r.start)} y={r.y} width={width} height={34} />
                  )}
                </g>
              );
            })}
        </g>
        {[0, 0.25, 0.5, 0.75, 1].map(t => (
          <text key={t} x={108 + t * 694} y="274" textAnchor="middle">
            {formatScience(xmin + t * (xmax - xmin))} ns
          </text>
        ))}
      </AnnotatedPulseChart>
      <SequenceWaveLegend />
      <div className="science-segment-picks">
        {rows.map(r => (
          <button
            key={r.id}
            aria-pressed={r.id === selected}
            className={r.id === selected ? "active" : ""}
            onClick={() => onSelect(r.id)}
          >
            {r.id}
            <small>
              {formatScience(r.start)}–{formatScience(r.end)} ns
            </small>
          </button>
        ))}
      </div>
      {chosen && parameters && !adcSelected && (
        <PulseWaveform pulse={pulse(chosen)} parameters={parameters} source="配置重建 · 目标模型" />
      )}
    </>
  );
}
