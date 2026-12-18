import type { Catalog, CreateWorkflowInput, Policy, WorkflowCoverage } from '../types.ts';
import type { Configuration } from './workspaceGateway.ts';
import { creationInput } from './workflowCreationBinding.ts';
import { emptySelection, expandSelection, manualBindingIssue } from './manualTargetSession.ts';
import type { ManualSelection } from './manualTargetSession.ts';
import { selectableResources } from './workflowResources.ts';

export interface PlanSettings {
  mode: 'replay' | 'real';
  experiment: 'single' | 'two';
  name: string;
  policy: Policy;
  coverage: WorkflowCoverage;
}

export const initialPlan: PlanSettings = {
  mode: 'real', experiment: 'single', name: '', policy: 'autopilot', coverage: 'full',
};

// Never use a design label or a published resource as an alias for a recording.
// Switching to replay does not write to the persistent live selection.
export function replaySelection(live: ManualSelection, catalog?: Catalog): ManualSelection {
  const available = selectableResources(catalog, 'replay');
  const ids = live.chipVersionId || live.previewId ? [] : live.qubits.filter(id => available.some(q => q.id === id));
  return { ...emptySelection(), qubits: ids };
}

export function preparePlan(settings: PlanSettings, selection: ManualSelection, chips: Configuration[],
  deployments: Configuration[], catalog?: Catalog): { form?: CreateWorkflowInput; issue?: string } {
  const {mode, experiment, name, policy, coverage} = settings;
  const published = !!selection.chipVersionId;
  const ids = expandSelection(selection).qubits;
  if (selection.previewId) return {issue:'示例仅用于手动模板。请选择当前执行器、已发布芯片或历史回放。'};
  if (mode === 'replay' && (published || selection.deploymentVersionId)) return {issue:'回放只能使用历史资源。'};
  if (published && experiment === 'two') return {issue:'发布配置只支持单比特校准。双比特请使用历史回放或当前执行器。'};
  if (published && !selection.deploymentVersionId) return {issue:'请选择已核对的接线版本。'};
  if (!published && selection.deploymentVersionId) return {issue:'请重新选择芯片和接线版本。'};
  if (experiment === 'two' && selectableResources(catalog,mode).length < 2) {
    return {issue:mode === 'real' ? '当前执行器没有两个可用比特。可切换至历史回放。' : '历史目录中没有两个可用比特。'};
  }
  if (experiment === 'single' && ids.length !== 1) return {issue:ids.length
    ? '单比特校准需要一个比特。可快速单选，或返回手动实验沿用整组。' : '请选择一个比特。'};
  if (experiment === 'two' && ids.length !== 2) return {issue:'双比特校准需要两个不同的比特。'};
  const wiring = deployments.flatMap(c => c.versions ?? []).find(v => v.id === selection.deploymentVersionId);
  if (published) {
    const chip = chips.flatMap(c => c.versions ?? []).find(v => v.id === selection.chipVersionId);
    const issue = manualBindingIssue(ids, chip, wiring);
    if (issue) return {issue};
  }
  // Construct a new full workflow. A manual procedure, point, operation ID or
  // previous source authorization must never follow a target into this plan.
  const input: CreateWorkflowInput = {
    mode, experiment, name, policy: mode === 'replay' ? 'threshold' : policy, coverage: mode === 'replay' ? 'main' : coverage,
    type: 'adaptive', scenario: 'normal', machine: published ? wiring?.machine || wiring?.name || '' : '八号机',
    qubits: ids.length, target: '', resourceIds: ids,
    ...(published && {chipVersionId: selection.chipVersionId, deploymentVersionId: selection.deploymentVersionId}),
  };
  try {
    const resolved = creationInput(input, published ? 'published' : 'fixed', chips, deployments, catalog);
    return { form:{...resolved, name} };
  } catch (cause) { return {issue:cause instanceof Error ? cause.message : String(cause)}; }
}
