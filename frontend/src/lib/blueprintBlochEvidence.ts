import type { ExperimentNode, Workflow } from "../types.ts";
import type { BlueprintLiveContext } from "./blueprintLiveFeed.ts";
import { liveAxisLabel, numericAxisValue, POINT_INDEX_AXIS } from "./liveSeries.ts";
import type { LivePoint } from "./liveSeries.ts";

export interface BlueprintBlochSource {
  workflowId: string;
  nodeId: string;
  attemptId: string;
  operationId: string;
  resourceId?: string;
  jobId?: string;
  pointIndex?: number;
  baseIndex?: number;
  capture?: number;
  cursor?: number;
  shots?: number;
  pointSha256?: string;
}
export interface BlueprintBlochEvidence {
  kind: "idle" | "activity" | "iq";
  title: string;
  detail: string;
  pinned: boolean;
  progress?: { completed: number; total: number; jobIndex?: number; jobCount?: number };
  source?: BlueprintBlochSource;
  axis?: { label: string; value: number; unit: string };
  iq?: { i: number; q: number; magnitude: number; phaseRad: number | null; phaseDeg: number | null; unit: "a.u." };
}
const finite = (n: unknown): n is number => typeof n === "number" && Number.isFinite(n);
const integer = (n: unknown, min: number): n is number => finite(n) && Number.isSafeInteger(n) && n >= min;
const idle = (detail: string): BlueprintBlochEvidence => ({
  kind: "idle",
  pinned: false,
  title: "等待读出数据",
  detail,
});

function pointAxis(point: LivePoint, axis: string): BlueprintBlochEvidence["axis"] {
  const value = axis === POINT_INDEX_AXIS ? point.pointIndex : numericAxisValue(point.axes?.[axis]);
  if (value === undefined) return;
  const presentation = liveAxisLabel(axis);
  const labelled = /^(.+) \((.+)\)$/.exec(presentation.label);
  // Preserve the numeric value of an unrecognised native axis without assigning a physical unit to it.
  return {
    label: labelled?.[1] ?? presentation.label,
    unit: labelled?.[2] ?? (axis === POINT_INDEX_AXIS ? "" : "单位未记录"),
    value: value / presentation.scale,
  };
}

function operationProgress(node: ExperimentNode, source: BlueprintBlochSource): BlueprintBlochEvidence["progress"] {
  const t = node.telemetry;
  if (
    !t ||
    t.controllerAttemptId !== source.attemptId ||
    t.controllerOperationId !== source.operationId ||
    !integer(t.completedRows, 1) ||
    !integer(t.totalRows, 1) ||
    t.completedRows > t.totalRows ||
    (typeof t.resourceId === "string" && source.resourceId && t.resourceId !== source.resourceId)
  )
    return;
  const job =
    integer(t.jobIndex, 1) && integer(t.jobCount, 1) && t.jobIndex <= t.jobCount
      ? { jobIndex: t.jobIndex, jobCount: t.jobCount }
      : {};
  return { completed: t.completedRows, total: t.totalRows, ...job };
}

function confirmedPoint(p: LivePoint, op: string) {
  return (
    p.operationId === op &&
    typeof p.jobId === "string" &&
    !!p.jobId &&
    integer(p.cursor, 1) &&
    integer(p.pointIndex, 0) &&
    integer(p.baseIndex, 0) &&
    integer(p.capture, 0) &&
    integer(p.shots, 1) &&
    typeof p.pointSha256 === "string" &&
    /^[0-9a-f]{64}$/i.test(p.pointSha256) &&
    finite(p.meanI) &&
    finite(p.meanQ)
  );
}
function samePoint(a: LivePoint, b: LivePoint) {
  return (
    a.operationId === b.operationId &&
    a.jobId === b.jobId &&
    a.capture === b.capture &&
    a.pointIndex === b.pointIndex &&
    a.cursor === b.cursor &&
    a.pointSha256 === b.pointSha256
  );
}

/** Derive a readout observation from the current authorised live-series response, with no device or network access.
 * Single-tone ADC means are demodulated I/Q. Their complex phase is not a Bloch azimuth.
 * The live-point schema carries no calibrated P1 and no X/Y/Z tomography. */
