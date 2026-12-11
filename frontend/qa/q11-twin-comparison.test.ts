import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const page = readFileSync(new URL("../public/rabi-prototype.html", import.meta.url), "utf8");
const script = page.match(/<script id="q11-twin-comparison">([\s\S]*?)<\/script>/)?.[1];
assert.ok(script, "customer demo includes the Q11 report importer");
const browser = {
  window: {
    importQ11Comparison: undefined as unknown as (report: unknown) => {
      count: number;
      total: number;
      rmse: number;
      series: { points: { x: number; y: number | null; role: string }[] }[];
    },
  },
};
runInNewContext(script, browser);
const load = browser.window.importQ11Comparison;
const registry = JSON.parse(
  readFileSync(new URL("../../config/qutip-single-archives.json", import.meta.url), "utf8"),
);
const axisHz = Array.from({ length: 61 }, (_, n) => 7.008e9 + n * 1e5);
const H = (input: string) => createHash("sha256").update(input).digest("hex");

// Synthetic IQ data in the actual qutip_report.export(job, ["json"]) layout.
// Registered file references below are metadata. These sample values are never presented as station data.
function source(stage: string) {
  const id = "q11-cavity-" + stage;
  const files = registry[id].files;
  const planHash = H(
    JSON.stringify({
      "compiled_plan.json": files["compiled_plan.json"].sha256,
      "plan.json": files["plan.json"].sha256,
    }),
  );
  return {
    id,
    stage,
    startedAt: registry[id].startedAt + "+08:00",
    acquiredAt: registry[id].acquiredAt + "+08:00",
    procedureId: "ro_resonator_survey",
    orderedQubits: ["Q11"],
    quantity: "iq_mean",
    unit: "a.u.",
    planHash,
    workflowId: "test-workflow",
    attemptId: "test-attempt",
    operationId: "test-attempt/" + stage,
    chipId: "synthetic-test",
    axes: [{ name: "readout_frequency_hz", unit: "Hz", values: [...axisHz] }],
    artifacts: Object.entries(files).map(([name, entry]) => ({
      name,
      sha256: (entry as { sha256: string }).sha256,
    })),
    controls: {
      acquisitionPhaseRad: 0,
      readoutWidthS: 1e-6,
      readoutStartS: 1e-7,
      readoutAmplitude: 0.3,
      segmentsByPoint: axisHz.map((frequencyHz) => [{ channel: "Read in", frequencyHz }]),
    },
  };
}

function report() {
  const calibrationSource = source("measure"),
    targetSource = source("verify"),
    method = targetSource.procedureId;
  const fit = {
    kind: "complex_cavity",
    referenceHz: axisHz[1],
    receiverPhaseSlopeRadPerHz: 0,
    offset: [1, 0],
    gain: [-0.7, 0],
  };
  const predictions = axisHz.map((x) => {
    const z = (2 * (x - axisHz[1])) / 2e6;
    const responseI = 1 - 0.7 / (1 + z * z),
      responseQ = (0.7 * z) / (1 + z * z);
    return { responseI, responseQ, responseMagnitude: Math.hypot(responseI, responseQ) };
  });
  const rows = predictions.map((p, index) => {
    const i = p.responseI + 0.01,
      q = p.responseQ - 0.02;
    return {
      coordinate: axisHz[index],
      observables: { ...p },
      i: i as number | null,
      q: q as number | null,
      measured: i,
      predicted: null,
      residual: null,
      missing: false,
      excluded: false,
      captures: [
        {
          capture: 0,
          baseIndex: index,
          archiveRow: index,
          blocks: [{ block: 0, shots: 5, plannedShots: 5, i, q }],
        },
      ],
    };
  });
  return {
    id: "qt-00000000000000000000000000000001",
    mode: "comparison",
    status: "completed",
    engine: "QuTiP",
    engineVersion: "5.2.3",
    orderedQubits: ["Q11"],
    predictionFrozenAt: "2026-11-30T12:00:00Z",
    endedAt: "2026-11-30T12:00:03Z",
    procedureId: method,
    calibrationSource,
    targetSource,
    plan: structuredClone(targetSource),
    planHash: targetSource.planHash,
    modelHash: H("synthetic-model"),
    predictionHash: H("synthetic-prediction"),
    completed: axisHz.length,
    total: axisHz.length,
    predictions,
    model: {
      resonanceHz: axisHz[1],
      linewidthHz: 2e6,
      calibrationFit: fit,
      calibrationPlanHash: calibrationSource.planHash,
      calibrationOperationId: calibrationSource.operationId,
      calibrationRawSha256: registry[calibrationSource.id].files["raw_scan.npz"].sha256,
    },
    comparison: {
      rows,
      quantity: "iq_mean",
      predictionQuantity: "responseMagnitude",
      unit: "a.u.",
      diagnostics: [
        {
          sources: [targetSource.id],
          evidence: {
            planHash: targetSource.planHash,
            targetRawSha256: registry[targetSource.id].files["raw_scan.npz"].sha256,
          },
        },
      ],
    },
  };
}

