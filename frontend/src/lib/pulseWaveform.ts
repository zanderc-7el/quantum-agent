export interface DisplayPulse {
  label: string;
  readout?: boolean;
  amplitude?: number | null;
  frequencyHz?: number | null;
  durationNs: number;
  /** Phase of the numerical carrier at the start of this envelope. */
  phaseRad?: number | null;
  shape?: string | null;
  sigmaNs?: number | null;
}

export const finitePulseValue = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
export const pulseNumber = (n: number) =>
  Number(n.toPrecision(7)).toLocaleString("en-US", { maximumSignificantDigits: 7, useGrouping: false });

export function envelopeAt(pulse: DisplayPulse, timeNs: number): number | undefined {
  const { amplitude, durationNs, shape } = pulse;
  if (!finitePulseValue(amplitude) || !finitePulseValue(durationNs) || durationNs <= 0) return;
  if (timeNs < 0 || timeNs > durationNs) return 0;
  const u = timeNs / durationNs;
  if (shape === "DC" || shape === "square") return amplitude;
  if (shape === "cosine") return amplitude * Math.sin(Math.PI * u) ** 2;
  if (shape !== "gaussian") return;
  const sigma = pulse.sigmaNs ?? durationNs / 6;
  if (!finitePulseValue(sigma) || sigma <= 0) return;
  const edge = -0.5 * (durationNs / (2 * sigma)) ** 2;
  const at = -0.5 * ((timeNs - durationNs / 2) / sigma) ** 2;
  return amplitude * (1 - Math.expm1(at) / Math.expm1(edge));
}

export function carrierAt(pulse: DisplayPulse, timeNs: number) {
  const env = envelopeAt(pulse, timeNs);
  if (env === undefined || !finitePulseValue(pulse.frequencyHz) || !finitePulseValue(pulse.phaseRad)) return;
  return env * Math.cos(2 * Math.PI * ((timeNs * 1e-9 * pulse.frequencyHz) % 1) + pulse.phaseRad);
}

/** Choose a readable number of periods for a whole-pulse illustration.
 * The numerical inset continues to use the original pulse and time base. */
export function overviewCarrier(pulse: DisplayPulse, width: number) {
  // The reference shows about ten visible oscillations in a shaped XY pulse
  // (its tails taper out) and about twenty across a rectangular readout.
  const budget = Math.max(1, Math.min(pulse.readout ? 22 : 14, Math.floor(width / 5)));
  const hz = pulse.frequencyHz;
  const cycles = finitePulseValue(hz) ? Math.abs(hz) * pulse.durationNs * 1e-9 : Infinity;
  if (cycles <= budget && finitePulseValue(pulse.phaseRad)) {
    return { pulse, mode: "numerical" as const };
  }
  const frequencyHz =
    cycles <= budget ? hz : ((finitePulseValue(hz) && hz < 0 ? -1 : 1) * budget * 1e9) / pulse.durationNs;
  return {
    pulse: { ...pulse, frequencyHz, phaseRad: finitePulseValue(pulse.phaseRad) ? pulse.phaseRad : 0 },
    mode: "illustrative" as const,
  };
}

export function carrierWindow(pulse: DisplayPulse, startFraction: number) {
  const duration = pulse.durationNs;
  const cycles = finitePulseValue(pulse.frequencyHz) ? Math.abs(pulse.frequencyHz) * duration * 1e-9 : 0;
  const span = cycles > 4 ? (duration * 4) / cycles : duration;
  const start = Math.max(0, Math.min(1, startFraction)) * (duration - span);
  return { start, end: start + span };
}

/** Below ~6 drawing units per period the overview shows the envelope band;
 * drawing a sparsely sampled sinusoid there would imply a false frequency. */
export function wavePoints(pulse: DisplayPulse, start: number, end: number, width: number) {
  const cycles = finitePulseValue(pulse.frequencyHz) ? Math.abs((end - start) * pulse.frequencyHz * 1e-9) : 0;
  const resolved = cycles <= width / 6;
  const count = Math.max(4, Math.min(1024, Math.ceil(width), Math.ceil(Math.max(64, cycles * 28))));
  return Array.from({ length: count + 1 }, (_, i) => {
    const u = i / count,
      t = start + (end - start) * u;
    return { u, envelope: envelopeAt(pulse, t), carrier: resolved ? carrierAt(pulse, t) : undefined };
  });
}
