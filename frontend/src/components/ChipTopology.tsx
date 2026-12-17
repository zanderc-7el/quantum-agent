import { useState } from 'react';
import { isRasterImage, topologySelection } from '../lib/configurationDiagrams';
import type { ChipTopologyData } from '../lib/configurationDiagrams';
import { examplePairs, type TopologyExample } from '../lib/topologyExamples';
import { couplerLabel, selectablePairs } from '../lib/manualTargetSession';
import type { ManualPair, ManualTargets } from '../lib/manualTargetSession';
import type { Qubit } from '../lib/workspaceGateway';
import { diagramSourceLabel } from '../lib/diagramSource';
import { DiagramSourceEvidence } from './DiagramSource';
import './configuration-diagrams.css';

export default function ChipTopology({ scope, topology: provided, example, qubits = [], selectedResourceId, onSelect, disabled = false, multiple }: {
  example?: TopologyExample;
  multiple?: { targets: ManualTargets; available: ManualPair[]; onPair(pair: ManualPair): void };
  scope: string; topology?: ChipTopologyData; qubits?: Qubit[]; selectedResourceId?: string; onSelect?(id: string): void; disabled?: boolean }) {
  const [selection, setSelection] = useState<{ scope: string; resourceId: string }>();
  const [zoom, setZoom] = useState(1);
  const [showAccess, setShowAccess] = useState(false);
  const topology = example?.topology ?? provided;
  const frame = example?.frame;
  const access = showAccess ? example?.access : undefined;
  const readout = example?.readout;
  const pairs = multiple?.available ?? (example ? examplePairs(example) : selectablePairs(topology, qubits));
  const nodes = (topology?.nodes ?? []).filter(n => Number.isFinite(n.x) && Number.isFinite(n.y));
  const selected = topologySelection(topology ? {...topology, nodes} : undefined, scope, selectedResourceId === undefined ? selection : {scope, resourceId:selectedResourceId});
  const image = isRasterImage(topology?.image) ? topology.image : undefined;
  const xs = nodes.map(n => n.x), ys = nodes.map(n => n.y);
  const minX = Math.min(...xs), minY = Math.min(...ys);
  const maxX = Math.max(...xs), maxY = Math.max(...ys);
  const rangeX = maxX - minX || 1, rangeY = maxY - minY || 1;
  const scale = Math.min(530 / rangeX, 240 / rangeY);
  const pos = (id: string) => { const n = nodes.find(n => n.resourceId === id); return n ? image || frame ? {x:n.x,y:n.y} : { x: 315 + (n.x - (minX + maxX)/2) * scale, y: 165 + (n.y - (minY + maxY)/2) * scale } : undefined; };
  // Dense published layouts use their own coordinates. Leave space for the
  // mapped control and a selectable stretch of line on either side of it.
  const radius = frame?.radius ?? pairs.reduce((r, edge) => {
    const a = pos(edge.from), b = pos(edge.to);
    if (!edge.coupler || !a || !b) return r;
    const distance = Math.hypot(a.x - b.x, a.y - b.y);
    return distance ? Math.min(r, distance / 5) : r;
  }, image ? Math.min(image.width,image.height)/22 : 20);
  const view = frame ?? image ?? { width: 630, height: 330 };
  const choose = (id: string) => { if (disabled) return; if (selectedResourceId === undefined) setSelection({scope, resourceId:id}); onSelect?.(id); };
  const qubit = qubits.find(q => q.id === selected.resourceId);
  const identityConfirmed = (id?: string) => qubits.some(q => q.id === id && q.identityStatus === 'confirmed' && !!q.physicalId?.trim());
  const selectedConfirmed = identityConfirmed(selected.resourceId);
  const neighborsConfirmed = selectedConfirmed && selected.neighbors.every(identityConfirmed);
  const neighborIds = neighborsConfirmed ? selected.neighbors : selected.neighbors.map(id => nodes.find(n => n.resourceId === id)?.designId || id);
  return <section className="cd-panel" aria-label="芯片拓扑">
    <header>
      <h3>芯片拓扑</h3>
      {example?.access && <label className="cd-access-toggle">
        <button type="button" className={showAccess ? 'switch on' : 'switch'} role="switch"
          aria-label="显示接入状态" aria-checked={showAccess} onClick={() => setShowAccess(value => !value)}><i/></button>
        显示接入状态
      </label>}
      <label>放大<input aria-label="拓扑放大" type="range" min="1" max="3" step=".25" value={zoom} onChange={e => setZoom(Number(e.target.value))}/></label>
    </header>
    {!nodes.length && !image ? <p className="cd-missing">尚未提供有来源的设计布局与连线。请导入或录入已核对资料；共用读出总线不代表比特之间有耦合。</p> : <>
      <div className={frame ? 'cd-viewport cd-fit' : 'cd-viewport'}>
        <svg viewBox={`0 0 ${view.width} ${view.height}`}
          style={{width:`${zoom * 100}%`, maxWidth:'none', maxHeight:frame ? `calc(var(--cd-fit-height) * ${zoom})` : undefined}}
          role="group" aria-label="可选择的芯片布局">
        {image&&<image href={image.dataUrl} width={image.width} height={image.height}/>}
        {readout && <g className="cd-readout" aria-label="共用读出线">
          <path d={readout.path}/>
          {readout.branches.map(({label, x, y, lineX, lineY}) => <g key={label}>
            <line x1={lineX} y1={lineY} x2={x} y2={y}/>
            {label.startsWith('R') && <g className="cd-resonator">
              <rect x={x-18} y={y-13} width={36} height={26} rx={5}/>
              <text x={x} y={y+4} textAnchor="middle">{label}</text>
            </g>}
          </g>)}
        </g>}
        {(topology?.edges ?? []).map(edge => {
          const a = pos(edge.from), b = pos(edge.to);
          if (!a || !b) return null;
          const pair = pairs.find(p => p.edgeId === edge.id);
          const coupler = pair && couplerLabel(pair);
          const connected = access?.edges.has(edge.id);
          const active = multiple?.targets.pairs.find(p => p.edgeId === edge.id);
          const highlight = multiple ? !!active : selected.edges.some(e => e.id === edge.id);
          const line = { x1: a.x, y1: a.y, x2: b.x, y2: b.y };
          const control = (value: ManualPair) => {
            const choosePair = () => { if (!disabled) multiple?.onPair(value); };
            return { role: 'button', tabIndex: disabled ? -1 : 0, 'aria-disabled': disabled,
              'aria-pressed': !!active && couplerLabel(value) === couplerLabel(active), onClick: choosePair,
              onKeyDown: (event: React.KeyboardEvent) => {
                if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); choosePair(); }
              } };
          };
          const x = (a.x + b.x) / 2, y = (a.y + b.y) / 2;
          const width = (pair?.previewCoupler ? 1.28 : Math.max(2, (coupler?.length ?? 0) * .34 + .6)) * radius;
          const length = Math.hypot(b.x-a.x, b.y-a.y);
          // Leave the marker clear of both line hit areas, including on vertical links.
          const inset = coupler && length ? Math.min(width/2 * length/Math.abs(b.x-a.x),
            radius*.55 * length/Math.abs(b.y-a.y)) : 0;
          const segment = Math.max(0, length / 2 - radius - inset);
          const endpoints = pair && { from: pair.from, to: pair.to, edgeId: pair.edgeId };
          return <g key={edge.id} data-access={connected || undefined}>
            <title>{example ? `${edge.from} ↔ ${edge.to} · 示例耦合器，未映射实测编号` :
              `${edge.kind} · ${edge.confirmation==='confirmed'?'已确认':'待核实'} · ${diagramSourceLabel(edge.source)||'来源未记录'}`}</title>
            {connected && <line {...line} className="cd-access-edge"/>}
            <line {...line} className={`cd-edge ${edge.confirmation === 'confirmed' && edge.source?.trim() ? 'confirmed' : 'pending'} ${highlight?'selected':''}`}/>
            {multiple && endpoints && <g transform={`translate(${a.x} ${a.y}) rotate(${Math.atan2(b.y-a.y,b.x-a.x)*180/Math.PI})`}>
              <rect {...control(endpoints)} className="mw-hit-line" fill="transparent" x={radius} y={-radius*.65} height={radius*1.3}
                width={coupler ? segment : segment*2} aria-label={`选择比特对 ${endpoints.from}、${endpoints.to}`}/>
              {coupler && <rect aria-hidden="true" className="mw-hit-line" fill="transparent" x={length/2 + inset}
                y={-radius*.65} height={radius*1.3} width={segment} onClick={control(endpoints).onClick}/>}
            </g>}
            {pair && coupler && <g {...(multiple ? control(pair) : {})} className="mw-coupler"
              aria-label={`${multiple ? '选择' : ''}耦合器 ${coupler}，连接 ${pair.from}、${pair.to}`}>
              <title>{`${pair.from} — ${coupler} — ${pair.to}${pair.previewCoupler ? ' · 示例，无实测编号' : ''}`}</title>
              <rect x={x-width/2} y={y-radius*.55} width={width} height={radius*1.1} rx={radius*.3}/>
              <text x={x} y={y+radius*.19} style={{fontSize:radius*(example ? .7 : .6)}} textAnchor="middle">{coupler}</text>
            </g>}
          </g>;
        })}
        {nodes.map(n => {
          const id = n.resourceId, p = pos(id)!;
          const active = multiple ? multiple.targets.qubits.includes(id) : id === selected.resourceId;
          const connected = access?.nodes.has(id);
          return <g role="button" aria-label={`选择比特 ${id}`} aria-pressed={active} aria-disabled={disabled}
            data-access={connected || undefined} tabIndex={disabled ? -1 : 0} key={id}
            className={`cd-node ${active?'selected':''} ${!multiple && selected.neighbors.includes(id)?'neighbor':''}`}
            onClick={() => choose(id)} onKeyDown={e => {
              if (e.key==='Enter' || e.key===' ') { e.preventDefault(); choose(id); }
            }}>
            <title>{example ? id + ' · 示例版图' + (connected ? ' · 历史接入' : '') :
              identityConfirmed(id) ? `${n.designId?`设计 ${n.designId} → `:''}实测资源 ${id}` :
                `${n.designId?`设计 ${n.designId} · `:''}草稿编号 ${id} · 实测身份待核实`}</title>
            <circle cx={p.x} cy={p.y} r={radius}/>
            <text x={p.x} y={p.y+radius/5} style={{fontSize:radius*(example ? .72 : .6)}} textAnchor="middle">{id}</text>
          </g>;
        })}
      </svg></div>
      {example ? <p className="cd-note" role="status">{access
        ? <><strong className="cd-access-note">历史接入 · {access.nodes.size} 个比特 / {access.edges.size} 条连线</strong> · 手册示例，非实时状态</>
        : example.topology.source}</p> : <>
        <p className="cd-note">实线：资料已确认；虚线：待核实。图形按已录入坐标排列。</p>
        {(image||topology?.source)&&<><p className="cd-reference-caption">原图：{image?.name||'未上传'} · 来源：{diagramSourceLabel(topology?.source||image?.source)||'未记录'} · 资料日期：{topology?.date||image?.date||'未记录'}</p><DiagramSourceEvidence source={topology?.source||image?.source}/>{topology?.source&&image?.source&&topology.source!==image.source&&<DiagramSourceEvidence source={image.source} label="原图来源证据"/>}</>}
      </>}
      {!nodes.length&&<p className="cd-missing">原图已导入，尚未对应实测资源。请在版图表单中逐点录入。</p>}
      {!multiple && (selected.resourceId ? <div className="cd-details"><strong>{selectedConfirmed?`目标 ${selected.resourceId}`:`草稿编号 ${selected.resourceId} · 实测身份待核实`}</strong><p>设计编号：{nodes.find(n=>n.resourceId===selected.resourceId)?.designId||'未记录'} · {selectedConfirmed?'物理编号':'物理编号（待核实）'}：{qubit?.physicalId?.trim()||'未记录'} · {neighborsConfirmed?'已确认直接耦合比特':'设计图已记录直接耦合编号'}：{neighborIds.join('、')||'邻接资料待核实'}</p><p>T₁ / T₂：暂无测量数据（本配置未关联带时间的测量记录）</p>{selected.edges.map(e=><div key={e.id}><p>{e.from} ↔ {e.to} · {e.kind} · {e.confirmation==='confirmed'?'已确认':'待核实'} · 来源：{diagramSourceLabel(e.source)||'未记录'}</p><DiagramSourceEvidence source={e.source}/></div>)}</div> : <p>点选比特查看编号与已记录连接。</p>)}
    </>}
  </section>;
}
