import assert from "node:assert/strict";
import test from "node:test";
import type { ExperimentNode, MeasurementResult, Workflow } from "../src/types.ts";
import type { LivePoint } from "../src/lib/liveSeries.ts";
import { rabiDemoNode, rabiDemoSnapshot } from "../src/lib/rabiDemoSnapshot.ts";
import { createWorkflow } from "../src/lib/simulator.ts";

const workflow = createWorkflow({ name: "Rabi", machine: "M7", experiment: "single", qubits: 1, target: "Q12", type: "fixed", policy: "autopilot", scenario: "normal" });
const node = rabiDemoNode(workflow)!;
const active = { ...node, status: "running", attempt: 1, progress: 50 } satisfies ExperimentNode;
const real = { ...workflow, mode: "real", status: "running" } satisfies Workflow;
const running = { ...active, latestAttemptId: "attempt", procedureId: "sq_rabi_amplitude", engineState: "acquiring" };
const point = (operationId: string, amplitude: number) => ({ operationId, axes: { "q.pi_amp": amplitude } }) as LivePoint;

test("demo coordinates advance with the blueprint, including a pause and completion of the Rabi node", () => {
  assert.equal(rabiDemoSnapshot(workflow, node).stage, "waiting");
  const withNode = (n: ExperimentNode) => workflow.nodes.map(item => item.id === n.id ? n : item);
  const paused = rabiDemoSnapshot({ ...workflow, nodes: withNode(active), status: "paused" }, active);
  assert.equal(paused.status, "已暂停");
  assert.equal(paused.stage, "scan");
  assert.equal(paused.completed, 9);
  assert.deepEqual(paused.amplitudes, Array.from({length: 9}, (_, i) => i / 16));
  const completed = { ...active, status: "success", progress: 100 } satisfies ExperimentNode;
  const done = rabiDemoSnapshot({ ...workflow, status: "running", nodes: withNode(completed), currentNodeId: workflow.nodes[4].id }, completed);
  assert.equal(done.stage, "done");
  assert.equal(done.completed, 17);
  assert.equal(done.nodeName, workflow.nodes[4].label);
});

test("a real sweep uses only this first pass's received drive coordinates", () => {
  const unknown = rabiDemoSnapshot(real, running);
  assert.equal(unknown.completed, 0);
  assert.equal(unknown.total, 0);
  const evidence = rabiDemoSnapshot(real, running, {workflowId: real.id, nodeId: running.id, points: [
    point("previous/measure", .9), point("attempt/measure", .3), point("attempt/measure", .2),
    point("attempt/verify", .55), point("attempt/measure", .3),
  ]});
  assert.deepEqual(evidence.amplitudes, [.3, .2]);
  assert.equal(evidence.amplitude, .3);
  assert.equal(evidence.completed, 2);
  assert.equal(evidence.total, 0);
});

test("verification retains first-pass coordinates, and a rejected attempt cannot become a successful fit", () => {
  const selectionResult = { dataKind: "real", sourceRunId: "attempt/measure", series: [
    {x: [0, .1, .5], y: [.1, .2, .6], xUnit: "a.u.", fit: false},
  ], quality: {status: "passed"} } as MeasurementResult;
  const result = { selectionResult, verificationPending: true, quality: { status: "unverified", reasons: [] } } as MeasurementResult;
  const verification = rabiDemoSnapshot(real, { ...running, engineState: "verifying", result });
  assert.equal(verification.stage, "verify");
  assert.deepEqual(verification.amplitudes, [0, .1, .5]);
  assert.equal(verification.verified, false);
  for (const engineState of ["quality_attention", "execution_failed", "preflight_failed"]) {
    assert.equal(rabiDemoSnapshot(real, { ...running, engineState, status: "attention" }).stage, "stopped");
  }
});

