import type { Workflow } from "../types";
import type { ConnectionState } from "../lib/remoteGateway";
import type { ResultComparisonSource } from "../lib/resultComparisonSource";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import ScienceWorkbench from "../components/ScienceWorkbench";
import type { ScienceManualContext } from "../components/ScienceWorkbench";

export default function SciencePage({
  workflows,
  workflow,
  comparisonSource,
  comparisonKey,
  connection,
  gateway,
  onSelectWorkflow,
  onManual,
}: {
  workflows: Workflow[];
  workflow?: Workflow;
  comparisonSource?: ResultComparisonSource;
  /** Identity of the comparison deep link, so a new link remounts the workbench. */
  comparisonKey: string;
  connection: ConnectionState;
  gateway: WorkspaceGateway;
  onSelectWorkflow: (id: string) => void;
  onManual: (context: ScienceManualContext) => void;
}) {
  return (
    <section className="science-workspace">
      <label className="science-field">
        <span>关联实验</span>
        <select
          aria-label="分析关联实验"
          value={workflow?.id ?? ""}
          onChange={event => onSelectWorkflow(event.target.value)}
        >
          {!workflow && <option value="">选择关联实验</option>}
          {workflows.map(item => (
            <option key={item.id} value={item.id}>
              {item.target} · {item.name}
            </option>
          ))}
        </select>
      </label>
      {comparisonSource && !workflow ? (
        <p role="status">{connection === "live" ? "找不到来源工作流" : "正在读取来源工作流…"}</p>
      ) : (
        <ScienceWorkbench
          key={comparisonSource ? comparisonKey : (workflow?.id ?? "standalone")}
          comparisonSource={comparisonSource}
          gateway={gateway}
          workflow={workflow}
          onManual={onManual}
        />
      )}
    </section>
  );
}
