import { useState } from "react";
import { carrierWindow, finitePulseValue, overviewCarrier, pulseNumber, wavePoints } from "../lib/pulseWaveform";
import type { DisplayPulse } from "../lib/pulseWaveform";
import AnnotatedPulseChart, { type PulseFigureParameters } from "./AnnotatedPulseChart";

type GlyphProps = {
  pulse: DisplayPulse;
  x: number;
  y: number;
  width: number;
  height: number;
  amplitudeScale?: number;
  startNs?: number;
  endNs?: number;
  overview?: boolean;
};

/** y is the zero line; all envelope and carrier paths use the same scale. */
export function PulseGlyph({
  pulse,
  x,
  y,
  width,
  height,
  amplitudeScale,
  startNs = 0,
  endNs = pulse.durationNs,
  overview = false,
}: GlyphProps) {
  if (!(width > 0 && height > 0 && endNs > startNs)) return null;
  const display = overview ? overviewCarrier(pulse, width) : { pulse, mode: "numerical" };
  // Supersample small timeline glyphs so tightly spaced peaks stay rounded.
  const points = wavePoints(display.pulse, startNs, endNs, overview ? Math.max(32, 2 * width) : width);
  if (!points.every(pt => finitePulseValue(pt.envelope))) return null;
  const scale = amplitudeScale || Math.abs(pulse.amplitude ?? 0) || 1;
  const values = (key: "carrier" | "envelope", negative = false) =>
    points.map(pt => {
      const val = key === "carrier" ? pt.carrier! : Math.abs(pt.envelope!) * (negative ? -1 : 1);
      return [Number((x + pt.u * width).toFixed(3)), Number((y - ((val / scale) * height) / 2).toFixed(3))].join(",");
    });
  const top = values("envelope"),
    bottom = values("envelope", true);
  return (
    <g className="pw-glyph" aria-hidden="true" pointerEvents="none">
      <polygon className="pw-band" points={[...top, ...[...bottom].reverse()].join(" ")} />
      <polyline className="pw-envelope" points={top.join(" ")} />
      <polyline className="pw-envelope" points={bottom.join(" ")} />
      {points[0].carrier !== undefined && (
        <polyline className="pw-carrier" data-carrier-mode={display.mode} points={values("carrier").join(" ")} />
      )}
    </g>
  );
}

export function SequenceWaveLegend() {
  return (
    <div className="pw-key">
      <span>
        <i />
        包络
      </span>
      <span>
        <i />
        载波示意
      </span>
      <span>各通道幅度归一化</span>
    </div>
  );
}

export default function PulseWaveform({
  pulse,
  source,
  parameters,
}: {
  pulse: DisplayPulse;
  source: string;
  parameters: PulseFigureParameters;
}) {
  const [position, setPosition] = useState(0.5);
  if (!(Number.isFinite(pulse.durationNs) && pulse.durationNs > 0)) return null;
  const { start, end } = carrierWindow(pulse, position);
  const zoomed = end - start < pulse.durationNs * (1 - 1e-12);
  const hasShape =
    ["DC", "square", "gaussian", "cosine"].includes(pulse.shape ?? "") && finitePulseValue(pulse.amplitude);
  const hasCarrier = hasShape && finitePulseValue(pulse.frequencyHz) && finitePulseValue(pulse.phaseRad);
  const fullMax = Math.abs(pulse.amplitude ?? 0);
  const illustrative = overviewCarrier(pulse, 587).mode === "illustrative";
  const carrierParameters: PulseFigureParameters = {
    ...parameters,
    frequencyHz: pulse.frequencyHz,
    phase:
      finitePulseValue(pulse.phaseRad) && parameters.phaseUnit === "deg"
        ? (pulse.phaseRad * 180) / Math.PI
        : pulse.phaseRad,
  };
  const draw = (a: number, b: number, name: string, overview = false) => (
    <AnnotatedPulseChart
      width={680}
      height={104}
      label={name}
      parameters={overview ? parameters : carrierParameters}
      numerical={!overview}
    >
      <line className="pw-axis" x1="69" x2="656" y1="42" y2="42" />
      <text x="60" y="17" textAnchor="end">
        {fullMax > 0 ? pulseNumber(fullMax) : "0"}
      </text>
      <text x="60" y="46" textAnchor="end">
        0
      </text>
      {fullMax > 0 && (
        <text x="60" y="76" textAnchor="end">
          {pulseNumber(-fullMax)}
        </text>
      )}
      <PulseGlyph pulse={pulse} x={69} y={42} width={587} height={60} startNs={a} endNs={b} overview={overview} />
      {[0, 0.25, 0.5, 0.75, 1].map(f => (
        <text key={f} x={69 + 587 * f} y="99" textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"}>
          {pulseNumber(a + (b - a) * f)}
        </text>
      ))}
    </AnnotatedPulseChart>
  );
  return (
    <section className="pw-detail" aria-label="所选脉冲的包络与载波">
      <header>
        <strong>{pulse.label} · 包络与载波</strong>
        <span>{source}</span>
      </header>
      {hasShape ? (
        <>
          <div className="pw-key">
            <span>
              <i />
              包络 ±|A(t)|
            </span>
            <span>
              <i />
              {illustrative ? "载波示意" : "按参数计算的载波"}
            </span>
            <span>幅度 (a.u.) · 相对包络起点 (ns)</span>
          </div>
          {draw(0, pulse.durationNs, "全脉宽包络与载波", true)}
          {hasCarrier && zoomed && (
            <div className="pw-inset">
              <div>
                <strong>数值载波局部 · 4 个周期</strong>
                <label>
                  位置{" "}
                  <select
                    aria-label="载波局部位置"
                    value={position}
                    onChange={e => setPosition(Number(e.target.value))}
                  >
                    <option value={0}>起点</option>
                    <option value={0.5}>中部</option>
                    <option value={1}>末端</option>
                  </select>
                </label>
              </div>
              {draw(start, end, "局部放大的载波与包络")}
            </div>
          )}
          {!hasCarrier && (
            <p>
              {!finitePulseValue(pulse.frequencyHz) && "载波频率未提供。"}
              {!finitePulseValue(pulse.phaseRad) && "起点相位未提供，示意取 0°。"}
            </p>
          )}
        </>
      ) : (
        <p>该分段未提供可绘制的包络形状或幅度。</p>
      )}
    </section>
  );
}
