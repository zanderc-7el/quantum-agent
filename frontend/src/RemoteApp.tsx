import { useEffect, useMemo, useRef, useState } from "react";
import "./app/styleOrder";
import type { BiasStartCommand, BiasStartIntent, CreateWorkflowInput, Policy, RemoteAction, Workflow } from "./types";
import { ApiError, createRemoteGateway } from "./lib/remoteGateway";
import { useWorkflowStore } from "./lib/useWorkflowStore";
import { createWorkspaceGateway } from "./lib/workspaceGateway";
import {
  alternativeBlueprintRecording,
  blueprintLinkedId,
  blueprintRouteUrl,
  blueprintStorageKey,
  selectedBlueprintWorkflow,
} from "./lib/blueprintWorkflowSelection";
import {
  workspaceHash,
  workspaceRoute,
  type WorkspaceRoute,
  type WorkspaceView as View,
} from "./lib/resultComparisonRoute";
import type { ResultComparisonSource } from "./lib/resultComparisonSource";
import { manualDraftInput, manualSelectionKey, selectedManualWorkflow } from "./lib/manualWorkspaceSelection";
import { launchSmartQ11 } from "./lib/smartQ11Launch";
import type { TaskFilter } from "./lib/taskList";
import { isManualWorkflow, workflowControls } from "./lib/workflowControls";
import { defaultCoverage } from "./lib/workflowCoverage";
import { resetCreationBinding } from "./lib/workflowCreationBinding";
import { adapterIdentity, selectableResources } from "./lib/workflowResources";
import { createWorkflowStopGate } from "./lib/workflowStopGate";
import BiasStartConfirmation from "./components/BiasStartConfirmation";
import ManualExperimentWorkspace from "./components/ManualExperimentWorkspace";
import MembershipAccount from "./components/MembershipAccount";
import { EmptyState, RealChatReport } from "./components/RemotePanels";
import type { ScienceManualContext } from "./components/ScienceWorkbench";
import WorkflowCreationForm from "./components/WorkflowCreationForm";
import WorkflowFloatingChat from "./components/WorkflowFloatingChat";
import { AttentionQueue, Campaigns, ChipWiring, WorkspaceAgent } from "./components/WorkspaceControl";
import BlueprintPage from "./app/BlueprintPage";
import Dashboard from "./app/Dashboard";
import Dialog from "./app/Dialog";
import RuntimeSettings from "./app/RuntimeSettings";
import SciencePage from "./app/SciencePage";
import Sidebar from "./app/Sidebar";
import type { AgentHealth } from "./app/Sidebar";
import { AppFooter, ErrorBanner, TopBar } from "./app/TopBar";
import { DIRTY_CANCEL, DIRTY_RESTORE, viewTitles } from "./app/labels";
import { useRuntimeStatus } from "./app/useRuntimeStatus";
import { useTheme } from "./app/useTheme";

/**
 * The application shell: routing, the selected task and node, and every command
 * sent to the controller. Pages under ./app render what this component decides.
 */