export function deriveBlueprintBlochEvidence(
  workflow: Workflow,
  node: ExperimentNode,
  live: BlueprintLiveContext,
): BlueprintBlochEvidence {
  if (workflow.mode !== "real") return idle("此工作流没有实时采集记录。");
  const { scope, buffer, page } = live,
    attemptId = node.latestAttemptId;
  const own = workflow.nodes.find(n => n.id === node.id);
  if (
    !attemptId ||
    !own ||
    own.latestAttemptId !== attemptId ||
    own.resourceId !== node.resourceId ||
    workflow.id !== scope.workflowId ||
    node.id !== scope.nodeId ||
    attemptId !== scope.attemptId
  )
    return idle("等待当前任务、节点和尝试的采集回执。");
  const tele = node.telemetry;
  const belongs = (value: unknown): value is string =>
    value === attemptId + "/measure" || value === attemptId + "/verify";
  const teleOp =
    tele && (!tele.controllerAttemptId || tele.controllerAttemptId === attemptId)
      ? [tele.controllerOperationId, tele.operationId].find(belongs)
      : undefined;
  const op = scope.operationId ?? teleOp;
  const phase = op === attemptId + "/measure" ? "measure" : op === attemptId + "/verify" ? "verify" : undefined;
  if (
    !op ||
    !phase ||
    (scope.operationId && scope.phase !== phase) ||
    (node.engineState === "verifying" && phase !== "verify") ||
    (node.engineState === "acquiring" && (teleOp ? op !== teleOp : phase !== "measure"))
  )
    return idle("等待本次首测或独立复测的采集记录。");
  const source: BlueprintBlochSource = {
    workflowId: workflow.id,
    nodeId: node.id,
    attemptId,
    operationId: op,
    ...(node.resourceId ? { resourceId: node.resourceId } : {}),
  };
  const progress = operationProgress(node, source);
  const activity = (): BlueprintBlochEvidence =>
    progress
      ? {
          kind: "activity",
          title: "已收到采集进度",
          detail: "已完成行数来自执行回执，等待这一操作的逐点读数。",
          source,
          progress,
          pinned: false,
        }
      : {
          ...idle(live.status === "reconnecting" ? "正在重连，尚无本轮可核对的读数。" : "尚未收到本轮首个已完成点。"),
          source,
        };
  if (
    buffer.operationId !== op ||
    !scope.operationId ||
    !page ||
    page.operationId !== op ||
    page.source !== "live_acquired_points" ||
    page.quality !== "unverified" ||
    !buffer.points.length
  )
    return activity();

  let point: LivePoint | undefined;
  if (live.pinned) {
    const selected = live.selectedPoint;
    point = selected && buffer.points.find(p => samePoint(p, selected));
  } else {
    // Cursors are issued in file-registration order. Axis values and randomized base indices do not track arrival.
    for (const p of buffer.points) if (p.operationId === op && (!point || p.cursor > point.cursor)) point = p;
  }
  if (!point || !confirmedPoint(point, op) || point.cursor > buffer.cursor) return activity();
  const i = point.meanI,
    q = point.meanQ,
    magnitude = Math.hypot(i, q);
  if (!finite(magnitude)) return activity();
  const phaseRad = magnitude === 0 ? null : Math.atan2(q, i);
  const axis = pointAxis(point, live.axis);
  const title = live.pinned
    ? "选中采集点"
    : live.status === "reconnecting"
      ? "重连前的采集点"
      : live.status === "terminal"
        ? "归档采集点"
        : page.hasMore
          ? "已载入的最近采集点"
          : "最近采集点";
  return {
    kind: "iq",
    title,
    detail: "解调读出相位来自平均 I/Q；当前点未附量子态层析或激发态概率标定。",
    pinned: live.pinned,
    ...(progress ? { progress } : {}),
    ...(axis ? { axis } : {}),
    source: {
      ...source,
      jobId: point.jobId,
      pointIndex: point.pointIndex,
      baseIndex: point.baseIndex,
      capture: point.capture,
      cursor: point.cursor,
      shots: point.shots,
      pointSha256: point.pointSha256,
    },
    iq: { i, q, magnitude, phaseRad, phaseDeg: phaseRad === null ? null : (phaseRad * 180) / Math.PI, unit: "a.u." },
  };
}
