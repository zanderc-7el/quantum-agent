import type { ExperimentNode, MeasurementResult, Workflow } from "../types.ts";
import { buildNodeParameters } from "./nodeParameters.ts";
import { numericAxisValue } from "./liveSeries.ts";
import type { LivePoint } from "./liveSeries.ts";

type DemoStage = "waiting" | "prepare" | "scan" | "select" | "verify" | "done" | "stopped";
interface Scan {
  completed: number;
  total: number;
  amplitudes?: number[];
  amplitude?: number;
}

export function rabiDemoNode(workflow: Workflow) {
  const nodes = workflow.nodes.filter(n => n.procedureId === "sq_rabi_amplitude" || n.name === "XYGateAmpRabiImpl");
  return nodes.find(n => n.id === workflow.currentNodeId || n.status === "running") ?? nodes[0];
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
  const current = workflow.nodes.find(n => n.id === workflow.currentNodeId) ??
    workflow.nodes.find(n => n.status === "running" || n.status === "attention");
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
    nodeName, detail, phaseKey: [node.id, node.latestAttemptId ?? node.attempt, stage === "verify" ? "verify" : "measure"].join("/"),
    verified: node.engineState === "verified" && node.result?.quality.status === "passed", ...scan,
  };
}
