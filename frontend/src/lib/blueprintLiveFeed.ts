import type { Attempt, ExperimentNode, NodeDetail, Workflow } from "../types.ts";
import { emptyLiveSeries, mergeLiveSeries } from "./liveSeries.ts";
import type { LivePoint, LiveSeriesBuffer, LiveSeriesPage } from "./liveSeries.ts";

export interface BlueprintLiveScope {
  workflowId: string;
  nodeId: string;
  attemptId?: string;
  operationId: string | null;
  phase: "measure" | "verify" | "unknown";
}
export interface BlueprintLiveContext {
  scope: BlueprintLiveScope;
  buffer: LiveSeriesBuffer;
  page?: LiveSeriesPage;
  error: string;
  status: "waiting" | "live" | "reconnecting" | "terminal";
  axis: string;
  selectedPoint?: LivePoint;
  pinned: boolean;
}
export interface LiveFeedBinding {
  key: string;
  workflowId: string;
  nodeId: string;
  attemptId?: string;
  expectedOperationId?: string;
  archived: boolean;
}
export interface LiveFeedSnapshot {
  bindingKey: string;
  buffer: LiveSeriesBuffer;
  page?: LiveSeriesPage;
  error: string;
  status: BlueprintLiveContext["status"];
}
export interface BlueprintDetailSnapshot {
  workflowId: string;
  nodeId: string;
  value: NodeDetail;
}
const text = (x: unknown): x is string => typeof x === "string" && x.length > 0;

/** SSE point progress is not a subscription boundary. Attempt and operation are. */
export function liveFeedBinding(workflowId: string, node: ExperimentNode, archived = false): LiveFeedBinding {
  const attemptId = text(node.latestAttemptId) ? node.latestAttemptId : undefined;
  const own = (x: unknown) =>
    attemptId && text(x) && [attemptId + "/measure", attemptId + "/verify"].includes(x) ? x : undefined;
  const telemetry = node.telemetry;
  const telemetryMatches = !telemetry?.controllerAttemptId || telemetry.controllerAttemptId === attemptId;
  const recorded = telemetryMatches
    ? (own(telemetry?.controllerOperationId) ?? own(telemetry?.operationId))
    : undefined;
  const provenance = node.result?.provenance;
  const result = own(
    provenance && typeof provenance === "object" && !Array.isArray(provenance)
      ? (provenance as Record<string, unknown>).operationId
      : undefined,
  );
  const expectedOperationId = attemptId
    ? node.engineState === "verifying"
      ? attemptId + "/verify"
      : (recorded ?? result ?? attemptId + "/measure")
    : undefined;
  return {
    key: JSON.stringify([workflowId, node.id, attemptId, expectedOperationId, archived]),
    workflowId,
    nodeId: node.id,
    attemptId,
    expectedOperationId,
    archived,
  };
}
export function liveFeedScope(binding: LiveFeedBinding, operationId: string | null): BlueprintLiveScope {
  const phase =
    operationId && binding.attemptId && operationId === binding.attemptId + "/measure"
      ? "measure"
      : operationId && binding.attemptId && operationId === binding.attemptId + "/verify"
        ? "verify"
        : "unknown";
  return {
    workflowId: binding.workflowId,
    nodeId: binding.nodeId,
    ...(binding.attemptId ? { attemptId: binding.attemptId } : {}),
    operationId,
    phase,
  };
}
export const livePointIdentity = (point: LivePoint) =>
  JSON.stringify([point.operationId, point.jobId, point.capture, point.pointIndex]);
/** Reuse the inspector's existing GET; current configuration is never substituted
 * for the immutable attempt's measurement parameters. */
