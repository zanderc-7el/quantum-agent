import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

interface Phasor {
  i: number;
  q: number;
  magnitude: number;
  phaseDeg: number;
}
interface Response {
  cavityGHz: number;
  probeGHz: number;
  detuningMHz: number;
  steady: Phasor;
  iq: Phasor;
  samples: { t: number; input: number; i: number; q: number }[];
  rfAt(t: number): { input: number; output: number };
}
interface Model {
  plan: {
    centerGHz: number;
    stateShiftMHz: number;
    amplitude: number;
    lineWidthMHz: number;
    startNs: number;
    endNs: number;
    gateStartNs: number;
    gateEndNs: number;
  };
  steadyAtDetuning(detuningMHz: number): Phasor;
  simulate(bit: number, offsetMHz?: number, probeGHz?: number): Response;
}

const html = readFileSync(new URL("../public/rabi-prototype.html", import.meta.url), "utf8");
const script = html.match(/<script id="cavity-transfer-model">([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, "the customer page contains the portable cavity model");
const browser = { window: {} as { CavityTransfer: Model } };
runInNewContext(script, browser);
const { plan, simulate, steadyAtDetuning } = browser.window.CavityTransfer;
function near(a: number, b: number, tolerance = 1e-10) {
  assert.ok(Math.abs(a - b) < tolerance, `expected ${a} ≈ ${b}`);
}

test("conditional cavity tuning changes S21 without changing a single incident pulse or RF sample", () => {
  const ground = simulate(0),
    excited = simulate(1),
    tuned = simulate(0, -3);
  near(ground.probeGHz, plan.centerGHz);
  near(excited.cavityGHz - ground.cavityGHz, plan.stateShiftMHz / 1000);
  near(tuned.cavityGHz - ground.cavityGHz, -0.003);
  for (const result of [excited, tuned]) {
    assert.equal(ground.probeGHz, result.probeGHz);
    assert.deepEqual(steadyAtDetuning(result.detuningMHz), result.steady);
    assert.deepEqual(
      ground.samples.map((s) => s.input),
      result.samples.map((s) => s.input),
    );
    assert.equal(ground.rfAt(224.037).input, result.rfAt(224.037).input);
    assert.notEqual(ground.rfAt(224.037).output, result.rfAt(224.037).output);
  }
  // Ideal hanger with coupling depth .72. The excited-state offset gives 2Δf/B = -1.
  near(ground.steady.i, 0.28);
  near(ground.steady.q, 0);
  near(excited.steady.i, 0.64);
  near(excited.steady.q, -0.36);
  near(excited.steady.magnitude, Math.hypot(0.64, 0.36));
  near(excited.steady.phaseDeg, (Math.atan2(-0.36, 0.64) * 180) / Math.PI);

  const probed = simulate(1, 0, excited.cavityGHz);
  near(probed.detuningMHz, 0);
  near(probed.steady.magnitude, 0.28);
  assert.notEqual(probed.rfAt(224.037).input, excited.rfAt(224.037).input);
});

test("output builds up to the notch response and rings down after the incident pulse ends", () => {
  for (const offset of [-4, 0, 4]) {
    const { samples, steady } = simulate(0, offset);
    assert.ok(samples.slice(0, plan.startNs + 1).every((s) => !s.input && !s.i && !s.q));
    assert.ok(samples.slice(plan.endNs).every((s) => !s.input));
    const plateau = samples[350];
    near(plateau.i, plan.amplitude * steady.i, 0.0003);
    near(plateau.q, plan.amplitude * steady.q, 0.0003);
    const tail = (t: number) => Math.hypot(samples[t].i, samples[t].q);
    assert.ok(tail(plan.endNs) > 0.01);
    near(tail(plan.endNs + 20) / tail(plan.endNs), Math.exp((-Math.PI * plan.lineWidthMHz * 20) / 1000));
  }
});

test("I/Q averages the acquisition window, and sub-ns RF uses that signal's carrier reference", () => {
  const { iq, samples, rfAt, steady } = simulate(1);
  const duration = plan.gateEndNs - plan.gateStartNs;
  for (const field of ["i", "q"] as const) {
    let sum = 0;
    for (let t = plan.gateStartNs; t < plan.gateEndNs; t++)
      sum += (samples[t][field] + samples[t + 1][field]) / 2;
    near(iq[field], sum / duration);
  }
  assert.ok(Math.abs(iq.q - plan.amplitude * steady.q) > 0.001, "ring-up contributes to the acquired result");
  const t = 224.037,
    lo = Math.floor(t),
    frac = t - lo;
  const phase = 2 * Math.PI * plan.centerGHz * (t - plan.startNs);
  const i = samples[lo].i * (1 - frac) + samples[lo + 1].i * frac;
  const q = samples[lo].q * (1 - frac) + samples[lo + 1].q * frac;
  near(rfAt(t).input, plan.amplitude * Math.cos(phase));
  near(rfAt(t).output, i * Math.cos(phase) - q * Math.sin(phase));
});
