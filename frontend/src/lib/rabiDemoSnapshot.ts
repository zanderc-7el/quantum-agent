import type { ExperimentNode, MeasurementResult, Workflow } from "../types.ts";
import { buildNodeParameters } from "./nodeParameters.ts";
import { numericAxisValue } from "./liveSeries.ts";
import type { LivePoint } from "./liveSeries.ts";
import { liveFeedBinding } from "./blueprintLiveFeed.ts";
import { classifyFlowEdges } from "./flowEdgeKinds.ts";
import type { FlowEdge } from "./flowGeometry.ts";

type DemoStage = "waiting" | "prepare" | "scan" | "select" | "verify" | "done" | "stopped";
interface Scan {
  completed: number;
  total: number;
  amplitudes?: number[];
  amplitude?: number;
}

type NodeKind = "readout-frequency" | "qubit-frequency" | "rabi" | "iq" | "readout-opt" |
  "iq-retest" | "t1" | "t2" | "rb" | "other";

// The controller's procedure describes the actual acquisition. A single owner can
// also run other methods, such as Time Rabi or AllXY under the amplitude-Rabi owner.
const nodeKinds = new Map<string, NodeKind>(Object.entries({
  ro_resonator_survey: "readout-frequency", ReadoutFreqDip: "readout-frequency", s01_readout_frequency: "readout-frequency",
  sq_spectroscopy: "qubit-frequency", F01Spectroscopy: "qubit-frequency", s02_qubit_frequency: "qubit-frequency",
  sq_rabi_amplitude: "rabi", XYGateAmpRabiImpl: "rabi", s03_rabi_amplitude: "rabi",
  ro_iq01: "iq", IqToProbability: "iq", s04_readout_fidelity: "iq",
  ro_optimize: "readout-opt", ReadoutParaSweepByIQProb: "readout-opt", s05_readout_optimization: "readout-opt",
  IqToProbabilityRetest: "iq-retest",
  sq_t1: "t1", T1Idle: "t1", s06_t1: "t1",
  sq_cpmg: "t2", T2CPMG: "t2", s07_t2: "t2",
  sq_rb: "rb", RB1QCal: "rb", s08_single_qubit_rb: "rb",
} as const));

function nodeKind(node: ExperimentNode): NodeKind {
  if (node.id === "IqToProbabilityRetest") return "iq-retest";
  if (node.procedureId) return nodeKinds.get(node.procedureId) ?? "other";
  return nodeKinds.get(node.name) ?? nodeKinds.get(node.id) ?? (node.ownerId === node.id.split(":").at(-1) && node.ownerId
    ? nodeKinds.get(node.ownerId) : undefined) ?? "other";
}

export function rabiDemoNode(workflow: Workflow) {
  const nodes = workflow.nodes.filter(n => nodeKind(n) === "rabi");
  return nodes.find(n => n.id === workflow.currentNodeId) ?? nodes.find(n => n.status === "running") ?? nodes[0];
}

function currentBlueprintNode(workflow: Workflow) {
  if (!["running", "paused", "attention"].includes(workflow.status)) return undefined;
  return workflow.nodes.find(n => n.id === workflow.currentNodeId) ??
    workflow.nodes.find(n => n.status === "running") ?? workflow.nodes.find(n => n.status === "attention");
}

// FlowCanvas draws these demo dependencies by layout index; the simulator
// schedules the three last checks serially even though their blueprint branches.
const demoConnections: [string, string, "rollback"?][] = [
  ["ReadoutFreqDip", "F01Spectroscopy"], ["F01Spectroscopy", "XYGateAmpRabiImpl"],
  ["XYGateAmpRabiImpl", "IqToProbability"], ["IqToProbability", "ReadoutParaSweepByIQProb"],
  ["ReadoutParaSweepByIQProb", "IqToProbabilityRetest"],
  ["IqToProbabilityRetest", "T1Idle"], ["IqToProbabilityRetest", "T2CPMG"], ["IqToProbabilityRetest", "RB1QCal"],
  ["IqToProbabilityRetest", "IqToProbability", "rollback"],
  ["F01ZPulseDependency", "ZeroPointFinderByQQSwap"], ["ZeroPointFinderByQQSwap", "CZSwapSweepZPulse"],
  ["CZSwapSweepZPulse", "TTGAczDelicateG"], ["TTGAczDelicateG", "TTGAczDelicateDetune"],
  ["TTGAczDelicateDetune", "CZXEBCal"], ["CZXEBCal", "CZParaOptimizer"], ["CZParaOptimizer", "CZXEBCalRetest"],
  ["CZXEBCalRetest", "CZXEBCal", "rollback"],
];

type ProgressBasis = "status" | "reported" | "node-percent" | "demo" | "unknown";

interface BlueprintNodeProgress {
  fraction: number | null;
  attemptKey: string;
  progressBasis: ProgressBasis;
  reportedCount?: number;
  reportedTotal?: number;
}

