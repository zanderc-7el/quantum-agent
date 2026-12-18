import { useRef, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import type { Catalog, CreateWorkflowInput, Policy } from '../types';
import type { Configuration } from '../lib/workspaceGateway';
import { creationInput, publishedVersions, resetCreationBinding } from '../lib/workflowCreationBinding';
import { defaultCoverage } from '../lib/workflowCoverage';
import { offersSmartStart } from '../lib/smartQ11Launch';
import { WorkflowCoverageSelect } from './WorkflowCoverage';
import './workflow-creation-form.css';

interface PlanProps {
  catalog?: Catalog;
  form: CreateWorkflowInput;
  onChange(form: CreateWorkflowInput): void;
  chips: Configuration[];
  deployments: Configuration[];
  busy: boolean;
  onCreate(input: CreateWorkflowInput): Promise<void>;
  onSmartStart?(input: CreateWorkflowInput): Promise<void>;
}

const guidance: Record<Policy, string> = {
  autopilot: '按蓝图自动推进，遇到异常时由智能体分析并提出处置方案。',
  threshold: '按蓝图推进，遇到异常时暂停，等待人工决策。',
  strict: '按整套蓝图逐步测量、逐项验收。只做单项测量请用手动实验。',
};

export default function WorkflowCreationForm({ catalog, form, onChange, chips, deployments, busy, onCreate, onSmartStart }: PlanProps) {
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const submitting = useRef(false);
  const locked = busy || sending;
  const published = !!(form.chipVersionId || form.deploymentVersionId);
  const real = form.mode === 'real';
  const two = form.experiment === 'two';
  const chip = publishedVersions(chips).find(item => item.id === form.chipVersionId);
  const wiring = publishedVersions(deployments).find(item => item.id === form.deploymentVersionId);
  const coverageCatalog = published && catalog ? {
    ...catalog, workingPointCoverage: { ...catalog.workingPointCoverage, available: false, resourceIds: [],
      reason: '初值来自所选发布芯片，不能复用固定配置的工作点。' },
  } as Catalog : catalog;

  // Never carry a single-method request, its references or operation ID into a blueprint.
  let input: CreateWorkflowInput | undefined;
  let problem = '';
  try {
    const plan = resetCreationBinding(form, {
      resourceIds: form.resourceIds, chipVersionId: form.chipVersionId, deploymentVersionId: form.deploymentVersionId,
      qubits: two ? 2 : 1, coverage: real ? form.coverage ?? defaultCoverage('real') : 'main',
    });
    input = creationInput(plan, published ? 'published' : 'fixed', chips, deployments, catalog);
    if (!form.name.trim() && two && real) input.name = input.target + ' · 双比特校准';
  } catch (cause) {
    problem = cause instanceof Error ? cause.message : String(cause);
  }
  const smart = !!input && !!onSmartStart && offersSmartStart(input, catalog, published);
  const change = (fields: Partial<CreateWorkflowInput>) => {
    if (locked) return;
    setError('');
    onChange({ ...form, ...fields });
  };
  const submit = async () => {
    if (!input || locked || submitting.current) return;
    submitting.current = true;
    setSending(true);
    setError('');
    try {
      if (smart && onSmartStart) await onSmartStart(input);
      else await onCreate(input);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      submitting.current = false;
      setSending(false);
    }
  };

  return <form className="mw-object wf-plan" aria-label="确认计划" onSubmit={event => {
    event.preventDefault();
    // Enter in the name field can save a draft, never authorize a physical start.
    if (!smart) void submit();
  }}>
    <header>
      <h2>确认计划</h2>
      <span className="mw-task-state">{real ? '真实测量' : '历史回放'}</span>
    </header>
    <dl className="wf-plan-summary">
      <div><dt>实验目标</dt><dd>{two ? '双比特校准' : '单比特校准'} · {input?.target || form.resourceIds?.join(' / ') || '待选择'}</dd></div>
      <div><dt>机台</dt><dd>{form.machine || '待确认'}</dd></div>
      {published ? <>
        <div><dt>芯片版本</dt><dd>{chip?.choiceLabel ?? '待核对'}</dd></div>
        <div><dt>接线版本</dt><dd>{wiring?.choiceLabel ?? '待核对'}</dd></div>
      </> : <div><dt>配置来源</dt><dd>{real ? catalog?.adapter?.name || catalog?.adapter?.id || '当前执行器配置' : '历史测量记录'}</dd></div>}
    </dl>
    <fieldset className="mw-object-fields" disabled={locked}>
      <label className="mw-wide"><span>任务名称</span>
        <input aria-label="任务名称" maxLength={120} value={form.name} placeholder={input?.name}
          onChange={event => change({ name: event.target.value })}/>
      </label>
      {real && <>
        <div>
          <label><span>执行策略</span>
            <select aria-label="执行策略" value={form.policy} onChange={event => change({ policy: event.target.value as Policy })}>
              <option value="autopilot">智能运行</option>
              <option value="threshold">异常时决策</option>
              <option value="strict">按蓝图人工逐步</option>
            </select>
          </label>
          <p>{guidance[form.policy]}</p>
        </div>
        <WorkflowCoverageSelect catalog={coverageCatalog} form={form} onChange={coverage => change({ coverage })}/>
      </>}
    </fieldset>
    {two && <p className="wf-plan-note">{real ? '测量范围对应单比特前置步骤。双比特真机测项尚未接入。'
      : '双比特校准包含单比特前置步骤。可回放的测项取决于已有记录。'}</p>}
    {(problem || error) && <p className="wf-plan-note" role="alert">{problem || error}</p>}
    <footer>
      <span>{smart ? '请核对八号机 Q11 的主机读出、XY 驱动和采集卡接线。确认后立即开始测量。'
        : real ? '仅创建工作流草稿，稍后在任务中启动测量。' : '仅创建回放草稿。回放读取历史记录，不连接设备。'}</span>
      <button className="primary" disabled={locked || !input} type={smart ? 'button' : 'submit'}
        onClick={smart ? () => void submit() : undefined}>
        {sending ? '正在提交…' : smart ? '确认接线并开始 Q11 实测' : '创建工作流'}<ArrowRight size={15}/>
      </button>
    </footer>
  </form>;
}
