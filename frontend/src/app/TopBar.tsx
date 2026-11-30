import { ArrowRight, ChevronRight, Moon, RefreshCw, Sun, X } from "lucide-react";
import type { ReactNode } from "react";
import type { ConnectionState } from "../lib/remoteGateway";
import { connectionLabels } from "./labels";

export function TopBar({
  title,
  connection,
  theme,
  attention,
  onReload,
  onToggleTheme,
}: {
  title: string;
  connection: ConnectionState;
  theme: "dark" | "light";
  /** The attention queue, once the workspace is known. */
  attention?: ReactNode;
  onReload: () => void;
  onToggleTheme: () => void;
}) {
  return (
    <header className="global-bar">
      <div className="breadcrumb">
        <span>工作空间</span>
        <ChevronRight size={13} />
        <b>{title}</b>
      </div>
      <div className="bar-actions">
        {attention}
        <span className={`rp-live ${connection}`} role="status">
          <i />
          {connectionLabels[connection]}
        </span>
        <button className="icon-button" onClick={onReload} aria-label="刷新连接" title="刷新连接">
          <RefreshCw size={17} />
        </button>
        <button className="icon-button" onClick={onToggleTheme} aria-label="切换主题" title="切换主题">
          {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
        </button>
      </div>
    </header>
  );
}

export function ErrorBanner({
  message,
  onRefreshTask,
  onDismiss,
}: {
  message: string;
  /** Present when a command was sent but its receipt never arrived. */
  onRefreshTask?: () => void;
  onDismiss: () => void;
}) {
  return (
    <div className="rp-error" role="alert">
      <span>{message}</span>
      {onRefreshTask && (
        <button className="secondary" onClick={onRefreshTask}>
          刷新任务
        </button>
      )}
      <button onClick={onDismiss} aria-label="关闭错误">
        <X size={15} />
      </button>
    </div>
  );
}

export function AppFooter({ nodesWithData, onOpenSettings }: { nodesWithData: number; onOpenSettings: () => void }) {
  return (
    <footer className="app-footer">
      <span>
        <i />
        超导量子自进化测控平台 <b>v2 · Local</b>
      </span>
      <span>{nodesWithData ? `${nodesWithData} 个节点已有数据` : ""}</span>
      <button onClick={onOpenSettings}>
        运行环境 <ArrowRight size={11} />
      </button>
    </footer>
  );
}