export function blueprintAttemptContext(
  workflow: Workflow,
  node: ExperimentNode,
  snapshot?: BlueprintDetailSnapshot,
): { attempt?: Attempt; adapterId?: string; adapterProfileHash?: string } {
  if (
    !snapshot ||
    snapshot.workflowId !== workflow.id ||
    snapshot.nodeId !== node.id ||
    snapshot.value.node.id !== node.id ||
    snapshot.value.node.latestAttemptId !== node.latestAttemptId
  )
    return {};
  if (
    liveFeedBinding(workflow.id, snapshot.value.node).expectedOperationId !==
    liveFeedBinding(workflow.id, node).expectedOperationId
  )
    return {};
  const attempt = snapshot.value.attempts.find(a => a.id === node.latestAttemptId && a.nodeId === node.id);
  if (!attempt || attempt.operationId !== attempt.id + "/measure") return {};
  const binding = attempt.executionBinding;
  if (binding !== undefined) {
    if (
      !binding ||
      !["qcal-attempt-execution-binding/1", "qcal-smart-attempt-execution-binding/1"].includes(
        String(binding.schema),
      ) ||
      binding.workflowId !== workflow.id ||
      binding.nodeId !== node.id ||
      binding.attemptId !== attempt.id ||
      binding.resourceId !== (node.resourceId ?? node.qubits) ||
      binding.procedureId !== node.procedureId ||
      binding.baseAdapterId !== workflow.adapterId ||
      binding.baseAdapterProfileHash !== workflow.adapterProfileHash ||
      binding.selectionOperationId !== attempt.operationId ||
      binding.verificationOperationId !== attempt.id + "/verify" ||
      !text(binding.adapterId) ||
      !text(binding.adapterProfileHash)
    )
      return { attempt };
    return { attempt, adapterId: binding.adapterId, adapterProfileHash: binding.adapterProfileHash };
  }
  return { attempt, adapterId: workflow.adapterId, adapterProfileHash: workflow.adapterProfileHash };
}
export function newestLivePoint(points: LivePoint[]): LivePoint | undefined {
  return points.reduce<LivePoint | undefined>((last, p) => (!last || p.cursor > last.cursor ? p : last), undefined);
}
export function emptyLiveFeed(binding: LiveFeedBinding): LiveFeedSnapshot {
  return { bindingKey: binding.key, buffer: emptyLiveSeries(), error: "", status: "waiting" };
}

/** The existing curve and the linked Bloch card share this single GET loop.
 * A disposed generation cannot publish, even if fetch ignores cancellation.
 */
export function subscribeLiveFeed(options: {
  binding: LiveFeedBinding;
  read: (after: number, operationId: string | null, signal: AbortSignal) => Promise<LiveSeriesPage>;
  onValue: (value: LiveFeedSnapshot) => void;
  schedule?: (callback: () => void, delay: number) => ReturnType<typeof setTimeout>;
  cancel?: (timer: ReturnType<typeof setTimeout>) => void;
}) {
  const schedule = options.schedule ?? setTimeout,
    cancel = options.cancel ?? clearTimeout,
    binding = options.binding;
  let active = true,
    current = emptyLiveSeries(),
    page: LiveSeriesPage | undefined,
    timer: ReturnType<typeof setTimeout> | undefined,
    request: AbortController | undefined,
    deadline: ReturnType<typeof setTimeout> | undefined;
  const publish = (error = "", status: LiveFeedSnapshot["status"] = current.points.length ? "live" : "waiting") => {
    if (active) options.onValue({ bindingKey: binding.key, buffer: current, page, error, status });
  };
  const poll = async () => {
    request = new AbortController();
    const controller = request;
    let timedOut = false,
      finished = false;
    deadline = schedule(() => {
      timedOut = true;
      controller.abort();
    }, 10000);
    try {
      const response = await options.read(current.cursor, current.operationId, controller.signal);
      if (!active || controller.signal.aborted) return;
      if (
        response.operationId &&
        binding.attemptId &&
        ![binding.attemptId + "/measure", binding.attemptId + "/verify"].includes(response.operationId)
      )
        throw Error("采集摘要与当前尝试不一致，等待同步");
      if (response.operationId && binding.expectedOperationId && response.operationId !== binding.expectedOperationId)
        throw Error("首测与独立复测正在切换，等待本轮采集摘要");
      current = mergeLiveSeries(current, response);
      page = response;
      finished = !!(
        (response.terminal && !response.hasMore && !response.pending) ||
        (binding.archived && !response.operationId && !response.hasMore)
      );
      publish("", finished ? "terminal" : current.points.length ? "live" : "waiting");
    } catch (cause) {
      if (active && (timedOut || !controller.signal.aborted))
        publish(
          timedOut ? "实时采集摘要请求超时" : cause instanceof Error ? cause.message : "实时采集摘要暂时不可用",
          "reconnecting",
        );
    } finally {
      if (deadline !== undefined) cancel(deadline);
      deadline = undefined;
      if (active && !finished) timer = schedule(() => void poll(), 2500);
    }
  };
  publish();
  void poll();
  return () => {
    active = false;
    if (timer !== undefined) cancel(timer);
    if (deadline !== undefined) cancel(deadline);
    request?.abort();
  };
}
