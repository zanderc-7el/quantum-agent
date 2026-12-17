import type { ReactNode } from 'react';
import { ArrowLeft, Network, X } from 'lucide-react';
import { pairLabel } from '../lib/manualTargetSession';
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
  available: ManualPair[];
  resources: { id: string; label: string }[];
  confirmed(id: string): boolean;
}

export function ManualTargetOptions({ published, targets, available, resources, confirmed, onQubit, onPair, disabled, children }: OptionsProps) {
  return <section id="mw-target-panel" aria-label="选择常驻对象">
      {children}
      <aside>
        {resources.length > 1 && <><h3>比特 · 可多选</h3>
        <div className="mw-target-list">
          {resources.map(item => <button key={item.id} type="button" disabled={disabled || !confirmed(item.id)}
            title={confirmed(item.id) ? item.label : '实测身份待核实'} aria-pressed={targets.qubits.includes(item.id)}
            onClick={() => onQubit(item.id)}>{item.id}</button>)}
        </div></>}
        {!resources.length && <p>暂无可选比特。请核对执行器或选择已发布的芯片。</p>}
        {!published ? <p>选择已发布的芯片版本，可在拓扑图上点选比特、比特对和耦合器。</p> : <>
        <h3>已确认连接</h3>
        {available.length ? <>
          <p>点连线选比特对，点耦合器编号选整组。再次点击可取消。</p>
          <div className="mw-links">
            {available.map(({ from, to, edgeId, coupler }) => {
              const current = targets.pairs.find(pair => pair.edgeId === edgeId);
              return <div key={edgeId}>
                <button type="button" aria-pressed={!!current && !current.coupler} disabled={disabled}
                  onClick={() => onPair({ from, to, edgeId })}>{from} ↔ {to}</button>
                {coupler ? <button type="button" aria-pressed={current?.coupler === coupler} disabled={disabled}
                  onClick={() => onPair({ from, to, edgeId, coupler })}>{coupler}</button> : <small>耦合器未映射</small>}
              </div>;
            })}
          </div>
        </> : <p>请在「设备与芯片」核实比特身份、耦合连线和来源，发布芯片后在上方选择版本。</p>}
        </>}
      </aside>
  </section>;
}
