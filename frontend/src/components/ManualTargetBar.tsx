import type { ReactNode } from 'react';
import { ArrowLeft, Network, X } from 'lucide-react';
import type { TopologyExample } from '../lib/topologyExamples';
import { couplerLabel, pairLabel } from '../lib/manualTargetSession';
import type { ManualPair, ManualTargets } from '../lib/manualTargetSession';
import './manual-target-bar.css';

interface SelectionProps {
  targets: ManualTargets;
  onQubit(id: string): void;
  onPair(pair: ManualPair): void;
  disabled: boolean;
  children?: ReactNode;
}

interface SummaryProps extends SelectionProps {
  editing: boolean;
  deferred: boolean;
  onClear(): void;
  onEdit?(): void;
  issue?: string;
  chip?: string;
  task?: string;
  workingPoint?: boolean;
}

export default function ManualTargetBar({ targets, onQubit, onPair, onClear, onEdit,
  editing, deferred, disabled, issue, chip, task, workingPoint, children }: SummaryProps) {
  const standalone = targets.qubits.filter(id => !targets.pairs.some(pair => pair.from === id || pair.to === id));
  const items = [
    ...targets.pairs.map(pair => ({ key: 'pair:' + pair.edgeId, label: pairLabel(pair), remove: () => onPair(pair) })),
    ...standalone.map(id => ({ key: 'qubit:' + id, label: id, remove: () => onQubit(id) })),
  ];
  return <section className={editing ? 'mw-target-bar mw-target-next' : 'mw-target-bar'} aria-label="常驻实验对象">
    <div className="mw-target-title"><Network size={17}/><div><strong>{editing ? '已选对象' : '常驻对象'}</strong>
      <small>{chip || '当前执行器'}</small></div></div>
    <div className="mw-chosen" aria-live="polite">
      {items.map(item => editing ? <button key={item.key} type="button" aria-label={'移除 ' + item.label}
        disabled={disabled} onClick={item.remove}>{item.label}<X size={12}/></button>
        : <strong key={item.key}>{item.label}</strong>)}
      {!items.length && <span>{deferred ? '在模板或实测来源中指定' : editing ? '请先选择实验对象' : '尚未选择'}</span>}
    </div>
    {task && <span className="mw-current-task">当前任务 · {task}</span>}
    {workingPoint && <span className="mw-current-task">复测沿用来源点位</span>}
    <div className="mw-target-actions">
      {editing && items.length > 0 && <button type="button" className="mw-clear-targets" disabled={disabled} onClick={onClear}>清空</button>}
      {onEdit && <button className="secondary" type="button" disabled={disabled} onClick={onEdit}><ArrowLeft size={14}/>更改对象</button>}
      {children}
    </div>
    {issue && <div role="status" className="mw-scan-error">{issue}</div>}
  </section>;
}

interface OptionsProps extends SelectionProps {
  published: boolean;
  planning?: boolean;
  replay?: boolean;
  example?: TopologyExample;
  available: ManualPair[];
  resources: { id: string; label: string }[];
  selectable(id: string): boolean;
  defer?: ReactNode;
}

export function ManualTargetOptions({ published, example, planning, replay, targets, available, resources, selectable,
  onQubit, onPair, disabled, children, defer }: OptionsProps) {
  const links = <div className="mw-links">
    {available.map(group => {
      const { from, to, edgeId } = group;
      const current = targets.pairs.find(pair => pair.edgeId === edgeId);
      const label = couplerLabel(group);
      return <div key={edgeId}>
        <button type="button" aria-pressed={!!current && !couplerLabel(current)} disabled={disabled}
          onClick={() => onPair({ from, to, edgeId })}>{from} ↔ {to}</button>
        {label ? <button type="button" aria-label={`整组 ${pairLabel(group)}`}
          aria-pressed={!!current && couplerLabel(current) === label} disabled={disabled}
          onClick={() => onPair(group)}>{label}</button> : <small>耦合器未映射</small>}
      </div>;
    })}
  </div>;
  return <section id="mw-target-panel" aria-label="选择常驻对象">
    {children}
    <aside>
      {example && <>
        <h3>示例版图 · 仅限本地草稿</h3>
        <p>{example.readout ? 'Q 可多选。R1–R6 与比特共用读出线，无比特间耦合标注。'
          : '点比特可多选，点连线选比特对，点 C 选整组。C 按两端区分，暂无实测编号。'}</p>
      </>}
      {resources.length > 1 && !planning && <><h3>比特 · 可多选</h3>
        <div className={example?.access ? 'mw-target-list mw-grid-qubits' : 'mw-target-list'}>
          {resources.map(item => <button key={item.id} type="button" disabled={disabled || !selectable(item.id)}
            title={selectable(item.id) ? item.label : '实测身份待核实'} aria-pressed={targets.qubits.includes(item.id)}
            onClick={() => onQubit(item.id)}>{item.id}</button>)}
        </div></>}
      {!resources.length && <p>{replay ? '当前目录没有回放资源。' : '暂无可选比特。请核对执行器或选择已发布的芯片。'}</p>}
      {example ? <>
        {!!available.length && <details><summary>比特对与耦合器 · {available.length} 组</summary>{links}</details>}
        <p>实测请切换到当前执行器或已发布芯片。</p>
        {defer}
      </> : replay ? <p>回放使用已归档的数据，不占用测量设备。切回真实测量时保留原选择。</p>
        : planning && !published ? <p>使用当前执行器的固定接线。确认计划前不会创建任务或启动测量。</p>
        : !published ? <p>选择已发布的芯片版本，可在拓扑图上点选比特、比特对和耦合器。</p> : <>
        <h3>已确认连接</h3>
        {available.length ? <>
          <p>{planning ? '单比特校准请选择一个比特。查看连线后仍可切回手动实验。' : '点连线选比特对，点耦合器编号选整组。再次点击可取消。'}</p>
          {links}
        </> : <p>请在「设备与芯片」核实比特身份、耦合连线和来源，发布芯片后在上方选择版本。</p>}
      </>}
    </aside>
    {!example && defer}
  </section>;
}
