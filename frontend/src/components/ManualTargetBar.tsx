import type { ReactNode } from 'react';
import { Check, ChevronDown, Network, X } from 'lucide-react';
import { pairLabel } from '../lib/manualTargetSession';
import type { ManualPair, ManualTargets } from '../lib/manualTargetSession';
import './manual-target-bar.css';

interface Props {
  targets: ManualTargets;
  available: ManualPair[];
  resources: { id: string; label: string }[];
  confirmed(id: string): boolean;
  onQubit(id: string): void;
  onPair(pair: ManualPair): void;
  onClear(): void;
  open: boolean;
  onToggle(): void;
  disabled: boolean;
  issue?: string;
  chip?: string;
  task?: string;
  workingPoint?: boolean;
  children: ReactNode;
}

export default function ManualTargetBar({ targets, available, resources, confirmed, onQubit, onPair,
  onClear, open, onToggle, disabled, issue, chip, task, workingPoint, children }: Props) {
  const standalone = targets.qubits.filter(id => !targets.pairs.some(pair => pair.from === id || pair.to === id));
  const hasSelection = !!targets.qubits.length;
  return <>
    <section className="mw-target-bar" aria-label="常驻实验对象">
      <div className="mw-target-title"><Network size={17}/><div><strong>常驻对象</strong><small>{chip || '当前执行器'}</small></div></div>
      <div className="mw-chosen" aria-live="polite">
        {targets.pairs.map(pair => <button key={pair.edgeId} type="button" aria-label={'移除 ' + pairLabel(pair)}
          disabled={disabled} onClick={() => onPair(pair)}>{pairLabel(pair)}<X size={12}/></button>)}
        {standalone.map(id => <button type="button" key={id} aria-label={'移除 ' + id}
          disabled={disabled} onClick={() => onQubit(id)}>{id}<X size={12}/></button>)}
        {!hasSelection && <span>选择比特、比特对或耦合器，后续实验可复用。</span>}
      </div>
      {task && <span className="mw-current-task">当前任务 · {task}</span>}
      {workingPoint && <span className="mw-current-task">复测沿用来源点位</span>}
      <div className="mw-target-actions">
        {hasSelection && <button type="button" className="mw-clear-targets" disabled={disabled} onClick={onClear}>清空</button>}
        <button className="secondary" type="button" aria-expanded={open} aria-controls="mw-target-panel" onClick={onToggle}>
          {open ? <><Check size={14}/>收起选择</> : <>{hasSelection ? '更改对象' : '选择对象'}<ChevronDown size={14}/></>}
        </button>
      </div>
      {issue && <div role="status" className="mw-scan-error">{issue}</div>}
    </section>
    {open && <section id="mw-target-panel" aria-label="选择常驻对象">
      {children}
      <aside>
        <h3>比特 · 可多选</h3>
        <div className="mw-target-list">
          {resources.map(item => <button key={item.id} type="button" disabled={disabled || !confirmed(item.id)}
            title={confirmed(item.id) ? item.label : '实测身份待核实'} aria-pressed={targets.qubits.includes(item.id)}
            onClick={() => onQubit(item.id)}>{item.id}</button>)}
          {!resources.length && <small>暂无可选比特。请核对执行器或选择已发布的芯片。</small>}
        </div>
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
      </aside>
    </section>}
  </>;
}