function validCount(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function progressFor(workflow: Workflow, node: ExperimentNode): BlueprintNodeProgress {
  const attempt = node.latestAttemptId;
  const telemetry = node.telemetry;
  const replay = workflow.mode === "replay";
  const result = node.result;
  const expected = replay ? result?.sourceRunId
    : attempt && node.engineState === "acquiring" ? attempt + "/measure"
    : liveFeedBinding(workflow.id, node).expectedOperationId;
  const waiting = node.status === "pending" || node.engineState === "stale";
  const phase = waiting ? "waiting" : replay ? "replay"
    : attempt && expected === attempt + "/verify" ? "verify" : "measure";
  const matching = !waiting && !!attempt && !!expected &&
    telemetry?.controllerAttemptId === attempt && telemetry.controllerOperationId === expected;
  const job = matching && validCount(telemetry.jobIndex) ? telemetry.jobIndex : null;
  const attemptKey = JSON.stringify([workflow.id, node.id, attempt ?? node.attempt, phase, job]);
  if (waiting) return { fraction: 0, progressBasis: "status", attemptKey };

  // A partial receipt can supply a count without a total. Never infer an
  // acquisition count from the length of a display trace or a fit.
  const boundResult = replay
    ? result?.dataKind === "historical" && node.engineState === "historical" && !!attempt
    : !!expected && result?.sourceRunId === expected;
  const receiptCount = boundResult ? result?.executionSummary?.pointsCompleted : undefined;
  const count = matching ? telemetry.completedRows : undefined;
  const total = matching ? telemetry.totalRows : undefined;
  const usableCount = validCount(count) && (total === undefined || (validCount(total) && total > 0 && count <= total));
  const reportedCount = usableCount ? count : validCount(receiptCount) ? receiptCount : undefined;
  const reportedTotal = usableCount ? total : undefined;
  const counts = {
    ...(reportedCount !== undefined ? { reportedCount } : {}),
    ...(reportedTotal !== undefined ? { reportedTotal } : {}),
  };
  if (node.status === "success") return { fraction: 1, progressBasis: "status", attemptKey, ...counts };
  if (reportedCount !== undefined && reportedTotal !== undefined) {
    return { fraction: reportedCount / reportedTotal, progressBasis: "reported", attemptKey, ...counts };
  }

  // The controller retains the measurement event while it enters verification.
  // Its old percentage must not animate a new attempt or a new pass.
  const mismatched = telemetry && (
    (telemetry.controllerAttemptId !== undefined && telemetry.controllerAttemptId !== attempt) ||
    (telemetry.controllerOperationId !== undefined && expected && telemetry.controllerOperationId !== expected)
  );
  const percentKnown = !mismatched && Number.isFinite(node.progress) && node.progress >= 0 && node.progress <= 100;
  return {
    fraction: percentKnown ? node.progress / 100 : null,
    progressBasis: percentKnown ? (workflow.mode ? "node-percent" : "demo") : "unknown",
    attemptKey, ...counts,
  };
}

function blueprintFor(workflow: Workflow, rabiId: string, currentId: string | null) {
  const nodes = workflow.nodes.map(node => ({
    id: node.id, label: node.label, kind: nodeKind(node), status: node.status,
    ...(workflow.mode === "real" && node.resourceId ? { resourceId: node.resourceId } : {}),
    ...progressFor(workflow, node),
  }));
  const ids = new Set(nodes.map(n => n.id));
  const dependencies = workflow.nodes.flatMap(node => (node.dependsOn ?? []).map(from => ({ from, to: node.id })));
  const source: FlowEdge[] = !workflow.mode && !workflow.edges && !dependencies.length
    ? demoConnections.map(([from, to, kind]) => ({ from, to, kind }))
    : [...dependencies, ...(workflow.edges ?? [])];
  const edges = new Map<string, FlowEdge>();
  for (const edge of source) {
    if (!ids.has(edge.from) || !ids.has(edge.to)) continue;
    const rollback = edge.kind === "rollback" || edge.kind === "backtrack";
    edges.set(JSON.stringify([edge.from, edge.to, rollback]), edge);
  }
  return { nodes, currentId, rabiId, edges: [...classifyFlowEdges(nodes, [...edges.values()])].map(([edge, kind]) =>
    ({ from: edge.from, to: edge.to, kind })) };
}

const statuses: Record<Workflow["status"], string> = {
  draft: "尚未启动", queued: "等待执行", running: "运行中", attention: "等待处理",
  paused: "已暂停", completed: "已完成", failed: "执行失败", aborted: "已终止",
};

function stageOf(node: ExperimentNode, workflow: Workflow): DemoStage {
  if (node.engineState === "stale") return "waiting";
  if (node.status === "success") return "done";
  if (node.status === "abandoned" || workflow.status === "aborted" || workflow.status === "failed") return "stopped";
  if (node.engineState === "quality_attention" || node.result?.quality.status === "failed") return "stopped";
  if (node.engineState === "verifying" || node.result?.verificationPending) return "verify";
  if (node.engineState === "awaiting_acceptance" || (!workflow.mode && node.status === "attention")) return "select";
  if (node.status === "attention") return "stopped";
  if (node.status === "pending" || workflow.status === "draft" || workflow.status === "queued") return "waiting";
  if (node.engineState === "acquiring" || (!workflow.mode && node.progress > 0)) return "scan";
  return "prepare";
}

function reportedAmplitudes(result?: MeasurementResult) {
  // The Rabi selection may contain several IQ traces at the same drive settings.
  const trace = result?.series?.find(t => !t.fit && t.xUnit === "a.u." && t.x.length > 0 && t.x.length === t.y.length);
  return trace ? [...new Set(trace.x.filter((x, i) => Number.isFinite(x) && Number.isFinite(trace.y[i])))] : [];
}

function scanFor(node: ExperimentNode, workflow: Workflow, points: LivePoint[]): Scan {
  if (!workflow.mode) {
    const runtime = buildNodeParameters(workflow, node)!.runtime;
    const amplitudes = Array.from({ length: runtime.observedSamples }, (_, i) => i / (runtime.plannedSamples - 1));
    return { completed: runtime.observedSamples, total: runtime.plannedSamples, amplitudes, amplitude: amplitudes.at(-1) };
  }

  const measure = node.latestAttemptId && node.latestAttemptId + "/measure";
  const selection = node.result?.selectionResult ?? node.result;
  if ((measure && selection?.sourceRunId === measure) || (workflow.mode === "replay" && selection?.dataKind === "historical")) {
    const amplitudes = reportedAmplitudes(selection);
    if (amplitudes.length) {
      return { completed: amplitudes.length, total: selection?.partial ? 0 : amplitudes.length, amplitudes };
    }
  }
  if (!measure || workflow.mode !== "real") return { completed: 0, total: 0 };

  // Only immutable first-pass drive coordinates feed the illustrated model.
  const amplitudes = new Set<number>();
  let amplitude: number | undefined;
  for (const point of points) {
    if (point.operationId !== measure) continue;
    const axis = Object.keys(point.axes).find(key => key.endsWith(".pi_amp"));
    const value = axis && numericAxisValue(point.axes[axis]);
    if (typeof value === "number") {
      amplitudes.add(value);
      amplitude = value;
    }
  }
  const t = node.telemetry;
  const matching = t?.controllerAttemptId === node.latestAttemptId && t?.controllerOperationId === measure &&
    t?.progressBasis === "actual-completed-native-scan-points";
  const count = matching ? t.completedRows : undefined;
  const plan = matching ? t.totalRows : undefined;
  const countsKnown = typeof count === "number" && Number.isSafeInteger(count) && count >= 0 &&
    typeof plan === "number" && Number.isSafeInteger(plan) && plan >= count;
  if (amplitudes.size) {
    // Telemetry can count multiple captures of a coordinate or restart for a new job.
    // Without a matching immutable amplitude plan the distinct-coordinate total is unknown.
    return { completed: amplitudes.size, total: 0, amplitudes: [...amplitudes], amplitude };
  }
  return countsKnown ? { completed: count, total: plan } : { completed: 0, total: 0 };
}

export interface RabiFirstPass {
  workflowId: string;
  nodeId: string;
  points: LivePoint[];
}

export function rabiDemoSnapshot(workflow: Workflow, node: ExperimentNode, evidence?: RabiFirstPass) {
  const points = evidence?.workflowId === workflow.id && evidence.nodeId === node.id ? evidence.points : [];
  const current = currentBlueprintNode(workflow);
  const stage = stageOf(node, workflow);
  const scan = stage === "waiting" ? { completed: 0, total: 0 } : scanFor(node, workflow, points);
  const source = workflow.mode === "real" ? "live-blueprint" : workflow.mode === "replay" ? "replay-blueprint" : "demo-blueprint";
  const nodeName = current?.label ?? node.label;
  const detail = stage === "waiting" ? (current ? "蓝图正在执行「" + current.label + "」，等待 Rabi 定幅。" : "等待蓝图进入 Rabi 定幅。")
    : stage === "done" && current && current.id !== node.id ? "Rabi 定幅已结束。蓝图已进入「" + current.label + "」。"
    : stage === "verify" ? "蓝图正在独立复测。曲线展示首测幅度的模型响应。"
    : stage === "stopped" ? "蓝图已停止本次推进，请查看测控端状态。"
    : source === "demo-blueprint" ? "跟随演示蓝图的归一化幅度扫描进度。"
    : source === "replay-blueprint" ? "跟随历史任务回放，图中概率由演示模型计算。"
    : "跟随当前蓝图节点，图中概率由演示模型计算。";
  return {
    type: "rabi-blueprint" as const, workflowId: workflow.id, source, stage, status: statuses[workflow.status],
    blueprint: blueprintFor(workflow, node.id, current?.id ?? null),
    nodeName, detail, phaseKey: [node.id, node.latestAttemptId ?? node.attempt, stage === "verify" ? "verify" : "measure"].join("/"),
    verified: node.engineState === "verified" && node.result?.quality.status === "passed", ...scan,
  };
}
