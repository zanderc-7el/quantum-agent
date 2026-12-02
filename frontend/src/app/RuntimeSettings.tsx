import { RefreshCw } from "lucide-react";
import type { AdapterIdentity, Catalog, ExperimentNode, Workflow } from "../types";
import type { ConnectionState, Health, RemoteGateway } from "../lib/remoteGateway";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import LocalArchivePanel from "../components/LocalArchivePanel";
import StationOverview from "../components/StationOverview";
import { HardwareStatus, jsonText } from "../components/RemotePanels";
import { connectionLabels } from "./labels";

/** Read-only view of the local service, the model service and the measurement executor. */
export default function RuntimeSettings({
  gateway,
  workspaceApi,
  workflow,
  node,
  catalog,
  health,
  connection,
  adapter,
  onRecheck,
}: {
  gateway: RemoteGateway;
  workspaceApi: WorkspaceGateway;
  workflow?: Workflow;
  node?: ExperimentNode;
  catalog?: Catalog;
  health?: Health;
  connection: ConnectionState;
  adapter?: AdapterIdentity;
  onRecheck: () => void;
}) {
  return (
    <>
      <h2>运行环境与连接</h2>
      <StationOverview
        api={workspaceApi}
        workflow={workflow}
        selected={node}
        connected={connection === "live"}
        settings
      />
      <LocalArchivePanel gateway={gateway} />
      <details>
        <summary>服务连接</summary>
        <p>
          {location.origin}/api · {connectionLabels[connection]}
        </p>
      </details>
      <details>
        <summary>智能体服务高级信息</summary>
        <pre>{jsonText(health?.agent ?? { status: "正在检查" })}</pre>
      </details>
      <h3>测量执行器</h3>
      <HardwareStatus hardware={health?.hardware} adapter={adapter} />
      <details>
        <summary>硬件高级信息</summary>
        <pre>{jsonText(health?.hardware ?? { status: "正在检查" })}</pre>
      </details>
      <h3>登记资源</h3>
      <p>
        {catalog?.resources.length ?? 0} 个资源 · 蓝图版本 {catalog?.blueprint.version ?? "—"}
      </p>
      <button className="primary" onClick={onRecheck}>
        <RefreshCw size={15} />
        重新检查
      </button>
    </>
  );
}