test("completed Q11 cavity reports compare the same complex receiver observable and omit masked or missing measurements", () => {
  const original = report();
  const match = load(original);
  assert.equal(match.count, axisHz.length);
  assert.equal(match.series[0].points[1].x, axisHz[1] / 1e9);
  assert.equal(match.series[1].points[1].y, original.comparison.rows[1].q);
  assert.ok(Math.abs(match.rmse - Math.hypot(0.01, -0.02)) < 1e-12);
  const rows = original.comparison.rows;
  rows[0].excluded = true;
  Object.assign(rows[1], { i: null, q: null, captures: [] });
  const partial = load(original);
  assert.equal(partial.count, axisHz.length - 2);
  assert.equal(partial.total, axisHz.length);
  assert.equal(partial.series[0].points[0].y, null);
  assert.equal(partial.series[1].points[1].role, "missing");
  rows.forEach((row) => {
    row.excluded = true;
  });
  assert.throws(() => load(original), /没有可用于验证/);
});

test("Q11 imports reject an unbound source or axis, uncalibrated receiver reference, changed predictions and inconsistent raw aggregates", () => {
  type Job = ReturnType<typeof report>;
  for (const [name, mutate] of Object.entries({
    exploratory: (j: Job) => {
      j.mode = "simulation";
    },
    wrongMethod: (j: Job) => {
      j.procedureId = "sq_rabi_amplitude";
    },
    wrongQubit: (j: Job) => {
      j.plan.orderedQubits = ["Q12"];
    },
    sameOperation: (j: Job) => {
      j.targetSource.operationId = j.calibrationSource.operationId;
    },
    wrongChip: (j: Job) => {
      j.calibrationSource.chipId = "another";
    },
    rawReceipt: (j: Job) => {
      j.targetSource.artifacts.at(-1)!.sha256 = H("other");
    },
    badPlan: (j: Job) => {
      j.plan.axes[0].values[0] -= 1;
    },
    badAxis: (j: Job) => {
      j.plan.axes[0].unit = "GHz";
    },
    missingReceiver: (j: Job) => {
      j.model.calibrationFit.kind = "default";
    },
    changedLO: (j: Job) => {
      j.calibrationSource.controls.acquisitionPhaseRad = 0.1;
    },
    alteredFrozenPrediction: (j: Job) => {
      j.predictions[0].responseI += 0.1;
      j.comparison.rows[0].observables.responseI += 0.1;
    },
    mixedQuantity: (j: Job) => {
      j.comparison.quantity = "probability";
    },
    alteredCapture: (j: Job) => {
      j.comparison.rows[1].captures[0].blocks[0].i += 0.1;
    },
  })) {
    const job = report();
    mutate(job);
    assert.throws(() => load(job), /Q11 报告无法匹配/, name);
  }
});
