import type { BlochTrack, Detail, LocalState, PulseEvent, PulsePoint, Run, Stage, Wave } from "./model";

export type DrawingZoom = 1 | 2 | 4;
export type Net = "xy" | "in" | "out" | "bias";
export const zooms: DrawingZoom[] = [1, 2, 4];
export const compact = (n: number, places = 4) => Number(n.toFixed(places)).toString();
export const hasWave = (w?: Wave) => !!w?.i.some((x, k) => x !== 0 || w.q[k] !== 0);
export const pulseOf = (d?: Detail) => (d && !("incident" in d.point) ? d.point : undefined);
export const cwOf = (d?: Detail) => (d && "incident" in d.point ? d.point : undefined);
export function activeEvents(events: PulseEvent[], time: number) {
  return events.filter((e) =>
    e.durationNs ? time >= e.startNs && time < e.startNs + e.durationNs : time === e.startNs,
  );
}
export function timing(run?: Run, p?: PulsePoint) {
  const end = p ? p.readStartNs + p.readOut.i.length * p.dtNs : (run?.program?.durationNs ?? 0);
  const xs = p
    ? [
        0,
        p.xyStartNs ?? 0,
        (p.xyStartNs ?? 0) + p.xy.i.length * p.dtNs,
        p.readStartNs,
        ...p.gateNs,
        p.readStartNs + Number(run?.recipe.controls.readWidthNs),
        end,
      ]
    : [0, end];
  for (const e of p?.events ?? run?.program?.events ?? []) xs.push(e.startNs, e.startNs + e.durationNs);
  return [...new Set(xs.filter((t) => Number.isFinite(t) && t >= 0 && t <= end))].sort((a, b) => a - b);
}
// Play each protocol interval in slow motion so a long wait does not swallow a short control pulse.
export function elapsedNs(stops: number[], fraction: number) {
  if (stops.length < 2) return 0;
  const pos = Math.min(1, Math.max(0, fraction)) * (stops.length - 1),
    k = Math.min(Math.floor(pos), stops.length - 2);
  return Math.round(stops[k] + (pos - k) * (stops[k + 1] - stops[k]));
}
export function playbackFraction(stops: number[], t: number) {
  if (stops.length < 2) return 0;
  const k = stops.findIndex((v) => v > t);
  return k < 0 ? 1 : (k - 1 + (t - stops[k - 1]) / (stops[k] - stops[k - 1])) / (stops.length - 1);
}
export function stageTime(p: PulsePoint | undefined, stage: Stage) {
  if (!p) return 0;
  return stage === "record"
    ? p.gateNs[1]
    : stage === "output"
      ? Math.min(p.gateNs[0] + p.dtNs, p.gateNs[1])
      : 0;
}
export function snapshot(p: PulsePoint, targetIndex: number): LocalState | undefined {
  const real = p.rho?.real,
    imag = p.rho?.imag,
    dim = real?.length;
  if (!real || !imag || ![2, 3, 9].includes(dim)) return;
  let a = 0,
    b = 0,
    re = 0,
    im = 0;
  for (let k = 0; k < (dim === 9 ? 3 : 1); k++) {
    const i = dim === 9 ? (targetIndex ? k * 3 : k) : 0,
      j = i + (dim === 9 && !targetIndex ? 3 : 1);
    a += real[i][i];
    b += real[j][j];
    re += real[i][j];
    im += imag[i][j];
  }
  return [2 * re, -2 * im, a - b, a + b];
}
export function stateAt(track: BlochTrack | undefined, time: number, target: number) {
  if (!track?.frames.length) return;
  let i = track.frames.length - 1;
  while (i > 0 && track.frames[i][0] > time) i--;
  const frame = track.frames[i];
  return { time: frame[0], state: frame[1][target] };
}
