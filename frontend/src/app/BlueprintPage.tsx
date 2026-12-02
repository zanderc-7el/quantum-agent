import { useState } from "react";
import { createPortal } from "react-dom";
import { ArrowLeft, Boxes, CheckCheck, Download, MessageSquare, Pause, Play, Square } from "lucide-react";
import type {
  AdapterIdentity,
  BiasStartCommand,
  Catalog,
  ExperimentNode,
  Policy,
  RemoteAction,
  Workflow,
} from "../types";
import { reportUrl } from "../lib/remoteGateway";
import type { Health, RemoteGateway } from "../lib/remoteGateway";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import StationOverview from "../components/StationOverview";
import type { WorkspaceView } from "../lib/resultComparisonRoute";
import { currentResultComparisonSource, type ResultComparisonSource } from "../lib/resultComparisonSource";
import { blueprintAttemptContext } from "../lib/blueprintLiveFeed";
import type { BlueprintDetailSnapshot } from "../lib/blueprintLiveFeed";
import { engineLabel } from "../lib/runtimeLabels";
import { isManualWorkflow, workflowControls, workflowPolicyLabel } from "../lib/workflowControls";
import type { StopAction } from "../lib/workflowStopGate";
import {
  HardwareStatus,
  MeasurementProgress,
  RealFlowCanvas,
  RealNodeInspector,
  RealResult,
  StageSummary,
} from "../components/RemotePanels";
import LiveBlochPanel from "../components/LiveBlochPanel";
import LiveMeasurementSeries from "../components/LiveMeasurementSeries";
import LocalArchivePanel from "../components/LocalArchivePanel";
import ManualStepPanel, { ExecutionModeSelector } from "../components/ManualStepPanel";
import RbDiagnostic from "../components/RbDiagnostic";
import ReadoutWithdrawal from "../components/ReadoutWithdrawal";
import ReportExportButton from "../components/ReportExportButton";
import SmartQ11Progress from "../components/SmartQ11Progress";
import SupplementalAcceptance from "../components/SupplementalAcceptance";
import WorkflowActivity from "../components/WorkflowActivity";
import WorkflowBudget from "../components/WorkflowBudget";
import { WorkingPointScope } from "../components/WorkflowCoverage";
import WorkflowElapsed from "../components/WorkflowElapsed";
import "../components/blueprint-live-feed.css";
import StatusBadge from "./StatusBadge";

export interface BlueprintPageProps {
  gateway: RemoteGateway;
  workspaceApi: WorkspaceGateway;
  connected: boolean;
  workflow: Workflow;
  node: ExperimentNode;
  workflows: Workflow[];
  catalog?: Catalog;
  health?: Health;
  adapter?: AdapterIdentity;
  controls?: ReturnType<typeof workflowControls>;
  pendingStop?: StopAction;
  busy: boolean;
  parameterDirty: boolean;
  /** True when the user picked a node by hand instead of following the node being acquired. */
  nodePinned: boolean;
  /** Another node or task that does have recorded points, offered when this node has none. */
  otherBlueprintRecording?: { workflow: Workflow; node: ExperimentNode };
  onNavigate: (view: WorkspaceView) => void;
  onAction: (action: RemoteAction, targetNodeId?: string, confirmation?: BiasStartCommand) => Promise<void>;
  onPolicy: (value: Policy) => Promise<void>;
  onSelectNode: (id: string) => void;
  onReturnToLive: () => void;
  onOpenManual: () => void;
  onOpenWorkflow: (workflow: Workflow) => void;
  onOpenBlueprint: (workflow: Workflow, nodeId?: string) => void;
  onCompareResult: (source: ResultComparisonSource) => void;
  onParameterDirty: (value: boolean) => void;
  onBusy: (value: boolean) => void;
}

