import { useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { ArrowRight, Play, SlidersHorizontal } from 'lucide-react';
import type { CreateWorkflowInput, SimulationCoupler, Workflow } from '../types';
import type { Configuration } from '../lib/workspaceGateway';
import type { TopologyEdge } from '../lib/configurationDiagrams';
import { ApiError } from '../lib/remoteGateway';
import {
  lastXeb,
  linkFor,
  matchesCoupler,
  neighbors,
  parameterMap,
  protocols,
  publishedMap,
  reading,
  resolveCouplers,
  selectTarget,
  type Layer,
  type ManualPairTest,
  type TopologyRequest,
} from '../lib/topologyTesting';
import CouplingMap from './CouplingMap';
import './topology-testing.css';

export interface TopologyCreation {
  workflows: Workflow[];
  source?: Workflow;
  connected: boolean;
  submit: (input: TopologyRequest) => Promise<void>;
}

type PairFields = Pick<CreateWorkflowInput, 'name' | 'target' | 'resourceIds'>;

interface Props<T extends PairFields> extends TopologyCreation {
  chip: Configuration;
  wiring: Configuration;
  couplers?: SimulationCoupler[];
  form: T;
  onChange: (value: T) => void;
  manualProtocol?: ManualPairTest;
  onCancel?: () => void;
  workflow?: { title: ReactNode; fields: (disabled: boolean, standalone: boolean) => ReactNode };
  busy: boolean;
}

type PairProtocol = (typeof protocols.two)[number]['id'];

export default function TopologyTesting<T extends PairFields>({
  chip,
  wiring,
  couplers,
  form,
  onChange,
  onCancel,
  workflows,
  source,
  manualProtocol,
  workflow,
  connected,
  busy,
  submit,
}: Props<T>) {
  const { nodes, edges } = useMemo(() => publishedMap(chip, wiring), [chip, wiring]);
  const devices = useMemo(() => resolveCouplers(edges, couplers), [edges, couplers]);
  const couplerFieldId = useId();
  const deviceOptions = useMemo(
    () => [...devices.values()].sort((a, b) => a.id.localeCompare(b.id, 'en', { numeric: true })),
    [devices],
  );
  const [layer, setLayer] = useState<Layer>('t1_us');
  const [workflowProtocol, setProtocol] = useState<PairProtocol>(
    () => protocols.two.find(p => p.id === source?.topologyRun?.protocol)?.id ?? 'cz_full',
  );
  const protocol = manualProtocol ?? workflowProtocol;
  const [warning, setWarning] = useState('');
  const [uncertain, setUncertain] = useState<TopologyRequest>();
  const [sending, setSending] = useState<'draft' | 'start'>();
  const submitting = useRef(false);
  const locked = busy || !!sending || !!uncertain;
  const ids = form.resourceIds ?? [];
  const link = linkFor(edges, ids);
  const device = link && devices.get(link.id);
  const project = protocols.two.find(p => p.id === protocol)!;
  const scanning = protocol === 'tq_exchange_off';
  const adjacent = ids.length ? neighbors(edges, ids[0]) : [];
  const inUse = new Set(
    workflows.filter(w => w.status === 'running' || w.status === 'queued').flatMap(w => w.resourceIds ?? []),
  );
  const occupied = ids.filter(id => inUse.has(id));
  const available = connected && !!link && (!scanning || !!device) && !locked;
  const frequencies = useMemo(() => parameterMap(chip, 'drive_hz'), [chip]);
  const a = frequencies.get(ids[0]),
    b = frequencies.get(ids[1]);
  const delta = a !== undefined && b !== undefined ? Math.abs(a - b) * 1000 : undefined;
  const suggestedName = link
    ? ids.join(' / ') + ' · ' + project.label + (device ? ' · ' + device.id : '')
    : '选定比特对后自动命名';

  const { xeb, idlePoints } = useMemo(() => {
    const finished = workflows
      .filter(w => {
        if (!w.simulation || w.experiment !== 'two' || w.status !== 'completed') return false;
        const saved = w.topologyRun;
        return (
          !saved ||
          (saved.chipVersionId === chip.id &&
            saved.deploymentVersionId === wiring.id &&
            (!saved.couplerId || matchesCoupler(w, devices.get(saved.edgeId ?? ''))))
        );
      })
      .sort((a, b) => (b.finishedAt ?? b.createdAt).localeCompare(a.finishedAt ?? a.createdAt));
    const idlePoints = new Map<string, number>();
    for (const w of finished) {
      const edgeId = w.topologyRun?.edgeId;
      if (!edgeId || !w.topologyRun?.couplerId || idlePoints.has(edgeId)) continue;
      const value = reading(w, 'tq_exchange_off', '闲置点');
      if (value !== undefined) idlePoints.set(edgeId, value);
    }
    return { xeb: lastXeb(finished, edges), idlePoints };
  }, [workflows, chip.id, wiring.id, devices, edges]);

  function select(next: string[], message = '') {
    if (locked) return;
    setWarning(message);
    onChange({ ...form, resourceIds: next, target: next.join(' / ') });
  }

  function choose(id: string) {
    const next = selectTarget('two', ids, id, edges);
    select(next.ids, next.warning);
  }

  function selectLink(edge: TopologyEdge) {
    select([edge.from, edge.to]);
  }

  async function create(start: boolean) {
    if (submitting.current || busy || !connected) return;
    if (!uncertain && (!available || (start && occupied.length))) return;
    const request = uncertain ?? {
      operationId: crypto.randomUUID(),
      start,
      ...(manualProtocol && { manual: true as const }),
      name: form.name.trim(),
      protocol,
      resourceIds: ids,
      edgeId: link?.id,
      couplerId: device?.id,
      chipVersionId: chip.id,
      deploymentVersionId: wiring.id,
    };
    submitting.current = true;
    setSending(request.start ? 'start' : 'draft');
    setWarning('');
    try {
      await submit(request);
    } catch (err) {
      if (err instanceof ApiError && err.status < 500 && err.status !== 408) {
        setUncertain(undefined);
        setWarning(err.message);
      } else {
        setUncertain(request);
        setWarning('未收到完整回执。可重试同一操作，或回到任务列表核对。');
      }
    } finally {
      submitting.current = false;
      setSending(undefined);
    }
  }

  const issue =
    warning ||
    (!nodes.length
      ? '当前没有可用的模拟比特。'
      : !connected
        ? '正在连接本机服务，请稍候。'
        : scanning && link && !device
          ? '这对比特没有独立耦合器。请选带 C 编号的连线，或更换测试项目。'
          : occupied.length
            ? occupied.join('、') + ' 正在测试中，可先创建草稿。'
            : '');

  const couplerSelect = (
    <select
      id={couplerFieldId}
      value={device?.id ?? ''}
      disabled={locked || !deviceOptions.length}
      onChange={e => {
        const next = deviceOptions.find(item => item.id === e.target.value);
        if (next) selectLink(next.edge);
      }}
    >
      <option disabled value="">
        {!deviceOptions.length
          ? '暂无可选耦合器'
          : link
            ? (workflow ? '无独立耦合器' : '当前比特对无独立耦合器')
            : workflow ? '选择耦合器' : '选择耦合器，自动匹配两端比特'}
      </option>
      {deviceOptions.map(({ id, edge }) => (
        <option key={id} value={id}>
          {id} · {edge.from} — {edge.to}
          {inUse.has(edge.from) || inUse.has(edge.to) ? ' · 占用' : ''}
        </option>
      ))}
    </select>
  );
  const nameField = (
    <label className={workflow ? undefined : "qt-field"}>
      任务名称
      <input
        aria-label="任务名称"
        value={form.name}
        maxLength={120}
        placeholder={suggestedName}
        disabled={locked}
        onChange={e => onChange({ ...form, name: e.target.value })}
      />
    </label>
  );
  const graph = (
    <CouplingMap
      chip={chip}
      nodes={nodes}
      edges={edges}
      devices={devices}
      mode="two"
      ids={ids}
      busy={inUse}
      locked={locked}
      layer={layer}
      onLayer={setLayer}
      xeb={xeb}
      idlePoints={idlePoints}
      onLink={selectLink}
      onSite={choose}
    />
  );
  return (
    <>
      {workflow?.title}
      <form
        className={workflow ? 'wf-pair' : 'qt-workspace qt-pair-form'}
        onChangeCapture={event => { if (workflow && event.target instanceof HTMLSelectElement && !event.target.closest('.wf-topology')) setWarning(''); }}
        onSubmit={e => {
          e.preventDefault();
          if (!uncertain) void create(false);
        }}
      >
        {workflow ? <>
          {workflow.fields(locked, protocol !== 'cz_full')}
          <div className="wf-pair-options">
            <div>
              <label htmlFor={couplerFieldId}>耦合器</label>
              {couplerSelect}
            </div>
            <label>
              测试项目
              <select
                aria-label="测试项目"
                value={protocol}
                disabled={locked}
                onChange={e => {
                  setProtocol(e.target.value as PairProtocol);
                  setWarning('');
                }}
              >
                {protocols.two.map(p => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="qt-pair-note" aria-live="polite">
              <span className="wf-steps">{project.label} · {protocol === 'cz_full' ? 23 : 1} 个步骤</span>
              {scanning && device ? <span>{device.controlLine}</span> :
                delta !== undefined && <span>驱动频差 {Number(delta.toFixed(2))} MHz</span>}
              <button type="button" disabled={locked || !ids.length} onClick={() => select([])}>清空</button>
            </div>
          </div>
          {nameField}
          {issue && <p className="rp-error" role="alert">{issue}</p>}
          <div className="qt-workspace wf-topology">{graph}</div>
        </> : <>
          <section className="qt-setup" aria-label="双比特实验配置">
            <h3>
              <SlidersHorizontal size={16} />
              实验配置
            </h3>
            <div className="qt-row qt-label">
              <span>测试比特对</span>
              <button type="button" disabled={locked || !ids.length} onClick={() => select([])}>
                清空
              </button>
            </div>
            <div className="qt-targets">
              {['A', 'B'].map((tag, i) => {
                const frequency = frequencies.get(ids[i]);
                return (
                  <label key={tag} className={ids[i] ? 'filled' : ''}>
                    <b>{tag}</b>
                    <select
                      aria-label={i ? '第二个资源' : '目标资源'}
                      value={ids[i] ?? ''}
                      disabled={locked || !!(i && !ids[0])}
                      onChange={e => {
                        const q = e.target.value;
                        if (i) select([ids[0], q]);
                        else select(ids[1] && linkFor(edges, [q, ids[1]]) ? [q, ids[1]] : [q]);
                      }}
                    >
                      <option disabled value="">
                        待选择
                      </option>
                      {nodes
                        .filter(n => !i || adjacent.includes(n.resourceId))
                        .map(({ resourceId: q }) => (
                          <option key={q} value={q}>
                            {q}
                            {inUse.has(q) ? ' · 占用' : ''}
                          </option>
                        ))}
                    </select>
                    {frequency !== undefined && <small>{frequency.toFixed(3)} GHz</small>}
                  </label>
                );
              })}
            </div>
            <div className="qt-field qt-coupler-field">
              <div className="qt-row">
                <label htmlFor={couplerFieldId}>耦合器</label>
                <div className="qt-pair-note" aria-live="polite">
                  {ids.length === 1 ? (
                    <div className="qt-neighbors">
                      直连{' '}
                      {adjacent.map(id => (
                        <button key={id} type="button" disabled={locked} onClick={() => choose(id)}>
                          {id}
                        </button>
                      ))}
                    </div>
                  ) : scanning && device ? (
                    device.controlLine
                  ) : (
                    delta !== undefined && <span>驱动频差 {Number(delta.toFixed(2))} MHz</span>
                  )}
                </div>
              </div>
              {couplerSelect}
            </div>

            <p className="qt-description">
              {scanning && device ? '扫描 ' + device.id + ' 偏置 · −0.5 至 0.5 Φ₀ · 61 点' : project.description}
            </p>
            {nameField}
            {issue && (
              <p className="qt-warning" role="alert">
                {issue}
              </p>
            )}
            <div className="qt-row qt-steps">
              <span>预计执行</span>
              <strong>{protocol === 'cz_full' ? 23 : 1} 个步骤</strong>
            </div>
          </section>
          {graph}
        </>}
        <div className="rp-modal-actions">
          {manualProtocol ? <span>下一步创建草稿，确认后再运行模拟</span> : <button type="button" className="secondary" disabled={busy || !!sending} onClick={onCancel}>
            取消
          </button>}
          {uncertain ? (
            <button
              type="button"
              className="primary"
              disabled={busy || !!sending || !connected}
              onClick={() => void create(!!uncertain.start)}
            >
              重试同一操作
            </button>
          ) : manualProtocol ? (
            <button type="submit" className="primary" disabled={!available}>
              {sending ? '正在创建…' : '下一步'}<ArrowRight size={14} />
            </button>
          ) : (
            <>
              <button type="submit" className="secondary" disabled={!available}>
                {sending === 'draft' ? '创建中…' : '创建草稿'}
              </button>
              <button
                type="button"
                className="primary"
                disabled={!available || !!occupied.length}
                onClick={() => void create(true)}
              >
                <Play size={14} fill="currentColor" />
                {sending === 'start' ? '提交中…' : '创建并运行'}
              </button>
            </>
          )}
        </div>
      </form>
    </>
  );
}
