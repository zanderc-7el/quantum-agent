import { currentResultComparisonSource, attemptResultComparisonSource } from '../lib/resultComparisonSource';
import type { ResultComparisonSource } from '../lib/resultComparisonSource';
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, ChevronDown, ChartLine, FlaskConical, GitBranch, Pause, Play, RotateCcw, Sparkles, Square } from 'lucide-react';
import type { Catalog, CreateWorkflowInput, ExperimentNode, NodeDetail, RemoteAction, Workflow } from '../types';
import { ApiError } from '../lib/remoteGateway';
import type { RemoteGateway } from '../lib/remoteGateway';
import { adapterIdentity, selectableResources } from '../lib/workflowResources';
import { initialPlan, preparePlan, replaySelection } from '../lib/experimentPlan';
import type { PlanSettings } from '../lib/experimentPlan';
import WorkflowCreationForm from './WorkflowCreationForm';
import './experiment-entry.css';
import { isManualWorkflow, manualStepControls, precedingDependencies, workflowControls } from '../lib/workflowControls';
import { manualDraftInput } from '../lib/manualWorkspaceSelection';
import { manualWorkbenchAction } from '../lib/manualWorkbench';
import { createNodeDetailSync, nodeDetailBoundary } from '../lib/nodeDetailSync';
import type { NodeDetailSync } from '../lib/nodeDetailSync';
import { engineLabel } from '../lib/runtimeLabels';
import { createWorkflowStopGate } from '../lib/workflowStopGate';
import { EmptyState, jsonText, MeasurementProgress, RealResult } from './RemotePanels';
import LiveMeasurementSeries from './LiveMeasurementSeries';
import ManualParameterForm from './ManualParameterForm';
import './manual-workbench.css';
import ManualCreationParameters from './ManualCreationParameters';
import ManualTargetBar, { ManualTargetOptions } from './ManualTargetBar';
import { emptySelection, expandSelection, manualBindingIssue, readSelection, rememberSelection, selectablePairs, selectionIssue, togglePair, toggleQubit } from '../lib/manualTargetSession';
import type { ManualPair, ManualSelection } from '../lib/manualTargetSession';
import ChipTopology from './ChipTopology';
import { examplePairs, topologyExample, topologyExamples } from '../lib/topologyExamples';
import {isConfirmedExecutionQubit,topologyExecutionTarget} from '../lib/topologyExecutionTarget';
import { manualCreationParameters, catalogManualMethods, manualResources, workingPointBlockReason } from '../lib/manualExperimentDraft';
import { experimentPhases } from '../lib/experimentEvidence';
import type { ScienceManualContext } from '../lib/scienceGateway';
import type { Configuration, WorkspaceGateway } from '../lib/workspaceGateway';
import ScienceExecutionSetup from './ScienceExecutionSetup';
import {ScienceFluxComparison} from './ScienceWorkbench';

import type { ManualTypeChoice } from './ManualTypePicker';

const ManualTypePicker = lazy(() => import('./ManualTypePicker'));
const ManualReferenceDraftForm = lazy(() => import('./ManualReferenceEditor').then(module => ({ default: module.ManualReferenceDraftForm })));
const ManualReferenceReplay = lazy(() => import('./ManualReferenceReplay'));
const flowSteps = [
  { id: 'targets', label: '选择对象' },
  { id: 'methods', label: '选择实验' },
  { id: 'parameters', label: '配置参数' },
] as const;
const planSteps = [
  { id: 'targets', label: '选择对象' },
  { id: 'plan', label: '确认计划' },
] as const;
type ManualStage = typeof flowSteps[number]['id'] | 'plan' | 'task';
type ManualSection = 'tasks' | 'samples';

export interface ManualExperimentWorkspaceProps {
  newEntry?: boolean;
  launch?: {
    onCreate(input: CreateWorkflowInput): Promise<void>;
    onSmartStart?(input: CreateWorkflowInput): Promise<void>;
    onBack(): void;
    onAgent(): void;
  };
  projectKey?: string;
  onCreationLock?(locked: boolean): void;
  onCompareResult?: (source: ResultComparisonSource) => void;
  gateway: RemoteGateway;
  workspaceApi?: WorkspaceGateway;
  workingPoint?: ScienceManualContext;
  onClearWorkingPoint?(): void;
  catalog?: Catalog;
  workflows: Workflow[];
  workflow?: Workflow;
  workflowOpenToken?: number;
  node?: ExperimentNode;
  busy: boolean;
  pendingStop?: 'pause' | 'abort';
  error?: string;
  onBusy(value: boolean): void;
  onCreate(input: CreateWorkflowInput): Promise<Workflow>;
  onSelectWorkflow(id: string): void;
  onSelectNode(id: string): void;
  onAction(action: RemoteAction, nodeId?: string): Promise<void>;
  onBlueprint(): void;
  onParameterDirty(value: boolean): void;
}