test("entering verification before the report arrives preserves the first pass, scoped to this task, node and attempt", () => {
  const evidence = { workflowId: real.id, nodeId: running.id, points: [point("attempt/measure", .24)] };
  const verifying = { ...running, engineState: "verifying" };
  assert.deepEqual(rabiDemoSnapshot(real, verifying, evidence).amplitudes, [.24]);
  assert.equal(rabiDemoSnapshot(real, { ...verifying, latestAttemptId: "retry" }, evidence).completed, 0);
  assert.equal(rabiDemoSnapshot({ ...real, id: "another" }, verifying, evidence).completed, 0);
  assert.equal(rabiDemoSnapshot(real, { ...verifying, id: "another-node" }, evidence).completed, 0);
});

test("the demo keeps nine original blocks, both IQ instances and the three downstream branches", () => {
  const { blueprint } = rabiDemoSnapshot(workflow, node);
  assert.deepEqual(blueprint.nodes.map(n => [n.id, n.label, n.status]), workflow.nodes.map(n => [n.id, n.label, n.status]));
  assert.deepEqual(blueprint.nodes.map(n => n.kind), [
    "readout-frequency", "qubit-frequency", "rabi", "iq", "readout-opt", "iq-retest", "t1", "t2", "rb",
  ]);
  assert.equal(blueprint.rabiId, node.id);
  assert.equal(blueprint.currentId, null);
  assert.deepEqual(blueprint.edges.filter(e => e.from === "IqToProbabilityRetest"), [
    { from: "IqToProbabilityRetest", to: "T1Idle", kind: "main" },
    { from: "IqToProbabilityRetest", to: "T2CPMG", kind: "main" },
    { from: "IqToProbabilityRetest", to: "RB1QCal", kind: "main" },
    { from: "IqToProbabilityRetest", to: "IqToProbability", kind: "rollback" },
  ]);
  assert(!blueprint.edges.some(e => ["T1Idle", "T2CPMG"].includes(e.from)));
});

test("the live graph retains inbound and outbound edges and respects the acquisition over its shared owner", () => {
  const f01 = { ...node, id: "Q11:s02_qubit_frequency", name: "F01Spectroscopy", label: "比特定频", procedureId: "sq_spectroscopy" };
  const amp = { ...running, id: "Q11:s03_rabi_amplitude", name: "XYGateAmpRabiImpl", label: "Rabi定幅", ownerId: "s03_rabi_amplitude", dependsOn: [f01.id] };
  const time = { ...amp, id: amp.id + ":sq_rabi_time", name: "TimeRabi", label: "时间 Rabi", procedureId: "sq_rabi_time", dependsOn: [amp.id], status: "pending" as const };
  const iq = { ...node, id: "Q11:s04_readout_fidelity", name: "IqToProbability", label: "读取保真度测试", procedureId: "ro_iq01", dependsOn: [amp.id, time.id] };
  const task = { ...real, nodes: [f01, time, amp, iq], currentNodeId: amp.id, edges: [
    { from: f01.id, to: amp.id }, { from: iq.id, to: f01.id, kind: "backtrack" },
  ] };
  assert.equal(rabiDemoNode(task)?.id, amp.id);
  const { blueprint } = rabiDemoSnapshot(task, amp);
  assert.equal(blueprint.currentId, amp.id);
  assert.deepEqual(blueprint.nodes.map(n => [n.label, n.kind]), [
    ["比特定频", "qubit-frequency"], ["时间 Rabi", "other"], ["Rabi定幅", "rabi"], ["读取保真度测试", "iq"],
  ]);
  assert.equal(blueprint.edges.filter(e => e.from === f01.id && e.to === amp.id).length, 1);
  assert(blueprint.edges.some(e => e.from === amp.id && e.to === time.id && e.kind === "main"));
  assert(blueprint.edges.some(e => e.from === amp.id && e.to === iq.id && e.kind === "dependency"));
  assert(blueprint.edges.some(e => e.from === iq.id && e.to === f01.id && e.kind === "rollback"));
  for (const status of ["draft", "queued", "completed", "aborted", "failed"] as const) {
    assert.equal(rabiDemoSnapshot({ ...task, status }, amp).blueprint.currentId, null);
  }
  assert.equal(rabiDemoSnapshot({ ...task, status: "paused", currentNodeId: undefined }, amp).blueprint.currentId, amp.id);
});

