import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const html = readFileSync(new URL("../public/rabi-prototype.html", import.meta.url), "utf8");
const script = html.match(/<script id="blueprint-experiment-models">([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, "the portable demo includes its experiment models");
const browser = { window: {} };
const cavityScript = html.match(/<script id="cavity-transfer-model">([\s\S]*?)<\/script>/)?.[1];
assert.ok(cavityScript);
runInNewContext(cavityScript, browser);
runInNewContext(script, browser);
interface Model {
  total: number;
  control(step: number): { value: number };
  series: { points: { x: number; y: number; step: number }[] }[];
  boundary?: { value: number; fromStep: number };
}
const models = (browser.window as { BlockModels: { get(kind: string): Model } }).BlockModels;

test("every non-Rabi blueprint block varies the control and produces responses for each step", () => {
  for (const kind of ["readout-frequency", "qubit-frequency", "iq", "readout-opt", "iq-retest", "t1", "t2", "rb"]) {
    const model = models.get(kind);
    const steps = Array.from({ length: model.total }, (_, i) => i + 1);
    const points = model.series.flatMap(series => series.points);
    assert.ok(model.total > 1, kind);
    assert.ok(new Set(steps.map(step => model.control(step).value)).size > 1, kind);
    assert.deepEqual([...new Set(points.map(p => p.step))].sort((a, b) => a - b), steps, kind);
    assert.ok(points.every(p => Number.isFinite(p.x) && Number.isFinite(p.y)), kind);
    assert.ok(new Set(points.map(p => p.y)).size > 1, kind);
  }
});

test("the independent IQ retest keeps the training boundary and generates fresh responses", () => {
  const first = models.get("iq"), second = models.get("iq-retest");
  assert.equal(first.boundary?.fromStep, first.total);
  assert.equal(second.boundary?.fromStep, 1);
  assert.equal(first.boundary?.value, second.boundary?.value);
  assert.notDeepEqual(first.series[0].points, second.series[0].points);
});

test("the nominal cavity sweep uses the same steady transmission as the feedline waveform", () => {
  const readout = models.get("readout-frequency");
  const { CavityTransfer } = browser.window as {
    CavityTransfer: { plan: { centerGHz: number }; steadyAtDetuning(mhz: number): { magnitude: number } };
  };
  for (const p of readout.series[0].points) {
    assert.equal(p.y, CavityTransfer.steadyAtDetuning((p.x - CavityTransfer.plan.centerGHz) * 1000).magnitude);
  }
});