export default function ManualExperimentWorkspace(props: ManualExperimentWorkspaceProps) {
  const { catalog, workflows, workflow, node, busy, error, onCreate, onSelectWorkflow, onSelectNode, onAction, onBlueprint, onParameterDirty } = props;
  const [section, setSection] = useState<ManualSection>('tasks');
  // RemoteApp also supplies a fallback workflow for the sidebar. Only explicit
  // opens enter task mode. A later SSE snapshot must not replace an active form.
  const [stage, setStage] = useState<ManualStage>(() =>
    props.workflowOpenToken !== 0 && workflow && isManualWorkflow(workflow) ? 'task' : 'targets');
  const [deferred, setDeferred] = useState(false);
  const [choice, setChoice] = useState<ManualTypeChoice>();
  const [referenceDirty, setReferenceDirty] = useState(false);
  const [sampleType, setSampleType] = useState<string>();
  const executionSetup = choice?.kind === 'profile' ? choice.id : 'classic';
  const [scienceDraft, setScienceDraft] = useState<CreateWorkflowInput>();
  const headingRef = useRef<HTMLElement>(null);
  useEffect(() => { headingRef.current?.scrollIntoView({ block: 'start' }); }, [stage]);
  const [smart, setSmart] = useState(false);
  const [plan, setPlan] = useState<PlanSettings>(initialPlan);
  const [archive, setArchive] = useState<ManualSelection>();
  const [suggested, setSuggested] = useState<ManualSelection>();
  const [live, setLive] = useState(() => readSelection(props.projectKey, { ...emptySelection(), previewId: topologyExamples[0].id }));
  const planning = smart && !props.workingPoint && (stage === 'targets' || stage === 'plan');
  const replay = planning && plan.mode === 'replay';
  const selection = replay ? archive ?? emptySelection() : planning && suggested ? suggested : live;
  const { chipVersionId, deploymentVersionId, previewId } = selection;
  const example = topologyExample(previewId);
  // A matching label (e.g. Q11) never binds a design example to an instrument.
  // Independent source records and rechecks keep their existing bindings.
  const previewOnly = !!example && !props.workingPoint && !deferred;
  const previewProject = previewOnly ? JSON.stringify([props.projectKey, previewId]) : undefined;
  const reportScienceDraft = useCallback((draft: CreateWorkflowInput | undefined) => setScienceDraft(draft), [selection]);
  const [targetError, setTargetError] = useState('');
  const procedureId = choice?.kind === 'method' ? choice.id : '';
  const sessionKey = previewProject ?? JSON.stringify([props.projectKey, chipVersionId]);
  const methodKey = JSON.stringify([sessionKey, choice?.kind, choice?.kind === 'reference' ? choice.name : choice?.id, props.workingPoint?.recordId]);
  type Fields = { name: string; parameters: Record<string, string> };
  // Keep draft fields across workspace navigation. Sources, effective parameters,
  // operations and approvals stay exclusively with their original workflow.
  const [settings, setSettings] = useState<Record<string, Fields>>(() => {
    if (!props.projectKey) return {};
    try {
      const saved = JSON.parse(sessionStorage.getItem('qcal.manualFields.v1:' + props.projectKey) ?? '{}');
      if (saved && typeof saved === 'object' && Object.values(saved as Record<string, Fields>).every(row =>
        typeof row?.name === 'string' && row.parameters && typeof row.parameters === 'object'
          && Object.values(row.parameters).every(value => typeof value === 'string'))) return saved;
    } catch { /* Fall back to mounted state. */ }
    return {};
  });
  useEffect(() => {
    if (props.projectKey && !props.workingPoint) try {
      sessionStorage.setItem('qcal.manualFields.v1:' + props.projectKey, JSON.stringify(settings));
    } catch { /* The current form remains available. */ }
  }, [props.projectKey, settings, props.workingPoint]);
  const { name, parameters: creationValues } = settings[methodKey] ?? { name: '', parameters: {} };
  const changeFields = (fields: Partial<Fields>) => setSettings(previous => ({
    ...previous, [methodKey]: { ...(previous[methodKey] ?? {name:'', parameters:{}}), ...fields },
  }));
  const setName = (value: string) => changeFields({name: value});
  const [chips, setChips] = useState<Configuration[]>([]);
  const [deployments, setDeployments] = useState<Configuration[]>([]);
  const [chipError, setChipError] = useState('');
  const pointBlock = executionSetup === 'science-flux' ? undefined : workingPointBlockReason(catalog, props.workingPoint);
  useEffect(() => {
    if (!props.workingPoint) return;
    setSmart(false); setSection('tasks'); setScienceDraft(undefined);
    setChoice(props.workingPoint.executionProfile === 'science-flux' ? {kind:'profile',id:'science-flux',label:'偏置扫描 / 工作点核查'} : undefined);
    setStage(props.workingPoint.executionProfile === 'science-flux' ? 'parameters' : 'methods');
  }, [props.workingPoint]);
  useEffect(() => { let current=true; if(props.workspaceApi) void Promise.all([props.workspaceApi.get<Configuration[]|{items:Configuration[]}>('/chips'),props.workspaceApi.get<Configuration[]|{items:Configuration[]}>('/deployments')]).then(([data,wiring])=>{if(current){setChips(Array.isArray(data)?data:data.items);setDeployments(Array.isArray(wiring)?wiring:wiring.items);setChipError('');}}).catch(cause=>{if(current)setChipError(String(cause));}); return ()=>{current=false;}; }, [props.workspaceApi]);
  const [pending, setPending] = useState(false);
  const [localError, setLocalError] = useState('');
  const [recovery, setRecovery] = useState<'uncertain' | 'partial'>();
  const unconfirmed = !!recovery;
  const partial = recovery === 'partial';
  const creationLocked = stage === 'parameters' && (pending || unconfirmed);
  useEffect(() => {
    props.onCreationLock?.(creationLocked);
    return () => props.onCreationLock?.(false);
  }, [props.onCreationLock, creationLocked]);
  const [creationCheck, setCreationCheck] = useState('');
  const pendingCreation = useRef<CreateWorkflowInput[]>([]);
  const batchSize = useRef(0);
  const [dirty, setDirty] = useState(false);
  const [, refreshStop] = useState(0);
  const stopGate = useMemo(() => createWorkflowStopGate(), []);
  const inFlight = useRef(false);
  const dirtyRef = useRef(false);
  const openedToken=useRef(props.workflowOpenToken);
  const manual = workflows.filter(isManualWorkflow);
  const active = stage === 'task' && workflow && isManualWorkflow(workflow) ? workflow : undefined;
  const selected = active?.nodes.find(item => item.id === node?.id) ?? active?.nodes.find(item => item.id === active.currentNodeId) ?? active?.nodes[0];
  const chipVersion = chips.flatMap(c=>c.versions??[]).find(v=>v.id===chipVersionId);
  const deploymentVersion = deployments.flatMap(c=>c.versions??[]).find(v=>v.id===deploymentVersionId);
  const methods = catalogManualMethods(catalog);
  const method = methods.find(item=>item.procedureId===procedureId);
  const resources = replay ? selectableResources(catalog, 'replay') : example ? example.topology.nodes.map(({resourceId}) => ({id: resourceId, label: resourceId}))
    : chipVersionId && !chipVersion ? [] : manualResources(catalog, chipVersion);
  const selectableResource = (id: string) => resources.filter(item => item.id === id).length === 1 &&
    (!chipVersionId || isConfirmedExecutionQubit(chipVersion?.qubits?.find(q => q.id === id)));
  const available = useMemo(() => example ? examplePairs(example)
    : selectablePairs(chipVersion?.topology, chipVersion?.qubits), [example, chipVersion]);
  const targets = expandSelection(selection);
  const issue = selectionIssue(targets, selectableResource, available);
  const matched = issue || (example && props.workingPoint) ? { qubits: [], pairs: [] } : targets;
  const focus = matched.qubits.at(-1) ?? '';
  const bindingIssue = manualBindingIssue(matched.qubits, chipVersion, deploymentVersion);
  const machine = deploymentVersion?.machine || deploymentVersion?.name || (chipVersionId ? '待选择接线' : '八号机');
  const classicReady = !example && !!(matched.qubits.length && name.trim() && method?.capability === 'available' && !bindingIssue);
  const adapter = adapterIdentity(catalog, active);
  const controls = active ? workflowControls(active) : undefined;
  const locked = busy || pending;
  const pendingStop = props.pendingStop ?? (active ? stopGate.current(active.id)?.action : undefined);
  const dirtyChanged = useCallback((value: boolean) => {
    dirtyRef.current = value; setDirty(value); onParameterDirty(value);
  }, [onParameterDirty]);

  const resetDraft = () => {
    setChoice(undefined); setScienceDraft(undefined); setReferenceDirty(false);
    setCreationCheck(''); setLocalError(''); setTargetError('');
    pendingCreation.current = [];
  };
  const blocked = locked || dirty || unconfirmed;
  const prepared = planning ? preparePlan(plan, selection, chips, deployments, catalog) : undefined;
  const canAdvance = !blocked && !issue && (planning ? !!prepared?.form : matched.qubits.length > 0 || deferred);
  const hasPoint = !!props.workingPoint;
  const steps = planning ? planSteps : flowSteps;
  const currentStep = steps.findIndex(item => item.id === stage);
  useEffect(() => {
    if (openedToken.current === props.workflowOpenToken) return;
    openedToken.current = props.workflowOpenToken;
    if (!props.workflowOpenToken || dirtyRef.current || busy || pending || unconfirmed || !workflow || !isManualWorkflow(workflow)) return;
    resetDraft(); setSmart(false); setSection('tasks'); setStage('task');
  }, [props.workflowOpenToken]);

  const previousEntry = useRef(props.newEntry);
  useEffect(() => {
    // Browser Back from a created task to #experiment returns to the common
    // selection step, while an in-flight manual batch stays mounted.
    if (props.newEntry && !previousEntry.current) {
      resetDraft(); setSmart(false); setSection('tasks'); setStage('targets');
    }
    previousEntry.current = props.newEntry;
  }, [props.newEntry]);
  const openTask = (id: string) => {
    if (blocked || !manual.some(item => item.id === id)) return;
    if (hasPoint) props.onClearWorkingPoint?.();
    resetDraft(); setSmart(false); onSelectWorkflow(id); setStage('task');
  };
  const editTargets = () => {
    if (blocked) return;
    if (hasPoint) { props.onClearWorkingPoint?.(); resetDraft(); }
    setScienceDraft(undefined); setLocalError(''); setStage('targets');
  };
  const advanceFromTargets = () => {
    if (blocked || (stage === 'targets' && !canAdvance)) return;
    setLocalError(''); setTargetError(''); setScienceDraft(undefined);
    setStage(planning ? 'plan' : 'methods');
  };
  const continueSession = () => {
    if (blocked) return;
    if (hasPoint) props.onClearWorkingPoint?.();
    resetDraft(); setSmart(false);
    setStage(matched.qubits.length ? 'methods' : 'targets');
  };
  const chooseType = (nextChoice: ManualTypeChoice) => {
    if (stage !== 'methods' || blocked) return;
    if (previewOnly && nextChoice.kind !== 'reference') return;
    if (nextChoice.kind === 'method' && (!matched.qubits.length || !methods.some(item =>
      item.procedureId === nextChoice.id && item.capability === 'available'))) return;
    resetDraft(); setChoice(nextChoice); setStage('parameters');
  };
  const openSample = (type?: string) => { setSampleType(type); setSection('samples'); };
  const targetsLocked = blocked || hasPoint;
  const changeSelection = (value: ManualSelection) => {
    if (targetsLocked || stage !== 'targets') return;
    resetDraft(); setDeferred(false);
    if (replay) { setArchive(value); return; }
    setPlan(previous => ({...previous, mode:'real', coverage:initialPlan.coverage}));
    setSuggested(undefined); setLive(value); rememberSelection(props.projectKey, value);
  };
  const changeRoute = (next: boolean) => {
    if (stage !== 'targets' || targetsLocked || smart === next) return;
    resetDraft(); setSmart(next);
    // The empty example is a starting view, never a source of hardware IDs.
    // Show the current executor in planning without erasing the manual session.
    if (next && !live.qubits.length && !live.pairs.length && live.previewId) {
      const fixed = selectableResources(catalog, 'real');
      setSuggested({ ...emptySelection(), qubits: fixed.length === 1 ? [fixed[0].id] : [] });
    }
  };
  const changeRuntime = (mode: PlanSettings['mode']) => {
    if (targetsLocked || mode === plan.mode) return;
    resetDraft();
    if (mode === 'replay' && !archive) setArchive(replaySelection(suggested ?? live, catalog));
    setPlan({ ...plan, mode });
  };
  const chooseResource = (id: string, single = false) => {
    if (id && !selectableResource(id)) { setTargetError('此编号的实测身份尚未确认或不属于当前芯片版本，仅供浏览。'); return; }
    const replace = single || (planning && plan.experiment === 'single' && !!id && !targets.qubits.includes(id));
    changeSelection(replace ? { ...selection, qubits: id ? [id] : [], pairs: [] } : toggleQubit(selection, id));
  };
  const choosePair = (pair: ManualPair) => changeSelection(togglePair(selection, pair));
  const chooseNode = (id: string) => {
    if (example) { chooseResource(id); return; }
    const target = topologyExecutionTarget(chipVersion?.topology, chipVersion?.qubits ?? [], id);
    if (target.resourceId) chooseResource(target.resourceId);
    else setTargetError(target.reason ?? '此比特仅供浏览');
  };
  const changeChip = (id: string) => {
    if (!(planning && suggested) && targets.qubits.length && typeof window !== 'undefined' && !window.confirm('切换芯片将清空已选的实验对象和接线。继续切换？')) return;
    const next = topologyExample(id);
    changeSelection(next ? { ...emptySelection(), previewId: next.id } : { ...emptySelection(), chipVersionId: id });
  };

  // Each real platform draft has a single resource and an independent operation.
  // Keep the untouched tail on failure and never resend an acknowledged request.
  const createDrafts = async (queue: CreateWorkflowInput[]) => {
    if (!queue.length || locked || inFlight.current) return;
    const recovering = recovery === 'uncertain' ? queue[0] : undefined;
    inFlight.current = true; setPending(true); setLocalError(''); setCreationCheck('');
    try {
      while (queue.length) {
        const request = queue[0];
        const created = await onCreate(structuredClone(request));
        queue.shift();
        if (queue.length) continue;
        onSelectWorkflow(created.id);
        const first = created.nodes.find(item => item.id === created.manualExperiment?.nodeId)
          ?? created.nodes.find(item => item.procedureId === request.manualProcedureId) ?? created.nodes[0];
        if (first) onSelectNode(first.id);
        setStage('task'); setRecovery(undefined);
      }
    } catch (cause) {
      // A failed receipt check (including auth errors) cannot disprove an earlier commit.
      const uncertain = (recovering && queue[0] === recovering) || !(cause instanceof ApiError) || cause.status >= 500 || cause.status === 408;
      const completed = batchSize.current - queue.length;
      const remaining = queue.map(input => input.target).join('、');
      const message = recovering && cause instanceof ApiError ? '核查失败 · ' + cause.message
        : uncertain ? '创建结果待核查，请用原操作号恢复草稿。' : cause.message;
      setRecovery(queue.length && uncertain ? 'uncertain' : queue.length && completed ? 'partial' : undefined);
      setCreationCheck(uncertain && queue.length > 1 ? '恢复回执后继续创建剩余草稿 · ' + remaining + '。不会启动测量。' : '');
      setLocalError((batchSize.current > 1 ? `已创建 ${completed}/${batchSize.current}，待处理 ${remaining}。` : '') + message);
    } finally { inFlight.current = false; setPending(false); }
  };
  const submitDraft = async () => {
    if (locked || inFlight.current || dirtyRef.current || unconfirmed) return;
    if (pointBlock) {setLocalError(pointBlock);return;}
    if (previewOnly || stage !== 'parameters' || !choice || choice.kind === 'reference') return;
    let inputs: CreateWorkflowInput[];
    if (choice.kind === 'profile') {
      if (!scienceDraft) return;
      inputs = [scienceDraft];
    } else {
      if (!classicReady || !method) return;
      let parameters: Record<string,number>;
      try { parameters = manualCreationParameters(procedureId, creationValues, method.parameterBounds ?? catalog?.parameterBounds); }
      catch(cause) { setLocalError(cause instanceof Error ? cause.message : String(cause)); return; }
      inputs = matched.qubits.map(id => ({
        name: matched.qubits.length > 1 ? `${name.trim()} · ${id}` : name.trim(),
        machine, qubits: 1, target: id, type: 'adaptive', policy: 'strict', scenario: 'normal',
        resourceIds: [id], manualProcedureId: procedureId, manualParameters: parameters,
        ...(chipVersionId ? { chipVersionId, deploymentVersionId } : {}),
      }));
    }
    batchSize.current = inputs.length;
    pendingCreation.current = inputs.map(input => manualDraftInput({ ...input, operationId: crypto.randomUUID() }));
    await createDrafts(pendingCreation.current);
  };
  const act = async (action: RemoteAction, targetId?: string) => {
    if (!active) return;
    if (pointBlock && ['run_step','start','resume','retry','confirm_hardware'].includes(action)) {setLocalError(pointBlock);return;}
    const stopping = action === 'pause' || action === 'abort';
    if (stopping) {
      const pendingAction = props.pendingStop ?? stopGate.current(active.id)?.action;
      if (pendingAction === 'abort' || pendingAction === action) return;
    } else if (locked || inFlight.current) return;
    const command = manualWorkbenchAction(active, selected?.id ?? '', action, dirtyRef.current, targetId);
    if (!command) return;
    if (stopping) {
      const stop = stopGate.begin(active.id, action);
      if (!stop) return;
      refreshStop(value => value + 1); setLocalError('');
      try { await onAction(command.action, command.nodeId); }
      catch (cause) { setLocalError(cause instanceof Error ? cause.message : String(cause)); }
      finally { if (stopGate.finish(stop)) refreshStop(value => value + 1); }
      return;
    }
    inFlight.current = true; setPending(true); setLocalError('');
    try { await onAction(command.action, command.nodeId); }
    catch (cause) { setLocalError(cause instanceof Error ? cause.message : String(cause)); }
    finally { inFlight.current = false; setPending(false); }
  };

  return <main ref={headingRef} className="mw-workspace page-enter">
    <header className="mw-heading">
      <div>
        {props.launch && <button type="button" className="back-link" onClick={props.launch.onBack}
          disabled={blocked}><ArrowLeft size={14}/>任务列表</button>}
        <h1>{section === 'samples' ? '历史样例' : stage === 'task' || hasPoint ? '手动实验' : '新建实验'}</h1>
        {props.launch && section === 'tasks' && stage === 'targets' && !hasPoint &&
          <div className="mw-section-nav" role="group" aria-label="实验模式">
            <button type="button" aria-pressed={!planning} disabled={blocked} onClick={() => changeRoute(false)}>
              <FlaskConical size={15}/>手动实验
            </button>
            <button type="button" aria-pressed={planning} disabled={blocked} onClick={() => changeRoute(true)}>
              <Sparkles size={15}/>智能实验
            </button>
          </div>}
        {section === 'tasks' && stage !== 'targets' && stage !== 'task' && !hasPoint &&
          <span>{planning ? '智能实验' : '手动实验'}</span>}
      </div>
      {section === 'samples' ? <button type="button" className="secondary" onClick={() => setSection('tasks')}>
        <ArrowLeft size={14}/>返回实验
      </button> : planning ? <button type="button" className="secondary" disabled={blocked} onClick={props.launch?.onAgent}>
        <Sparkles size={14}/>直接向总 Agent 描述目标
      </button> : <button type="button" className="secondary" disabled={blocked} onClick={() => openSample()}>
        <ChartLine size={14}/>历史样例
      </button>}
      {section === 'tasks' && (!props.launch || stage === 'task') && manual.length > 0 && <div className="mw-task-bar">
        <label><span>已有任务</span>
          <select aria-label="手动实验任务" value={active?.id ?? ''} disabled={blocked}
            onChange={event => openTask(event.target.value)}>
            {!active && <option value="" disabled>选择要继续的任务</option>}
            {manual.map(item => <option key={item.id} value={item.id}>{item.name}{!item.name.endsWith(' · ' + item.target) && ' · ' + item.target} · {engineLabel(item.engineState ?? item.status)}</option>)}
          </select>
        </label>
      </div>}
    </header>
    {section === 'tasks' && <>
      {stage !== 'task' && <ol className="mw-steps" aria-label={planning ? '智能实验流程' : '手动实验流程'}>
        {steps.map(({ id, label }, index) => {
          return <li key={id} className={index < currentStep ? 'complete' : id === stage ? 'current' : ''}
            aria-current={id === stage ? 'step' : undefined}>
            <span>{index < currentStep ? <Check size={15}/> : index + 1}</span>{label}
          </li>;
        })}
      </ol>}
      {stage === 'targets' && <ManualTargetOptions planning={planning} replay={replay} example={example} published={!!chipVersion} targets={targets} available={available} resources={resources}
        defer={!planning && !targets.qubits.length && <label className="mw-defer-target">
          <input type="checkbox" aria-label="稍后指定对象" checked={deferred} disabled={targetsLocked}
            onChange={event => { resetDraft(); setDeferred(event.target.checked); }}/>
          <span>稍后指定对象<small>适用于手填模板、已存草稿和已有实测来源</small></span>
        </label>}
        selectable={selectableResource} onQubit={chooseResource} onPair={choosePair} disabled={targetsLocked}>
      <div className="mw-target-sources">
        {planning && <>
          <label>实验目标<select aria-label="实验目标" disabled={targetsLocked} value={plan.experiment}
            onChange={e => setPlan({...plan, experiment:e.target.value as PlanSettings['experiment'], coverage:initialPlan.coverage})}>
            <option value="single">单比特校准</option><option value="two">双比特校准（含单比特前置）</option>
          </select></label>
          <label>运行方式<select aria-label="运行方式" disabled={targetsLocked} value={plan.mode}
            onChange={e => changeRuntime(e.target.value as PlanSettings['mode'])}>
            <option value="real">真实测量</option><option value="replay">历史回放</option>
          </select></label>
        </>}
        {!replay && <label>芯片版本<select aria-label={planning ? '芯片版本' : '手动实验芯片版本'} value={previewId ?? chipVersionId} disabled={targetsLocked}
          onChange={e => changeChip(e.target.value)}>
          {topologyExamples.filter(item => !planning || item === example).map(item => <option key={item.id} value={item.id}>{item.name}（示例）</option>)}
          <option value="">当前执行器配置（未指定发布芯片）</option>
          {chips.flatMap(c => (c.versions ?? []).map((v,i) => <option key={v.id} value={v.id}>{v.name || c.name} · 发布 {i+1}</option>))}
        </select></label>}
        {chipVersionId && <label>接线版本<select aria-label={planning ? '接线版本' : '手动实验接线版本'} value={deploymentVersionId} disabled={targetsLocked}
          onChange={e => changeSelection({...selection, deploymentVersionId:e.target.value})}>
          <option value="">实测前选择已核对的接线</option>
          {deployments.flatMap(c => (c.versions ?? []).map((v,i) => <option key={v.id} value={v.id}>{v.machine ? v.machine + ' · ' : ''}{v.name || c.name} · 发布 {i+1}</option>))}
        </select></label>}
        {planning && plan.experiment === 'two' && !chipVersionId && !example ? <>
          {[0,1].map(index => <label key={index}>{index ? '第二个比特' : '第一个比特'}
            <select aria-label={index ? '第二个比特' : '第一个比特'} disabled={targetsLocked || (index === 1 && !targets.qubits.length)}
              value={targets.qubits[index] ?? ''} onChange={e => {
                const qubits = targets.qubits.slice(0,2);
                qubits[index] = e.target.value;
                changeSelection({...selection, qubits:qubits.filter(Boolean), pairs:[]});
              }}>
              <option value="">选择比特</option>
              {resources.map(item => <option key={item.id} value={item.id}
                disabled={targets.qubits[1-index] === item.id || !selectableResource(item.id)}>{item.label}</option>)}
            </select>
          </label>)}
        </> : <label>{resources.length > 1 && (!planning || targets.qubits.length > 1) ? '快速单选 · 替换当前选择' : '实验对象'}<select aria-label="实验对象" value={targets.qubits.length > 1 ? '' : focus} disabled={targetsLocked || !resources.length}
          onChange={event => chooseResource(event.target.value, true)}>
          <option value="">{targets.qubits.length > 1 ? '已多选 · 可切换为单个比特' : resources.length ? '选择目标比特' : '暂无可用对象'}</option>
          {resources.map(item => <option key={item.id} value={item.id} disabled={!selectableResource(item.id)}>{item.label}{selectableResource(item.id)?'':' · 实测身份待核实'}</option>)}
        </select></label>}
      </div>
      {(example || chipVersion) && <ChipTopology key={previewId ?? chipVersionId} scope={previewId ?? chipVersionId}
        example={example} topology={chipVersion?.topology} qubits={chipVersion?.qubits} selectedResourceId={focus} disabled={targetsLocked} onSelect={chooseNode}
        multiple={{targets, available, onPair: choosePair}}/>}
      </ManualTargetOptions>}
      <ManualTargetBar targets={targets} onQubit={chooseResource} onPair={choosePair} disabled={targetsLocked}
        onClear={() => changeSelection({ ...selection, qubits: [], pairs: [] })}
        task={active?.target} chip={replay ? '历史回放' : example ? (deferred ? '独立指定' : example.name + ' · 示例') : chipVersionId ? chipVersion?.name || chipVersionId : undefined}
        workingPoint={hasPoint} editing={stage === 'targets'} deferred={!planning && deferred && stage !== 'task'}
        onEdit={!hasPoint && (stage === 'methods' || stage === 'parameters' || stage === 'plan') ? editTargets : undefined}
        issue={targetError || (!replay && chipError && '配置读取失败 · ' + chipError) || issue || (chipVersionId && !chipVersion ? '请核实芯片版本' : undefined)
          || (targets.qubits.length || stage === 'plan' || plan.experiment === 'two' ? prepared?.issue : undefined)}>
        {stage === 'targets' && <button type="button" className="primary" disabled={!canAdvance} onClick={advanceFromTargets}>
          {planning ? '下一步 · 确认计划' : '下一步 · 选择实验'}<ArrowRight size={15}/>
        </button>}
      </ManualTargetBar>
    </>}
    {section === 'samples' && <Suspense fallback={<p role="status">正在打开历史样例…</p>}>
      <ManualReferenceReplay key={sampleType ?? 'all'} initialExperimentType={sampleType}/>
    </Suspense>}
    <div hidden={section !== 'tasks'}>
    {props.workingPoint && <section className="cd-panel" aria-label="带入的闲置点或工作点"><h3>{props.workingPoint.purpose==='idle'?'闲置点':'工作点'} · {props.workingPoint.executionProfile==='science-flux'?'原生偏置扫描派生':'保存点位记录'}</h3><p>配置：{props.workingPoint.chipVersionId?'已绑定发布版本':'实测资源或输入记录，版图身份未确认'} · 比特：{props.workingPoint.resourceId||'未记录'}</p><p>磁通通道：{props.workingPoint.fluxChannel} · {props.workingPoint.biasMeaning==='commanded_setpoint'?'偏置设定电压（未独立测压）':'偏置'}：{props.workingPoint.bias} {props.workingPoint.biasUnit} · 读出腔频率：{Number((props.workingPoint.readoutFrequencyHz/1e9).toPrecision(9))} GHz · 比特频率：{props.workingPoint.driveFrequencyHz?`${Number((props.workingPoint.driveFrequencyHz/1e9).toPrecision(9))} GHz`:'待同偏置定频'}</p><details><summary>点位来源技术详情</summary><pre>{JSON.stringify(props.workingPoint,null,2)}</pre></details><p className="mw-scan-error" role="status">{pointBlock}</p><button type="button" className="secondary" disabled={locked || unconfirmed} onClick={editTargets}>清除点位，返回普通手动实验</button></section>}
    {(localError || error) && <p className="rp-error" role="alert">{localError || error}</p>}
    {stage === 'plan' && props.launch && prepared?.form && !issue && <WorkflowCreationForm
      form={prepared.form} catalog={catalog} chips={chips} deployments={deployments} busy={busy}
      onChange={value => setPlan(replay ? {...plan, name:value.name}
        : {...plan, name:value.name, coverage:value.coverage ?? plan.coverage, policy:value.policy})}
      onCreate={props.launch.onCreate} onSmartStart={props.launch.onSmartStart}/>}
    {stage === 'methods' && <Suspense fallback={<p role="status">正在读取实验目录…</p>}>
      {previewOnly && <p className="cd-note">示例版图仅用于本地模板草稿。实测请在「更改对象」中选择当前执行器或已发布芯片。</p>}
      <ManualTypePicker targets={matched} projectId={previewProject} catalog={previewOnly ? undefined : catalog}
        includeProfiles={!previewOnly && !!props.workspaceApi} selection={choice}
        onChoose={chooseType}/>
    </Suspense>}
    {stage === 'parameters' && choice && <section className="mw-object" aria-label="配置实验参数">
      <header>
        <div><h2>{choice.kind === 'reference' ? choice.name : choice.label}</h2>
          <small className="mw-type-context">{choice.kind === 'reference' ? (referenceDirty ? '待保存的本地草稿' : '本地模板草稿') : choice.kind === 'profile' ? '专用测量配置' : choice.templateName ?? '常规测量方法'}</small>
        </div>
        <button type="button" className="secondary" disabled={blocked} onClick={advanceFromTargets}><ArrowLeft size={14}/>更换实验</button>
      </header>
      {choice.kind === 'reference' && <div className="mw-target-use">本地模板仅保存参数草稿，不会向设备下发测量。</div>}
      {choice.kind === 'reference' ? <Suspense fallback={<p role="status">正在读取模板参数…</p>}>
        <ManualReferenceDraftForm key={sessionKey + choice.name} projectId={previewProject} sessionKey={sessionKey} targets={matched} templateName={choice.name} onDirtyChange={setReferenceDirty} onOpenReplay={openSample}/>
      </Suspense> : <>
      {choice.kind==='profile'&&props.workspaceApi?<div>
        <ScienceExecutionSetup key={choice.id + sessionKey + (props.workingPoint?.recordId ?? '')}
          manualSession={props.workingPoint ? undefined : {key:sessionKey, qubits:matched.qubits, chipVersionId, deploymentVersionId}}
          initialWorkingPoint={choice.id==='science-flux'?props.workingPoint:undefined} executionProfile={choice.id}
          api={props.workspaceApi} chips={chips} deployments={deployments} workflows={workflows} name={name} onNameChange={setName} disabled={locked||unconfirmed} onDraftChange={reportScienceDraft}/>
      </div>:<>
      <div className="mw-target-use" aria-live="polite"><strong>本次使用</strong>
        {matched.qubits.length ? matched.qubits.join('、') : '请在上方选择已核实的实验对象。'}
        {matched.qubits.length > 1 && ` · 分别创建 ${matched.qubits.length} 个草稿，逐个确认测量`}
        {bindingIssue && <span className="mw-scan-error"> · {bindingIssue}</span>}
      </div>
      <div className="mw-object-fields">
        <label><span>实验名称</span><input aria-label="实验名称" value={name} disabled={locked || unconfirmed} maxLength={120} placeholder="输入实验名称" onChange={event => setName(event.target.value)} /></label>
        <label><span>机台</span><input aria-label="机台" readOnly value={machine} /></label>
        <label><span>测控配置</span><input aria-label="测控配置" readOnly value={chipVersionId ? deploymentVersion?.name || '待选择接线' : adapter?.name ?? adapter?.id ?? '当前执行器'} /></label>
      </div>
      {choice.kind === 'method' && (choice.templateName === 'ReadoutFreqDip' || choice.templateName === 'ReadoutFreqMulti') &&
        <button type="button" className="secondary mw-sample-link" onClick={() => openSample(choice.templateName)}>查看历史样例</button>}
      {method && method.capability!=='available' && <p role="status" className="mw-scan-error">此实验尚未接入当前执行器，不能创建可运行任务。</p>}
      {procedureId && <ManualCreationParameters procedureId={procedureId} bounds={method?.parameterBounds??catalog?.parameterBounds} values={creationValues} onChange={parameters => changeFields({parameters})} disabled={locked || unconfirmed}/>}
      </>}
      {unconfirmed && <div className="mw-create-recovery">
        <p role="status">{creationCheck || (partial ? '保留已建任务。可继续创建剩余草稿，或停止本次创建。' : '使用原始芯片、参数和同一操作号恢复草稿。不会启动测量。')}</p>
        <div><button className="secondary" disabled={locked} onClick={() => void createDrafts(pendingCreation.current)}>{partial ? '继续创建剩余草稿' : '核查创建结果'}</button>
          {partial && <button className="secondary" disabled={locked} onClick={() => { setRecovery(undefined); resetDraft(); setStage('task'); }}>停止后续创建</button>}
        </div>
      </div>}
      <footer><span>创建后可逐项核对并提交测量。</span>
        <button className="primary" disabled={blocked || !!pointBlock || (choice.kind === 'profile' ? !scienceDraft : !classicReady)}
          onClick={() => void submitDraft()}>{pending ? '正在创建…' : '创建草稿'}<ArrowRight size={14} /></button>
      </footer>
      </>}
    </section>}
    {stage === 'task' && (active && selected ? <>
      <div className="mw-task-heading">
        <div><strong>{active.name}</strong><span className="mw-task-state">{engineLabel(active.engineState ?? active.status)}</span></div>
        <div className="mw-heading-actions">
          <button className="secondary" disabled={locked || dirty} onClick={onBlueprint}><GitBranch size={14} />查看蓝图</button><button className="secondary" disabled={!!pendingStop || !controls?.pause} onClick={() => void act('pause')}><Pause size={14} />{pendingStop === 'pause' ? '正在请求暂停…' : '暂停'}</button><button className="secondary mw-stop" disabled={pendingStop === 'abort' || !manualWorkbenchAction(active, selected?.id ?? '', 'abort')} onClick={() => void act('abort')}><Square size={13} />{pendingStop === 'abort' ? '正在请求终止…' : '终止'}</button>
        </div>
      </div>
      <ManualConfiguration key={active.id} {...props} workflow={active} node={selected} busy={locked} dirty={dirty} onDirty={dirtyChanged}
        onSelectNode={id => { if (!locked && !dirtyRef.current && active.nodes.some(item => item.id === id)) onSelectNode(id); }} onAction={act}>
        <button className="secondary" disabled={blocked} onClick={continueSession}>继续下一项<ArrowRight size={14}/></button>
      </ManualConfiguration>
    </> : <button className="secondary" disabled={blocked} onClick={continueSession}>继续下一项<ArrowRight size={14}/></button>)}
  </div>
  </main>;
}

