import {
  Activity,
  ArrowRight,
  Boxes,
  ChevronRight,
  Folder,
  GitBranch,
  LayoutDashboard,
  MessageSquare,
  Plus,
  Radio,
  Settings2,
  Sparkles,
} from "lucide-react";
import type { Workflow } from "../types";
import type { ConnectionState, LocalSession } from "../lib/remoteGateway";
import type { WorkspaceView } from "../lib/resultComparisonRoute";
import { modelProviderName } from "../lib/account";
import type { MembershipStatus } from "../lib/account";
import { MembershipEntry } from "../components/MembershipAccount";
import QuantumMark from "../components/QuantumMark";
import { statusNames, viewTitles } from "./labels";

const NAV = [
  { id: "agent", icon: MessageSquare },
  { id: "dashboard", icon: LayoutDashboard },
  { id: "manual", icon: Activity },
  { id: "blueprint", icon: GitBranch },
  { id: "science", icon: Radio },
  { id: "chat", icon: Folder },
  { id: "chips", icon: Settings2 },
] as const;

const RECENT_LIMIT = 5;

export interface AgentHealth {
  status?: string;
  configured?: boolean;
  model?: string;
  provider?: string;
}

/** The model line in the sidebar: the account snapshot wins over the agent's own health report. */
export function modelStatus(account: MembershipStatus | undefined, accountUnavailable: boolean, agent?: AgentHealth) {
  const connection = account?.modelConnection;
  const active = connection ? connection.active : agent?.configured;
  if (accountUnavailable) return { title: "账户状态待刷新" };
  if (!active) return { title: "智能体等待模型连接" };
  return {
    title: `${modelProviderName(connection?.provider ?? agent?.provider)} · 已连接`,
    model: connection?.model ?? agent?.model,
  };
}

export default function Sidebar({
  view,
  workflows,
  currentWorkflowId,
  connection,
  session,
  account,
  accountUnavailable,
  agent,
  onNavigate,
  onOpenWorkflow,
  onCreate,
  onOpenSettings,
  onOpenAccount,
}: {
  view: WorkspaceView;
  workflows: Workflow[];
  currentWorkflowId?: string;
  connection: ConnectionState;
  session?: LocalSession;
  account?: MembershipStatus;
  accountUnavailable: boolean;
  agent?: AgentHealth;
  onNavigate: (view: WorkspaceView) => void;
  onOpenWorkflow: (workflow: Workflow) => void;
  onCreate: () => void;
  onOpenSettings: () => void;
  onOpenAccount: () => void;
}) {
  const model = modelStatus(account, accountUnavailable, agent);
  return (
    <aside className="sidebar">
      <button className="brand" onClick={() => onNavigate("dashboard")}>
        <QuantumMark />
        <span className="brand-name">
          <strong>
            <span>超导量子</span>
            <span>自进化测控平台</span>
          </strong>
        </span>
      </button>
      <div className="lab-select">
        <span className="lab-icon">
          <Boxes size={18} />
        </span>
        <div>
          <strong>八号机 · 测控工作空间</strong>
        </div>
        <span className={connection === "live" ? "lab-green" : "rp-connection-dot"} />
      </div>
      <div className="nav-label">工作空间</div>
      <nav className="main-nav" aria-label="工作空间">
        {NAV.map(({ id, icon: Icon }) => {
          const active = view === id || (id === "dashboard" && view === "campaigns");
          return (
            <button
              key={id}
              className={active ? "active" : ""}
              aria-current={active ? "page" : undefined}
              onClick={() => onNavigate(id)}
            >
              <Icon size={19} />
              <span>
                <strong>{viewTitles[id]}</strong>
              </span>
            </button>
          );
        })}
      </nav>
      <div className="sidebar-divider" />
      <div className="nav-label">
        最近工作流
        <button aria-label="新建工作流" onClick={onCreate}>
          <Plus size={15} />
        </button>
      </div>
      <div className="recent-list">
        {workflows.slice(0, RECENT_LIMIT).map(item => (
          <button
            key={item.id}
            className={currentWorkflowId === item.id ? "chosen" : ""}
            onClick={() => onOpenWorkflow(item)}
            title={`${item.name} · ${statusNames[item.status] ?? item.status}`}
          >
            <Folder size={15} />
            <span>{item.name}</span>
            <i className={`dot dot-${item.status}`} />
          </button>
        ))}
      </div>
      <div className="sidebar-bottom">
        <div className="sandbox-card">
          <Sparkles size={17} />
          <strong>{model.title}</strong>
          {model.model && <p>{model.model}</p>}
          <button onClick={onOpenSettings}>
            查看运行环境 <ArrowRight size={13} />
          </button>
        </div>
        <MembershipEntry status={account} onOpen={onOpenAccount} />
        <button className="settings-link" onClick={onOpenSettings}>
          <Settings2 size={17} />
          <span>工作空间与连接</span>
          <ChevronRight size={14} />
        </button>
        <div className="profile">
          <div className="avatar">{session?.actor.displayName.slice(0, 2) ?? "本地"}</div>
          <div>
            <strong>{session?.actor.displayName ?? "正在获取会话"}</strong>
            <small>{session?.actor.role === "leader" ? "管理权限" : "操作权限"}</small>
          </div>
        </div>
      </div>
    </aside>
  );
}