export default function RemoteApp() {
  const gateway = useMemo(() => createRemoteGateway(), []);
  const store = useWorkflowStore(gateway);
  const workspaceApi = useMemo(() => createWorkspaceGateway(refresh => gateway.session(refresh)), [gateway]);
  const [error, setError] = useState("");
  const runtime = useRuntimeStatus(gateway, setError);
  const { session, catalog, health, account, accountUnavailable, connection } = runtime;
  const { theme, toggleTheme } = useTheme();
  const [route, setRoute] = useState(() => workspaceRoute(location.hash));
  const { view, comparisonSource } = route;
  const openRoute = (next: WorkspaceRoute, blueprintId?: string) => {
    const url = blueprintRouteUrl(location.href, next.view, workspaceHash(next), blueprintId);
    if (location.pathname + location.search + location.hash !== url) history.pushState(null, "", url);
    setRoute(next);
  };
  const setView = (next: View) => openRoute({ view: next });
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "instant" });
  }, [view]);
  const [workingPoint, setWorkingPoint] = useState<ScienceManualContext>();
  const [selectedId, setSelectedId] = useState(() => comparisonSource?.workflowId ?? "");
  const [manualSelectedId, setManualSelectedId] = useState("");
  const [manualOpenToken, setManualOpenToken] = useState(0);
  const manualCreating = useRef(false);
  const manualSelectionTouched = useRef(false);
  const restoredManualProject = useRef("");
  const [selectedNodeId, setSelectedNodeId] = useState("");
  const [search, setSearch] = useState("");
  const [taskFilter, setTaskFilter] = useState<TaskFilter>("all");
  const [modal, setModal] = useState<"create" | "settings" | "account" | null>(null);
  const [busy, setBusy] = useState(false);
  const [biasStartIntent, setBiasStartIntent] = useState<BiasStartIntent>();
  const [parameterDirty, setParameterDirty] = useState(false);
  /** True, and tells the user why, when an unsaved parameter edit blocks the requested change. */
  const blockedByEdit = (message = DIRTY_RESTORE) => {
    if (!parameterDirty) return false;
    setError(message);
    return true;
  };
  const stopGate = useMemo(() => createWorkflowStopGate(), []);
  const [, refreshStopState] = useState(0);
  const commandMessage = useRef(0);
  const [unconfirmedCommand, setUnconfirmedCommand] = useState<{ workflowId: string; sequence: number }>();
  const [form, setForm] = useState<CreateWorkflowInput>({
    name: "",
    machine: "八号机",
    qubits: 1,
    target: "",
    type: "adaptive",
    policy: "threshold",
    scenario: "normal",
    experiment: "single",
    mode: "replay",
    coverage: "main",
    resourceIds: [],
  });
  const workflows = store.state.workflows;
  const project = health?.projectId && health?.projectRoot ? `${health.projectId}:${health.projectRoot}` : "";
  const linkedBlueprintId = blueprintLinkedId(view, location.search);
  const rememberedBlueprintId = useMemo(() => {
    if (!project || view !== "blueprint") return "";
    try {
      return localStorage.getItem(blueprintStorageKey(project)) ?? "";
    } catch {
      return "";
    }
  }, [project, view]);
  const [automaticBlueprint, setAutomaticBlueprint] = useState<{ project: string; id: string }>();
  const workflow = comparisonSource
    ? workflows.find(item => item.id === comparisonSource.workflowId)
    : view === "manual"
      ? selectedManualWorkflow(workflows, manualSelectedId)
      : view === "blueprint"
        ? project || linkedBlueprintId !== null || selectedId
          ? selectedBlueprintWorkflow(
              workflows,
              linkedBlueprintId,
              selectedId,
              rememberedBlueprintId,
              automaticBlueprint?.project === project ? automaticBlueprint.id : "",
            )
          : undefined
        : (workflows.find(item => item.id === selectedId) ?? workflows[0]);
  const node =
    workflow?.nodes.find(item => item.id === selectedNodeId) ??
    workflow?.nodes.find(item => item.id === workflow.currentNodeId) ??
    workflow?.nodes.find(item => ["running", "attention"].includes(item.status)) ??
    workflow?.nodes[0];
  useEffect(() => {
    if (view !== "blueprint" || !project || !workflow) return;
    if (linkedBlueprintId !== null || workflow.id === selectedId) {
      try {
        localStorage.setItem(blueprintStorageKey(project), workflow.id);
      } catch {
        /* The explicit URL still works without local storage. */
      }
    } else if (automaticBlueprint?.project !== project || automaticBlueprint.id !== workflow.id) {
      setAutomaticBlueprint({ project, id: workflow.id });
    }
  }, [view, project, linkedBlueprintId, selectedId, workflow?.id, automaticBlueprint]);
  const otherBlueprintRecording = useMemo(
    () =>
      view === "blueprint" && workflow && node ? alternativeBlueprintRecording(workflows, workflow, node) : undefined,
    [view, workflows, workflow, node],
  );
  const reload = () => {
    setError("");
    runtime.refresh();
    const receipt = unconfirmedCommand;
    const ids = [...new Set([workflow?.id, receipt?.workflowId].filter((id): id is string => !!id))];
    void Promise.all(ids.map(id => gateway.get(id)))
      .then(() => {
        setUnconfirmedCommand(current => (current === receipt ? undefined : current));
      })
      .catch(cause => setError(String(cause.message)));
  };
  useEffect(() => {
    if (!location.hash) history.replaceState(null, "", workspaceHash(route));
    const restore = () => {
      if (parameterDirty) {
        history.replaceState(null, "", workspaceHash(route));
        setError(DIRTY_RESTORE);
        return;
      }
      const next = workspaceRoute(location.hash);
      if (next.view === "blueprint") setSelectedNodeId("");
      if (next.comparisonSource) setSelectedId(next.comparisonSource.workflowId);
      setRoute(next);
    };
    window.addEventListener("hashchange", restore);
    window.addEventListener("popstate", restore);
    return () => {
      window.removeEventListener("hashchange", restore);
      window.removeEventListener("popstate", restore);
    };
  }, [route, parameterDirty]);
  useEffect(() => {
    if (!project || restoredManualProject.current === project) return;
    restoredManualProject.current = project;
    // Late health metadata must never replace an object already selected/edited.
    if (manualSelectionTouched.current || parameterDirty) return;
    try {
      setManualSelectedId(localStorage.getItem(manualSelectionKey(project)) ?? "");
    } catch {
      /* Storage may be disabled. */
    }
  }, [project, parameterDirty]);
  const selectManualWorkflow = (id: string) => {
    if (blockedByEdit()) return;
    manualSelectionTouched.current = true;
    setManualSelectedId(id);
    setSelectedId(id);
    setSelectedNodeId("");
    if (project)
      try {
        localStorage.setItem(manualSelectionKey(project), id);
      } catch {
        /* Current selection remains usable. */
      }
  };
  const navigate = (next: View) => {
    if (parameterDirty && next !== view) {
      setError(DIRTY_RESTORE);
      return;
    }
    if (view === "blueprint" && next !== "blueprint" && workflow) setSelectedId(workflow.id);
    setView(next);
  };
  const openResultComparison = (source: ResultComparisonSource) => {
    if (blockedByEdit()) return;
    if (!workflow || workflow.id !== source.workflowId || node?.id !== source.nodeId) return;
    setSelectedId(source.workflowId);
    openRoute({ view: "science", comparisonSource: source });
  };
  const openBlueprint = (item: Workflow, nodeId = "") => {
    if (blockedByEdit()) return;
    setSelectedId(item.id);
    setSelectedNodeId(nodeId);
    openRoute({ view: "blueprint" }, item.id);
  };
  const open = (item: Workflow) => {
    if (blockedByEdit()) return;
    setSelectedId(item.id);
    setSelectedNodeId("");
    if (isManualWorkflow(item)) {
      setWorkingPoint(undefined);
      selectManualWorkflow(item.id);
      setManualOpenToken(value => value + 1);
      setView("manual");
    } else openBlueprint(item);
  };
  const action = async (action: RemoteAction, targetNodeId?: string, confirmation?: BiasStartCommand) => {
    if (!workflow) return;
    if (isManualWorkflow(workflow) && parameterDirty && ["run_step", "approve"].includes(action)) {
      setError(DIRTY_CANCEL);
      return;
    }
    const id = workflow.id;
    const stopping = action === "pause" || action === "abort";
    if (!stopping && busy) return;
    if (action === "run_step" && !confirmation && targetNodeId && workflow.biasStartRequirements?.[targetNodeId]) {
      setBiasStartIntent({
        workflowId: id,
        nodeId: targetNodeId,
        operationId: crypto.randomUUID(),
        expectedRevision: workflow.revision ?? 0,
        requirement: structuredClone(workflow.biasStartRequirements[targetNodeId]),
      });
      return;
    }
    if (
      confirmation &&
      (!biasStartIntent ||
        biasStartIntent.workflowId !== id ||
        biasStartIntent.nodeId !== targetNodeId ||
        workflow.revision !== confirmation.expectedRevision ||
        biasStartIntent.operationId !== confirmation.operationId)
    ) {
      setError("任务已更新，请重新核对本次起始设定");
      return;
    }
    if (confirmation) setBiasStartIntent(undefined);
    const stop = stopping ? stopGate.begin(id, action) : undefined;
    if (stopping && !stop) return;
    const sequence = ++commandMessage.current;
    setError("");
    setUnconfirmedCommand(undefined);
    if (stop) refreshStopState(value => value + 1);
    else setBusy(true);
    try {
      await gateway.command(id, action, targetNodeId, confirmation);
    } catch (cause) {
      if (commandMessage.current === sequence && (!stop || stopGate.owns(stop))) {
        setError(cause instanceof Error ? cause.message : String(cause));
        if (cause instanceof ApiError && cause.code === "RECEIPT_UNCONFIRMED")
          setUnconfirmedCommand({ workflowId: id, sequence });
      }
    } finally {
      if (stop) {
        if (stopGate.finish(stop)) refreshStopState(value => value + 1);
      } else setBusy(false);
    }
  };
  const selectNode = (id: string) => {
    if (parameterDirty && id !== node?.id) {
      setError(DIRTY_CANCEL);
      return;
    }
    if (view === "manual") manualSelectionTouched.current = true;
    setSelectedNodeId(id);
  };
  const policy = async (value: Policy) => {
    if (!workflow || busy) return;
    setBusy(true);
    setError("");
    try {
      await store.policy(workflow.id, value);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  };
  const openCreate = () => {
    if (blockedByEdit()) return;
    const first = selectableResources(catalog, form.mode)[0];
    setForm(current =>
      resetCreationBinding(current, {
        machine: "八号机",
        coverage: defaultCoverage(current.mode),
        experiment: "single",
        qubits: 1,
        name: "",
        target: first?.label ?? "",
        resourceIds: first ? [first.id] : [],
      }),
    );
    setModal("create");
  };
  const create = async (input: CreateWorkflowInput) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const created = await store.create(input);
      setModal(null);
      open(created);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  };
  const startSmart = async (input: CreateWorkflowInput) => {
    setBusy(true);
    setError("");
    try {
      const workflow = await launchSmartQ11(workspaceApi, input.name);
      setModal(null);
      open(workflow);
      void gateway.get(workflow.id).catch(cause => setError(cause.message));
    } finally {
      setBusy(false);
    }
  };
  const createManual = async (input: CreateWorkflowInput): Promise<Workflow> => {
    if (manualCreating.current) throw new Error("正在保存实验对象");
    manualCreating.current = true;
    setBusy(true);
    setError("");
    try {
      const created = await store.create(manualDraftInput(input));
      selectManualWorkflow(created.id);
      setView("manual");
      return created;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
      throw cause;
    } finally {
      manualCreating.current = false;
      setBusy(false);
    }
  };
  const controls = workflow ? workflowControls(workflow) : undefined;
  const pendingStop = workflow ? stopGate.current(workflow.id)?.action : undefined;
  const adapter = adapterIdentity(catalog, workflow, health);
  const activeAdapter = adapterIdentity(catalog, undefined, health);
  const selectedResults = workflow?.nodes.filter(item => item.result) ?? [];
  const agent = health?.agent as AgentHealth | undefined;
  const shownError = error || store.error;
  const openWorkflowById = (id: string) => {
    const target = workflows.find(item => item.id === id);
    if (target) open(target);
  };
  const returnToLive = () => {
    if (blockedByEdit(DIRTY_CANCEL)) return;
    setSelectedNodeId("");
  };
  const openManualFromBlueprint = () => {
    if (!workflow) return;
    selectManualWorkflow(workflow.id);
    setView("manual");
  };
  return (
    <div className={`app-shell view-${view} role-leader remote-app`}>
      <Sidebar
        view={view}
        workflows={workflows}
        currentWorkflowId={workflow?.id}
        connection={connection}
        session={session}
        account={account}
        accountUnavailable={accountUnavailable}
        agent={agent}
        onNavigate={navigate}
        onOpenWorkflow={open}
        onCreate={openCreate}
        onOpenSettings={() => setModal("settings")}
        onOpenAccount={() => setModal("account")}
      />
      <div className="main-shell">
        <TopBar
          title={viewTitles[view]}
          connection={connection}
          theme={theme}
          attention={
            project && <AttentionQueue api={workspaceApi} project={project} onOpenWorkflow={openWorkflowById} />
          }
          onReload={reload}
          onToggleTheme={toggleTheme}
        />
        {shownError && (
          <ErrorBanner
            message={shownError}
            onRefreshTask={unconfirmedCommand ? reload : undefined}
            onDismiss={() => setError("")}
          />
        )}
        {(view === "dashboard" || view === "campaigns") && (
          <div className="wc-task-tabs" role="tablist" aria-label="实验任务视图">
            <button
              role="tab"
              aria-selected={view === "dashboard"}
              className={view === "dashboard" ? "primary" : "secondary"}
              onClick={() => navigate("dashboard")}
            >
              任务列表
            </button>
            <button
              role="tab"
              aria-selected={view === "campaigns"}
              className={view === "campaigns" ? "primary" : "secondary"}
              onClick={() => setView("campaigns")}
            >
              多比特任务
            </button>
          </div>
        )}
        {project && (
          <>
            {/* These three keep their state while hidden, so a chat or a draft survives switching pages. */}
            <div className="wc-persistent-view" hidden={view !== "agent"}>
              <WorkspaceAgent
                api={workspaceApi}
                project={project}
                active={view === "agent"}
                selectedWorkflowId={workflow?.id}
              />
            </div>
            <div className="wc-persistent-view" hidden={view !== "chips"}>
              <ChipWiring api={workspaceApi} active={view === "chips"} />
            </div>
            <div className="wc-persistent-view" hidden={view !== "campaigns"}>
              <Campaigns api={workspaceApi} active={view === "campaigns"} onOpenWorkflow={openWorkflowById} />
            </div>
          </>
        )}
        {["agent", "chips", "campaigns"].includes(view) && !project && <EmptyState title="正在连接工作空间" />}
        {view === "dashboard" && (
          <Dashboard
            workflows={workflows}
            canCreate={!!session}
            search={search}
            filter={taskFilter}
            onSearch={setSearch}
            onFilter={setTaskFilter}
            onOpen={open}
            onCreate={openCreate}
          />
        )}
        {view === "blueprint" &&
          (workflow && node ? (
            <BlueprintPage
              gateway={gateway}
              workspaceApi={workspaceApi}
              connected={connection === "live"}
              workflow={workflow}
              node={node}
              workflows={workflows}
              catalog={catalog}
              health={health}
              adapter={adapter}
              controls={controls}
              pendingStop={pendingStop}
              busy={busy}
              parameterDirty={parameterDirty}
              nodePinned={!!selectedNodeId}
              otherBlueprintRecording={otherBlueprintRecording}
              onNavigate={navigate}
              onAction={action}
              onPolicy={policy}
              onSelectNode={selectNode}
              onReturnToLive={returnToLive}
              onOpenManual={openManualFromBlueprint}
              onOpenWorkflow={open}
              onOpenBlueprint={openBlueprint}
              onCompareResult={openResultComparison}
              onParameterDirty={setParameterDirty}
              onBusy={setBusy}
            />
          ) : linkedBlueprintId !== null ? (
            <EmptyState
              title={workflows.length ? "链接中的工作流不在当前工作空间" : "正在读取工作流"}
              action={
                <button className="secondary" onClick={() => navigate("dashboard")}>
                  查看任务列表
                </button>
              }
            />
          ) : (
            <EmptyState
              title="选择一个工作流"
              action={
                <button className="primary" onClick={openCreate}>
                  新建工作流
                </button>
              }
            />
          ))}
        {view === "science" && (
          <SciencePage
            workflows={workflows}
            workflow={workflow}
            comparisonSource={comparisonSource}
            comparisonKey={workspaceHash(route)}
            connection={connection}
            gateway={workspaceApi}
            onSelectWorkflow={id => {
              setSelectedId(id);
              setView("science");
            }}
            onManual={context => {
              setWorkingPoint(context);
              setManualSelectedId("");
              setView("manual");
            }}
          />
        )}
        {view === "manual" && (
          <ManualExperimentWorkspace
            onCompareResult={openResultComparison}
            workflowOpenToken={manualOpenToken}
            gateway={gateway}
            workspaceApi={workspaceApi}
            workingPoint={workingPoint}
            onClearWorkingPoint={() => setWorkingPoint(undefined)}
            catalog={catalog}
            workflows={workflows}
            workflow={workflow}
            node={node}
            busy={busy}
            onBusy={setBusy}
            onCreate={createManual}
            onSelectWorkflow={selectManualWorkflow}
            onSelectNode={selectNode}
            onAction={action}
            onParameterDirty={setParameterDirty}
            pendingStop={pendingStop}
            onBlueprint={() => {
              if (workflow && !parameterDirty) openBlueprint(workflow);
            }}
          />
        )}
        {view === "chat" && (
          <RealChatReport
            projectId={project || undefined}
            gateway={gateway}
            workflow={workflow}
            onOpenWorkflow={() => {
              if (workflow) openBlueprint(workflow);
            }}
          />
        )}
        <AppFooter nodesWithData={selectedResults.length} onOpenSettings={() => setModal("settings")} />
      </div>
      {view === "blueprint" && workflow && project && (
        <WorkflowFloatingChat gateway={gateway} workflow={workflow} node={node} projectId={project} />
      )}
      {modal === "create" && (
        <Dialog label="新建工作流" onClose={() => setModal(null)}>
          <WorkflowCreationForm
            api={workspaceApi}
            catalog={catalog}
            form={form}
            onChange={setForm}
            busy={busy}
            error={error}
            onCreate={create}
            onSmartStart={startSmart}
            onCancel={() => setModal(null)}
          />
        </Dialog>
      )}
      {modal === "settings" && (
        <Dialog label="运行环境" onClose={() => setModal(null)}>
          <RuntimeSettings
            gateway={gateway}
            workspaceApi={workspaceApi}
            workflow={workflow}
            node={node}
            catalog={catalog}
            health={health}
            connection={connection}
            adapter={activeAdapter}
            onRecheck={reload}
          />
        </Dialog>
      )}
      {modal === "account" && (
        <MembershipAccount
          gateway={gateway}
          initialStatus={account}
          onStatus={runtime.acceptAccount}
          onClose={() => setModal(null)}
        />
      )}
      {biasStartIntent && (
        <BiasStartConfirmation
          key={biasStartIntent.operationId}
          intent={biasStartIntent}
          currentWorkflowId={workflow?.id}
          currentRevision={workflow?.revision}
          busy={busy}
          onCancel={() => setBiasStartIntent(undefined)}
          onConfirm={value => void action("run_step", biasStartIntent.nodeId, value)}
        />
      )}
    </div>
  );
}
