import type { ExperimentNode, Workflow } from "../types.ts";
import type { WorkspaceView } from "./resultComparisonRoute.ts";

export const blueprintStorageKey = (project: string) => "qcal-blueprint-workflow/1:" + project;
export function blueprintLinkedId(view: WorkspaceView, search: string): string | null {
  return view === "blueprint" ? new URLSearchParams(search).get("workflow") : null;
}
export function blueprintRouteUrl(current: string, view: WorkspaceView, hash: string, explicitId?: string) {
  const url = new URL(current);
  // A link names a task on the blueprint only. Leaving it must not pin the next navigation.
  url.searchParams.delete("workflow");
  if (view !== "science" || hash.startsWith("#science?")) {
    url.searchParams.delete("qutipJob");
    url.searchParams.delete("qutipPublications");
  }
  if (view === "blueprint" && explicitId) url.searchParams.set("workflow", explicitId);
  url.hash = hash;
  return url.pathname + url.search + url.hash;
}
export function nodeHasAcquiredPoints(node: ExperimentNode): boolean {
  const attempt = node.latestAttemptId;
  if (!attempt) return false;
  const matches = (op: unknown) => op === attempt + "/measure" || op === attempt + "/verify";
  const t = node.telemetry;
  if (
    t &&
    t.controllerAttemptId === attempt &&
    matches(t.controllerOperationId) &&
    typeof t.completedRows === "number" &&
    Number.isSafeInteger(t.completedRows) &&
    t.completedRows > 0 &&
    typeof t.totalRows === "number" &&
    Number.isSafeInteger(t.totalRows) &&
    t.totalRows >= t.completedRows
  )
    return true;
  const r = node.result;
  if (r?.dataKind !== "real" || !matches(r.sourceRunId)) return false;
  return Boolean(
    r.series?.some(
      trace =>
        !trace.fit &&
        Array.isArray(trace.x) &&
        Array.isArray(trace.y) &&
        trace.x.length === trace.y.length &&
        trace.x.some((x, i) => Number.isFinite(x) && Number.isFinite(trace.y[i])),
    ),
  );
}
export function blueprintRecordedNode(workflow: Workflow): ExperimentNode | undefined {
  if (workflow.mode !== "real") return;
  const current = workflow.nodes.find(n => n.id === workflow.currentNodeId);
  if (current && nodeHasAcquiredPoints(current)) return current;
  return workflow.nodes.find(nodeHasAcquiredPoints);
}
function liveAcquisition(workflow: Workflow) {
  const current = workflow.nodes.find(node => node.id === workflow.currentNodeId);
  return (
    workflow.mode === "real" &&
    workflow.status === "running" &&
    current?.status === "running" &&
    !!current.latestAttemptId &&
    (current.engineState === "acquiring" || current.engineState === "verifying")
  );
}
export function suggestedBlueprint(workflows: Workflow[]): Workflow | undefined {
  return workflows.find(liveAcquisition) ?? workflows.find(w => blueprintRecordedNode(w)) ?? workflows[0];
}
export function selectedBlueprintWorkflow(
  workflows: Workflow[],
  linkedId: string | null,
  selectedId: string,
  remembered: string,
  automatic: string,
): Workflow | undefined {
  const find = (id: string) => workflows.find(w => w.id === id);
  // An explicit link outside the accessible catalog never falls through to a different user's result.
  if (linkedId !== null) return find(linkedId);
  return find(selectedId) ?? find(remembered) ?? find(automatic) ?? suggestedBlueprint(workflows);
}
export function alternativeBlueprintRecording(workflows: Workflow[], selected: Workflow, node: ExperimentNode) {
  if (nodeHasAcquiredPoints(node)) return;
  const own = blueprintRecordedNode(selected);
  if (own) return { workflow: selected, node: own };
  for (const w of workflows) {
    const n = blueprintRecordedNode(w);
    if (n) return { workflow: w, node: n };
  }
}
