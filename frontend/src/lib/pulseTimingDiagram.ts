import type { PulsePreviewSegment } from "./manualPulsePreview.ts";

export const timingTracks = [
  { channel: "XY", label: "XY 驱动", key: "xy" },
  { channel: "Wait", label: "自由等待", key: "wait" },
  { channel: "Read in", label: "读出发射", key: "read" },
  { channel: "Read out", label: "ADC 采样", key: "adc" },
] as const;

export const finiteTiming = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);
export const timingNumber = (value: number) =>
  Number(value.toPrecision(7)).toLocaleString("en-US", { maximumSignificantDigits: 7, useGrouping: false });
export function timingUnit(spanS: number) {
  if (Math.abs(spanS) >= 1e-3) return { name: "ms", scale: 1e3 };
  if (Math.abs(spanS) >= 1e-6) return { name: "µs", scale: 1e6 };
  return { name: "ns", scale: 1e9 };
}
export function timingDuration(seconds: unknown) {
  if (!finiteTiming(seconds)) return "未记录";
  const unit = timingUnit(seconds);
  return timingNumber(seconds * unit.scale) + " " + unit.name;
}
export function validTimingSegment(segment: PulsePreviewSegment) {
  return (
    timingTracks.some(track => track.channel === segment.channel) &&
    finiteTiming(segment.startS) &&
    finiteTiming(segment.durationS) &&
    segment.durationS >= 0 &&
    Number.isFinite(segment.startS + segment.durationS)
  );
}
export function timingWindow(segments: PulsePreviewSegment[], originS: number, focus?: PulsePreviewSegment) {
  if (!finiteTiming(originS) || !segments.length) return undefined;
  const starts = segments.map(s => s.startS - originS);
  const ends = segments.map(s => s.startS - originS + s.durationS);
  const lo = Math.min(0, ...starts),
    hi = Math.max(0, ...ends);
  if (!(hi > lo)) return undefined;
  if (!focus || focus.durationS <= 0) return { lo, hi };
  const start = focus.startS - originS,
    pad = focus.durationS * 0.15;
  return { lo: Math.max(lo, start - pad), hi: Math.min(hi, start + focus.durationS + pad) };
}
/** Effective envelope edges are either explicit in the plan or span an entire unbuffered readout segment. */
export function timingEnvelope(segment: PulsePreviewSegment) {
  let start = segment.envelopeStartS;
  let width = segment.envelopeDurationS;
  if (segment.channel === "Read in") {
    start ??= segment.startS;
    width ??= segment.durationS;
  }
  if (!finiteTiming(start) || !finiteTiming(width) || width < 0) return undefined;
  const end = start + width;
  if (start < segment.startS - 1e-15 || end > segment.startS + segment.durationS + 1e-15) return undefined;
  return { start, end };
}
export function timingSegmentName(segment: PulsePreviewSegment) {
  if (segment.channel === "XY" && segment.amplitude === 0) return segment.label + " · 零幅";
  return segment.label;
}