test("live node pacing follows bound job counts through pause and does not reuse them across a retry or verification", () => {
  const scope = { ...running, id: "Q11:t1", name: "T1Idle", label: "T1测试", procedureId: "sq_t1" };
  const telemetry = { controllerAttemptId: "attempt", controllerOperationId: "attempt/measure",
    completedRows: 8, totalRows: 40, jobIndex: 1 };
  function progress(overrides: Partial<ExperimentNode>, state: Workflow["status"] = "running") {
    const n = { ...scope, ...overrides };
    return rabiDemoSnapshot({ ...real, status: state, nodes: [n, running] }, running).blueprint.nodes[0];
  }
  const first = progress({ telemetry }, "paused");
  assert.equal(first.progressBasis, "reported");
  assert.equal(first.fraction, .2);
  assert.equal(first.reportedCount, 8);
  assert.equal(first.reportedTotal, 40);
  assert.equal(progress({ telemetry }).attemptKey, first.attemptKey);
  assert.notEqual(progress({ telemetry: { ...telemetry, jobIndex: 2 }}).attemptKey, first.attemptKey);

  const verify = progress({ telemetry, engineState: "verifying" });
  const retry = progress({ telemetry, latestAttemptId: "next" });
  for (const reset of [verify, retry]) {
    assert.equal(reset.fraction, null);
    assert.equal(reset.progressBasis, "unknown");
    assert.equal(reset.reportedCount, undefined);
    assert.notEqual(reset.attemptKey, first.attemptKey);
  }
  assert.equal(progress({ telemetry: { ...telemetry, controllerOperationId: "attempt/verify" }, engineState: "verifying" }).fraction, .2);
  assert.equal(progress({ telemetry, status: "abandoned" }, "aborted").fraction, .2);
  assert.equal(progress({ telemetry, status: "success" }).fraction, 1);
  assert.equal(progress({ telemetry, status: "pending" }).fraction, 0);
  const stale = progress({ telemetry, engineState: "stale", status: "pending" });
  assert.equal(stale.reportedCount, undefined);
  assert.equal(stale.fraction, 0);
});

test("percentages and missing samples are labelled as such for demo, real and historical workflow nodes", () => {
  function nodeProgress(w: Workflow, n: ExperimentNode) {
    return rabiDemoSnapshot({ ...w, nodes: [n] }, n).blueprint.nodes[0];
  }
  const historical = { ...real, mode: "replay" as const };
  assert.equal(nodeProgress(workflow, active).progressBasis, "demo");
  assert.equal(nodeProgress(real, running).progressBasis, "node-percent");
  assert.equal(nodeProgress(real, running).fraction, .5);
  assert.equal(nodeProgress(real, { ...running, progress: NaN }).fraction, null);
  const malformed = nodeProgress(real, { ...running, telemetry: {
    controllerAttemptId: "attempt", controllerOperationId: "attempt/measure", completedRows: 300, totalRows: 5,
  } });
  assert.equal(malformed.progressBasis, "node-percent");
  assert.equal(malformed.reportedCount, undefined);
  const stoppedReceipt = { sourceRunId: "attempt/measure", dataKind: "real", quality: {status: "unverified", reasons: []},
    executionSummary: {pointsCompleted: 4} } as MeasurementResult;
  const stopped = nodeProgress(real, { ...running, status: "abandoned", progress: NaN, result: stoppedReceipt });
  assert.equal(stopped.fraction, null);
  assert.equal(stopped.reportedCount, 4);
  assert.equal(stopped.reportedTotal, undefined);
  const archived = nodeProgress(historical, { ...running, engineState: "historical", status: "attention", progress: 100,
    result: { ...stoppedReceipt, sourceRunId: "stored-acquisition", dataKind: "historical" } });
  assert.equal(archived.progressBasis, "node-percent");
  assert.equal(archived.reportedCount, 4);
  assert.equal(archived.reportedTotal, undefined);
  assert.notEqual(nodeProgress({ ...real, id: "new-workflow" }, running).attemptKey, nodeProgress(real, running).attemptKey);
});
