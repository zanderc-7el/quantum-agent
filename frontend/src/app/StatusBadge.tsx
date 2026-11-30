import type { Workflow } from "../types";
import { statusNames } from "./labels";

export function workflowStatusText(workflow: Workflow): string {
  if (workflow.status === "completed") {
    if (workflow.mode === "replay") return "回放已完成";
    if (workflow.coverage === "working_point")
      return `所选 ${workflow.completionScope?.selectedNodeCount ?? workflow.nodes.length} 项已完成`;
  }
  return statusNames[workflow.status] ?? workflow.status;
}

export default function StatusBadge({ workflow }: { workflow: Workflow }) {
  return (
    <span className={`status status-${workflow.status}`}>
      <i />
      {workflowStatusText(workflow)}
    </span>
  );
}