function ManualConfiguration({ gateway, workflow, node, busy, onBusy, dirty, onDirty, onSelectNode, onAction, children, onCompareResult }: {
  gateway: RemoteGateway; workflow: Workflow; node: ExperimentNode; busy: boolean; dirty: boolean;
  onBusy(value: boolean): void; onDirty(value: boolean): void; onSelectNode(id: string): void;
  onAction(action: RemoteAction, nodeId?: string): Promise<void>; children: React.ReactNode;
  onCompareResult?: (source: ResultComparisonSource) => void;
}) {
  const [tab, setTab] = useState<'config' | 'results' | 'history'>('config');
  const [target, setTarget] = useState('');
  const [reload, setReload] = useState(0);
  const [snapshot, setSnapshot] = useState<{ key: string; detail: NodeDetail; revision: number }>();
  const [error, setError] = useState('');
  const syncRef = useRef<NodeDetailSync | undefined>(undefined);
  const workflowRef = useRef(workflow);
  workflowRef.current = workflow;
  const key = JSON.stringify([workflow.id, node.id]);
  const boundary = nodeDetailBoundary(workflow, node);
  const detail = snapshot?.key === key ? snapshot.detail : undefined;
  useEffect(() => {
    setError('');
    const sync = createNodeDetailSync({
      read: async () => {
        const revision = workflowRef.current.revision ?? 0;
        const detail = await gateway.node(workflow.id, node.id);
        return { detail, revision };
      },
      onValue: value => {
        if (value.revision !== (workflowRef.current.revision ?? 0)) return;
        setSnapshot({ key, ...value }); setError('');
      }, onError: setError,
    });
    syncRef.current = sync;
    return () => { sync.dispose(); if (syncRef.current === sync) syncRef.current = undefined; };
  }, [gateway, workflow.id, node.id, key, reload]);
  useEffect(() => { syncRef.current?.observe(workflow.revision, boundary); }, [workflow.revision, boundary, key, reload]);
  useEffect(() => { setTarget(''); }, [node.id, workflow.currentNodeId]);
  const controls = workflowControls(workflow);
  const selectedControl = manualStepControls(workflow, node);
  const ancestors = precedingDependencies(workflow, controls.current);
  const dependencies = (node.dependsOn ?? []).map(id => workflow.nodes.find(item => item.id === id)?.label ?? id);
  const unavailable = node.capability !== 'available';

  return <section className="mw-config" aria-label="实验配置">
    <aside className="mw-methods"><header><h2>实验方法</h2><span>{workflow.target}</span></header><div className="mw-method-columns" aria-hidden="true"><span>对象 / 方法</span><span>状态</span></div><ol>{workflow.nodes.map(item => {
      const state = manualStepControls(workflow, item);
      return <li key={item.id}><button type="button" aria-current={node.id === item.id ? 'step' : undefined} className={node.id === item.id ? 'selected' : ''} disabled={busy || (dirty && node.id !== item.id)} onClick={() => onSelectNode(item.id)}><span className="mw-method-label"><small>{item.resourceId ?? item.qubits ?? workflow.target}</small><strong>{item.label}</strong></span><span className={`mw-method-state ${item.engineState === 'verified' ? 'verified' : ''}`}>{item.capability === 'available' ? state.label : '未接入'}</span></button></li>;
    })}</ol></aside>
    <div className="mw-detail"><header className="mw-detail-heading"><div><span>{node.qubits || workflow.target}</span><h2>{node.label}</h2></div><span className="mw-task-state">{selectedControl.label}</span></header>
      <ol className="mw-experiment-phases" aria-label="当前实验实际执行流程">{experimentPhases(node).map(phase=><li key={phase.id}><button type="button" className={phase.state} onClick={()=>setTab(phase.id==='parameters'?'config':'results')}>{phase.label} · {({done:'已回报',active:'进行中',pending:'待执行/验收',failed:'失败/待核查'} as const)[phase.state]}</button></li>)}</ol>
      <div className="mw-tabs" role="tablist" aria-label="实验详情">{([{ id: 'config', label: '实验配置' }, { id: 'results', label: '实验结果' }, { id: 'history', label: '执行记录' }] as const).map(item => <button type="button" role="tab" id={`mw-tab-${item.id}`} aria-controls={`mw-panel-${item.id}`} aria-selected={tab === item.id} key={item.id} onClick={() => setTab(item.id)}>{item.label}</button>)}</div>
      <div className="mw-detail-content">
        {error && <p className="rp-error" role="alert">{error}<button className="secondary" disabled={busy} onClick={() => setReload(value => value + 1)}>重新读取</button></p>}
        <div role="tabpanel" id="mw-panel-config" aria-labelledby="mw-tab-config" hidden={tab !== 'config'}>
          <div className="mw-dependencies"><span>前置实验</span><p>{dependencies.length ? dependencies.join('、') : '无'}</p></div>
          <ManualParameterForm key={key} gateway={gateway} workflow={workflow} node={node} detail={detail} detailRevision={snapshot?.key === key ? snapshot.revision : undefined} busy={busy} onBusy={onBusy} canEdit={controls.edit && !unavailable && snapshot?.key === key && snapshot.revision === (workflow.revision ?? 0)} onDirtyChange={onDirty} onSaved={() => setReload(value => value + 1)} />
          <details className="mw-technical"><summary>方法与参数版本<ChevronDown size={13} /></summary><pre>{jsonText({ workflowId: workflow.id, resourceId: node.resourceId, procedureId: node.procedureId, ownerId: node.ownerId, capability: node.capability, parameterVersions: node.parameterVersions, dependsOn: node.dependsOn, adapter: workflow.adapter, adapterId: workflow.adapterId })}</pre></details>
        </div>
        {tab === 'results' && <div role="tabpanel" id="mw-panel-results" aria-labelledby="mw-tab-results"><MeasurementProgress node={node} workflow={workflow} /><LiveMeasurementSeries key={key} gateway={gateway} workflowId={workflow.id} node={node} adapterId={workflow.adapterId} archived={controls.terminal} /><RealResult result={node.result} comparisonSource={currentResultComparisonSource(workflow, node)} signalSource={currentResultComparisonSource(workflow, node, 'signals')} onCompareResult={onCompareResult} /><ScienceFluxComparison result={node.result} /></div>}
        {tab === 'history' && <div role="tabpanel" id="mw-panel-history" aria-labelledby="mw-tab-history"><ManualHistory detail={detail} workflow={workflow} node={node} onCompareResult={onCompareResult} /></div>}
      </div>
      <footer className="mw-controls">
        {(dirty || (!selectedControl.approve && selectedControl.reason)) && <p className="mw-action-reason" role="status">{dirty ? '请先保存或恢复参数' : selectedControl.reason}</p>}
        {controls.reconciliation && <button className="secondary" disabled={busy} onClick={() => void onAction('reconcile')}>核查回执</button>}
        {controls.hardware && <button className="secondary" disabled={busy || dirty} onClick={() => void onAction('confirm_hardware')}>确认接线</button>}
        <div className="mw-submit-row">{children}<div>
          {manualWorkbenchAction(workflow, node.id, 'backtrack', false, node.id) && <button className="secondary" disabled={busy || dirty} onClick={() => void onAction('backtrack', node.id)}><RotateCcw size={14} />重新调整</button>}
          {selectedControl.approve ? <button className="primary" disabled={busy || dirty} onClick={() => void onAction('approve', node.id)}><Check size={14} />确认结果</button> : <button className="primary" disabled={busy || dirty || !selectedControl.run} onClick={() => void onAction('run_step', node.id)}><Play size={14} />{node.attempt > 0 ? '重新测量' : '提交测量'}</button>}
        </div></div>
        {controls.backtrack && ancestors.length > 0 && <div className="mw-backtrack"><label><span>回退至</span><select aria-label="回退目标实验" value={target} disabled={busy || dirty} onChange={event => setTarget(event.target.value)}><option value="">选择前置实验</option>{ancestors.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</select></label><button className="secondary" disabled={busy || dirty || !ancestors.some(item => item.id === target)} onClick={() => void onAction('backtrack', target)}><RotateCcw size={13} />回退</button></div>}
      </footer>
    </div>
  </section>;
}

function ManualHistory({ detail, workflow, node, onCompareResult }: { detail?: NodeDetail; workflow: Workflow; node: ExperimentNode; onCompareResult?: (source: ResultComparisonSource) => void }) {
  return <div className="mw-history">{!detail ? <p className="rp-muted">正在读取执行记录…</p> : !detail.attempts.length ? <EmptyState title="暂无执行记录" /> : [...detail.attempts].reverse().map(attempt => <details className="rp-attempt" key={attempt.id}><summary><span>第 {attempt.number} 次 · {({ attention: '待处理', cancelled: '已取消' } as Record<string, string>)[attempt.state] ?? engineLabel(attempt.state)}</span><time>{new Date(attempt.startedAt).toLocaleString('zh-CN')}</time></summary>{attempt.error != null && <details className="rp-error"><summary>执行错误</summary><pre>{jsonText(attempt.error)}</pre></details>}<RealResult result={attempt.result} compact comparisonSource={attemptResultComparisonSource(workflow, node, attempt)} signalSource={attemptResultComparisonSource(workflow, node, attempt, 'signals')} onCompareResult={onCompareResult} /><ScienceFluxComparison result={attempt.result} /><details><summary>执行参数与回执</summary><pre>{jsonText({ id: attempt.id, operationId: attempt.operationId, parameters: attempt.parameters, parameterVersions: attempt.parameterVersions })}</pre></details></details>)}
    {!!detail?.decisions.length && <section className="mw-decisions"><h3>操作与回退</h3>{[...detail.decisions].reverse().map(decision => <article key={decision.id}><div><strong>{({ approve: '确认结果', accept: '验收', backtrack: '回退', retry: '复测', adjust: '调参', pause: '暂停', abort: '终止', parameters_updated: '保存配置', commit: '提交校准' } as Record<string, string>)[decision.action] ?? decision.action}</strong><time>{new Date(decision.createdAt).toLocaleString('zh-CN')}</time></div><p>{decision.reason}</p>{decision.targetNodeId && <p>回退目标：{workflow.nodes.find(item => item.id === decision.targetNodeId)?.label ?? decision.targetNodeId}</p>}<details><summary>操作回执</summary><pre>{jsonText(decision)}</pre></details></article>)}</section>}
    {!!workflow.events.length && <details className="mw-events"><summary>任务事件</summary><ol>{[...workflow.events].reverse().map((event, index) => <li key={`${event.time}-${index}`}><time>{event.time}</time><span>{event.message}</span>{event.technicalDetails && <details><summary>原始记录</summary><pre>{JSON.stringify(event.technicalDetails, null, 2)}</pre></details>}</li>)}</ol></details>}
  </div>;
}
