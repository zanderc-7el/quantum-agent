import type { ResultComparisonSource } from "./resultComparisonSource";

const views = ["dashboard", "blueprint", "experiment", "manual", "chat", "agent", "chips", "campaigns", "science"] as const;
export type WorkspaceView = (typeof views)[number];
export type WorkspaceRoute = { view: WorkspaceView; comparisonSource?: ResultComparisonSource };

export function workspaceRoute(hash: string): WorkspaceRoute {
  const [name, search] = hash.replace(/^#/, "").split("?", 2);
  const view = views.find(item => item === name) ?? "agent";
  if (view !== "science" || !search) return { view };
  const params = new URLSearchParams(search);
  if (params.has("panel") && params.get("panel") !== "signals") return { view };
  const workflowId = params.get("workflow");
  const nodeId = params.get("node");
  const attemptId = params.get("attempt");
  const stage = params.get("stage");
  const operationId = params.get("operation");
  const qutip = params.get("engine") === "qutip";
  if (qutip && ((stage !== "measure" && stage !== "verify") || operationId !== attemptId + "/" + stage || params.has("panel"))) {
    return { view };
  }
  return workflowId && nodeId && attemptId
    ? {
        view,
        comparisonSource: {
          workflowId,
          nodeId,
          attemptId,
          ...(params.get("panel") === "signals" ? { panel: "signals" as const } : {}),
          ...(qutip && (stage === "measure" || stage === "verify") && operationId
            ? { engine: "qutip" as const, stage, operationId }
            : {}),
        },
      }
    : { view };
}

export function workspaceHash({ view, comparisonSource }: WorkspaceRoute): string {
  if (view !== "science" || !comparisonSource) return "#" + view;
  const { workflowId, nodeId, attemptId } = comparisonSource;
  const search = new URLSearchParams({ workflow: workflowId, node: nodeId, attempt: attemptId });
  if (comparisonSource.panel) search.set("panel", comparisonSource.panel);
  if (comparisonSource.engine && comparisonSource.stage && comparisonSource.operationId) {
    search.set("engine", comparisonSource.engine);
    search.set("stage", comparisonSource.stage);
    search.set("operation", comparisonSource.operationId);
  }
  return "#science?" + search.toString();
}