export default function BlueprintPage({
  gateway,
  workspaceApi,
  connected,
  workflow,
  node,
  workflows,
  catalog,
  health,
  adapter,
  controls,
  pendingStop,
  busy,
  parameterDirty,
  nodePinned,
  otherBlueprintRecording,
  onNavigate,
  onAction,
  onPolicy,
  onSelectNode,
  onReturnToLive,
  onOpenManual,
  onOpenWorkflow,
  onOpenBlueprint,
  onCompareResult,
  onParameterDirty,
  onBusy,
}: BlueprintPageProps) {
  // The live Bloch panel is rendered by the measurement series but shown beside the canvas.
  const [blueprintLiveHost, setBlueprintLiveHost] = useState<HTMLDivElement | null>(null);
  const [blueprintDetail, setBlueprintDetail] = useState<BlueprintDetailSnapshot>();
  return (
    <main className="blueprint-page page-enter">
      <div className="blueprint-header">
        <div>
          <button className="back-link" onClick={() => onNavigate("dashboard")}>
            <ArrowLeft size={13} />
            全部工作流
          </button>
          <div className="blueprint-title">
            <h1>{workflow.name}</h1>
            <StatusBadge workflow={workflow} />
            <span className={`rp-mode ${workflow.mode}`}>{workflow.mode === "real" ? "真实测量" : "历史实测回放"}</span>
            {workflow.mode === "real" && <span className="rp-mode">{workflowPolicyLabel(workflow)}</span>}
          </div>
          <div className="blueprint-meta">
            <span>
              <Boxes size={13} />
              {workflow.machine} / {workflow.target}
            </span>
            <WorkflowElapsed workflow={workflow} />
            <span>
              版本 {workflow.revision} · {engineLabel(workflow.engineState)}
            </span>
          </div>
        </div>
        <div className="heading-actions">
          <ReportExportButton key={workflow.id} gateway={gateway} workflow={workflow} />
          <a
            className="secondary rp-link-button"
            href={reportUrl(workflow.id)}
            download={`${workflow.target}-实测报告.html`}
          >
            <Download size={15} />
            下载图文报告
          </a>
          <button className="secondary" onClick={() => onNavigate("chat")}>
            <MessageSquare size={15} />
            任务对话
          </button>
          {controls?.start && (
            <button className="primary" disabled={busy} onClick={() => void onAction("start")}>
              <Play size={15} />
              开始{workflow.mode === "replay" ? "回放" : "运行"}
            </button>
          )}
          {controls?.pause && (
            <button className="secondary" disabled={!!pendingStop} onClick={() => void onAction("pause")}>
              <Pause size={15} />
              {pendingStop === "pause" ? "正在请求暂停…" : "暂停"}
            </button>
          )}
          {controls?.resume && (
            <button className="primary" disabled={busy} onClick={() => void onAction("resume")}>
              <Play size={15} />
              继续
            </button>
          )}
          {["running", "paused", "attention", "queued"].includes(workflow.status) && (
            <button className="secondary" disabled={pendingStop === "abort"} onClick={() => void onAction("abort")}>
              <Square size={13} />
              {pendingStop === "abort" ? "正在请求终止…" : "终止"}
            </button>
          )}
        </div>
      </div>
      {workflow.mode === "real" && (
        <ExecutionModeSelector
          policy={workflow.policy}
          disabled={busy || parameterDirty || !controls?.policy}
          onChange={value => void onPolicy(value)}
        />
      )}
      <ManualStepPanel
        workflow={workflow}
        node={node}
        onSelect={onSelectNode}
        onAction={onAction}
        busy={busy}
        parameterDirty={parameterDirty}
      />
      {isManualWorkflow(workflow) && (
        <button className="secondary" disabled={parameterDirty} onClick={onOpenManual}>
          打开手动实验
        </button>
      )}
      <LocalArchivePanel gateway={gateway} workflowId={workflow.id} />
      <SmartQ11Progress workflow={workflow} workflows={workflows} onOpen={onOpenWorkflow} />
      <StageSummary catalog={catalog} workflow={workflow} />
      <WorkingPointScope workflow={workflow} />
      <WorkflowBudget key={workflow.id} workflow={workflow} gateway={gateway} />
      <SupplementalAcceptance key={`rules-${workflow.id}`} workflow={workflow} gateway={gateway} />
      <ReadoutWithdrawal key={`readout-${workflow.id}`} workflow={workflow} gateway={gateway} />
      <RbDiagnostic key={`rb-diagnostic-${workflow.id}`} workflow={workflow} gateway={gateway} />
      {workflow.mode === "real" && (
        <HardwareStatus
          hardware={health?.hardware}
          adapter={adapter}
          workflow={workflow}
          action={
            controls?.hardware ? (
              <button className="primary" disabled={busy} onClick={() => void onAction("confirm_hardware")}>
                <CheckCheck size={14} />
                {isManualWorkflow(workflow) ? "确认接线" : "确认交接并继续"}
              </button>
            ) : undefined
          }
        />
      )}
      <div className="blueprint-body">
        <section className="blueprint-main">
          <div className="canvas-top">
            <span className="live-label">
              {workflow.status !== "aborted" && <i />}
              {workflow.status === "aborted"
                ? "已终止任务 · 结果留档"
                : workflow.mode === "replay"
                  ? "历史证据回放"
                  : "测量执行引擎"}
            </span>
            <span>
              {workflow.mode === "replay"
                ? `${workflow.nodes.filter(item => item.result).length} / ${workflow.nodes.length} 节点已载入 · `
                : ""}
              {workflow.nodes.filter(item => item.status === "success").length} / {workflow.nodes.length} 节点已验证 ·
              蓝图 {workflow.blueprintVersion}
            </span>
          </div>
          <div className={workflow.mode === "real" ? "rp-blueprint-live-overview" : undefined}>
            <RealFlowCanvas workflow={workflow} selectedNodeId={node.id} onSelectNode={onSelectNode} />
            {workflow.mode === "real" && (
              <aside className="rp-blueprint-live-slot" aria-label="蓝图实时布洛赫视图">
                {workflow.currentNodeId && nodePinned && (
                  <button className="secondary rp-live-return" onClick={onReturnToLive}>
                    返回当前采集
                  </button>
                )}
                <div ref={setBlueprintLiveHost} />
              </aside>
            )}
          </div>
          <StationOverview
            key={workflow.id}
            api={workspaceApi}
            workflow={workflow}
            selected={node}
            connected={connected}
          />
          <div className="rp-selected-result">
            <div className="rp-section-heading">
              <h2>{node.label} · 测量结果</h2>
              <span>{node.result?.dataKind === "historical" ? "历史证据" : node.result ? "本轮采集" : "等待数据"}</span>
            </div>
            <MeasurementProgress node={node} workflow={workflow} />
            {workflow.mode === "real" && (
              <LiveMeasurementSeries
                key={`${workflow.id}-${node.id}`}
                gateway={gateway}
                workflowId={workflow.id}
                node={node}
                adapterId={workflow.adapterId}
                archived={workflow.status === "aborted"}
                renderLinkedPanel={live =>
                  blueprintLiveHost
                    ? createPortal(
                        <>
                          <LiveBlochPanel
                            workflow={workflow}
                            node={node}
                            live={live}
                            {...blueprintAttemptContext(workflow, node, blueprintDetail)}
                          />
                          {otherBlueprintRecording &&
                            !live.error &&
                            live.page?.availablePoints === 0 &&
                            !live.buffer.points.length && (
                              <div className="rp-live-alternative">
                                <p>当前节点尚无已登记采集点。</p>
                                <button
                                  type="button"
                                  className="secondary"
                                  onClick={() =>
                                    onOpenBlueprint(otherBlueprintRecording.workflow, otherBlueprintRecording.node.id)
                                  }
                                >
                                  查看有采集记录的
                                  {otherBlueprintRecording.workflow.id === workflow.id ? "节点" : "任务"} ·{" "}
                                  {otherBlueprintRecording.workflow.name} / {otherBlueprintRecording.node.label}
                                </button>
                              </div>
                            )}
                        </>,
                        blueprintLiveHost,
                      )
                    : null
                }
              />
            )}
            {node.engineState === "stale" && (
              <div className="rp-info">
                {node.attempt === 0 && !node.result ? "等待前置测量" : "前置参数已变化 · 以下结果待复测"}
              </div>
            )}
            <RealResult
              result={node.result}
              comparisonSource={currentResultComparisonSource(workflow, node)}
              signalSource={currentResultComparisonSource(workflow, node, "signals")}
              onCompareResult={onCompareResult}
            />
          </div>
          <WorkflowActivity events={workflow.events} />
        </section>
        <RealNodeInspector
          onDetail={setBlueprintDetail}
          onCompareResult={onCompareResult}
          gateway={gateway}
          workflow={workflow}
          node={node}
          onAction={onAction}
          onParameterDirty={onParameterDirty}
          busy={busy}
          hardware={health?.hardware}
          catalog={catalog}
          onBusy={onBusy}
        />
      </div>
    </main>
  );
}
