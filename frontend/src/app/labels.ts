import type { ConnectionState } from "../lib/remoteGateway";
import type { WorkspaceView } from "../lib/resultComparisonRoute";

export const viewTitles: Record<WorkspaceView, string> = {
  dashboard: "实验任务",
  blueprint: "蓝图版工作流",
  manual: "手动实验",
  chat: "任务报告与讨论",
  agent: "总 Agent",
  chips: "设备与芯片",
  campaigns: "实验任务",
  science: "实验分析",
};

export const statusNames: Record<string, string> = {
  draft: "草稿",
  queued: "排队中",
  running: "运行中",
  attention: "待决策",
  paused: "已暂停",
  completed: "已完成",
  failed: "失败",
  aborted: "已终止",
};

export const connectionLabels: Record<ConnectionState, string> = {
  connecting: "连接中",
  live: "事件流在线",
  reconnecting: "正在重连",
  offline: "连接中断",
};

/** Shown when an edit in the parameter panel would be lost by leaving the current object. */
export const DIRTY_RESTORE = "请先保存或恢复参数修改";
/** Shown when an edit in the parameter panel blocks an action on the same object. */
export const DIRTY_CANCEL = "请先保存或取消参数修改";
