import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent } from 'react';
import { Focus, Layers3, Minus, Plus } from 'lucide-react';
import type { Configuration } from '../lib/workspaceGateway';
import type { TopologyEdge, TopologyNode } from '../lib/configurationDiagrams';
import {
  layers,
  neighbors,
  parameterMap,
  placeNodes,
  type Mode,
  type Layer,
  type Coupler,
} from '../lib/topologyTesting';

interface Props {
  chip: Configuration;
  nodes: TopologyNode[];
  edges: TopologyEdge[];
  xeb: Map<string, number>;
  layer: Layer;
  onLayer: (layer: Layer) => void;
  mode: Mode;
  ids: string[];
  busy: Set<string>;
  onSite: (id: string) => void;
  onLink: (edge: TopologyEdge) => void;
  locked: boolean;
  compact?: boolean;
  field?: 'qubit' | 'coupler';
  devices?: Map<string, Coupler>;
  idlePoints?: Map<string, number>;
}

const ramp = ['#4554be', '#367fd0', '#1ca7c3', '#36c9b1', '#9de4b5'];
function color(ratio: number) {
  const scaled = Math.min(1, Math.max(0, ratio)) * (ramp.length - 1);
  const i = Math.min(Math.floor(scaled), ramp.length - 2);
  return 'color-mix(in srgb, ' + ramp[i] + ' ' + (1 - (scaled - i)) * 100 + '%, ' + ramp[i + 1] + ')';
}
function activate(event: KeyboardEvent<SVGGElement>, select: () => void) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    if (!event.repeat) select();
  }
}

export default function CouplingMap({
  chip,
  nodes,
  edges,
  xeb,
  layer,
  onLayer,
  mode,
  ids,
  busy,
  onSite,
  onLink,
  locked,
  compact,
  field,
  devices,
  idlePoints,
}: Props) {
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const [frame, setFrame] = useState({ width: 780, height: 540 });
  const [zoom, setZoom] = useState(1);
  const [hover, setHover] = useState<string>();
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) setFrame({ width, height });
    });
    observer.observe(viewport.current!);
    return () => observer.disconnect();
  }, []);
  useLayoutEffect(() => {
    const el = viewport.current!;
    el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2;
    el.scrollTop = (el.scrollHeight - el.clientHeight) / 2;
  }, [zoom, frame]);
  function pan(event: PointerEvent<HTMLDivElement>) {
    if (zoom === 1 || event.pointerType !== 'mouse' || (event.target as Element).closest('[role=button]')) return;
    const el = event.currentTarget;
    el.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX + el.scrollLeft, y: event.clientY + el.scrollTop };
  }
  const { width, height } = frame;
  const couplersOnly = field === 'coupler';
  const withDevices = !!devices?.size;
  const { positions, radius } = placeNodes(nodes, width, height, withDevices);
  const pair = layer === 'xeb';
  const r = pair && radius > 22 ? Math.max(22, radius * 0.82) : radius;
  const values = pair ? xeb : parameterMap(chip, layer);
  const meta = layers[layer];
  const min = Math.min(...values.values()),
    max = Math.max(...values.values());
  const ratio = (n: number) => (max === min ? 0.5 : (n - min) / (max - min));
  const label = (v: number) => v.toFixed(meta.digits);
  const candidates = mode === 'two' && ids.length === 1 ? neighbors(edges, ids[0]) : null;
  const hoveredEdge = edges.find(e => e.id === hover);
  const hoveredDevice = hoveredEdge && devices?.get(hoveredEdge.id);
  const idle = hoveredEdge && idlePoints?.get(hoveredEdge.id);
  const hoveredNode = chip.qubits?.find(q => q.id === hover);
  const hint =
    mode === 'two'
      ? ids.length === 0
        ? withDevices
          ? '点连线或耦合器，或依次点两个相邻比特'
          : '点一条耦合线，或依次点两个相邻比特'
        : ids.length === 1
          ? '请选择与 ' + ids[0] + ' 直连的高亮比特'
          : '已选择直连比特对，点击其他连线可更换'
      : mode === 'single'
        ? '点击一个比特进行单项测试或标定'
        : '点击多个比特，分别执行单比特标定';
  const hoverValue = hoveredEdge ? xeb.get(hoveredEdge.id) : undefined;
  const params = hoveredNode?.parameters;
  return (
    <section className={'qt-map' + (withDevices ? ' qt-dual' : '')} aria-label="芯片耦合图">
      <header className="qt-map-bar">
        <div className="qt-map-title">
          <h2>{chip.name.split(' · ')[0]}</h2>
          <span>{nodes.length} 比特</span>
          <i />
          <span>{edges.length} 条连接</span>
        </div>
        <div className="qt-layer">
          <Layers3 size={15} />
          <select aria-label="拓扑指标" value={layer} onChange={e => onLayer(e.target.value as Layer)}>
            {Object.entries(layers)
              .filter(([key]) => !compact || key !== 'xeb')
              .map(([key, m]) => (
                <option key={key} value={key}>
                  {m.label}
                  {m.unit && ' (' + m.unit + ')'}
                </option>
              ))}
          </select>
        </div>
      </header>
      <div className="qt-plot">
        <div
          ref={viewport}
          className={'qt-viewport' + (zoom > 1 ? ' zoomed' : '')}
          onPointerDown={pan}
          onLostPointerCapture={() => {
            drag.current = null;
          }}
          onPointerMove={event => {
            if (!drag.current) return;
            event.currentTarget.scrollLeft = drag.current.x - event.clientX;
            event.currentTarget.scrollTop = drag.current.y - event.clientY;
          }}
        >
          <svg
            viewBox={'0 0 ' + width + ' ' + height}
            style={{ width: width * zoom, height: height * zoom }}
            role="group"
            aria-label="等距菱形耦合示意图"
          >
            {edges.map(e => {
              const a = positions.get(e.from)!,
                b = positions.get(e.to)!;
              const device = devices?.get(e.id);
              const selected = mode === 'two' && ids.includes(e.from) && ids.includes(e.to);
              const related = candidates && (ids.includes(e.from) || ids.includes(e.to));
              const hot = e.id === hover;
              const value = xeb.get(e.id);
              const enabled = mode === 'two' && !locked && (!couplersOnly || !!device);
              const pick = () => {
                if (enabled) onLink(e);
              };
              const length = Math.hypot(b.x - a.x, b.y - a.y);
              // Labels and their entire line share one hit target.
              const tag = Math.min(34, Math.max(22, (length - r * 2 - 10) * zoom * 0.86));
              const inset = Math.min(0.48, r / length);
              const dx = (b.x - a.x) * inset,
                dy = (b.y - a.y) * inset;
              const line = { x1: a.x + dx, y1: a.y + dy, x2: b.x - dx, y2: b.y - dy };
              const hitWidth = Math.min(26, Math.max(20, r * 1.15));
              const angle = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
              const measured = pair && value !== undefined;
              const showLabel = measured && (length - 2 * r - 12) * zoom >= (device ? 66 : 55);
              const stroke = measured
                ? color(ratio(value))
                : selected
                  ? 'var(--qt-select)'
                  : hot && enabled
                    ? 'var(--qt-hover)'
                    : related
                      ? 'var(--cyan)'
                      : 'var(--qt-wire)';
              return (
                <g
                  key={e.id}
                  className={'qt-wire' + (enabled ? ' interactive' : '')}
                  role={enabled ? 'button' : undefined}
                  tabIndex={enabled ? 0 : undefined}
                  aria-label={couplersOnly && device ? '耦合器 ' + device.id + ' · ' + e.from + ' — ' + e.to : '耦合线 ' + e.from + ' — ' + e.to}
                  aria-description={device && '耦合器 ' + device.id}
                  aria-pressed={enabled ? selected : undefined}
                  onClick={pick}
                  onKeyDown={event => activate(event, pick)}
                  onMouseEnter={() => setHover(e.id)}
                  onMouseLeave={() => setHover(undefined)}
                  onFocus={() => setHover(e.id)}
                  onBlur={() => setHover(undefined)}
                >
                  {/* Axis-aligned SVG lines alone have zero-width or zero-height layout boxes. */}
                  {enabled && (
                    <rect
                      transform={`translate(${line.x1} ${line.y1}) rotate(${angle})`}
                      y={-hitWidth / 2}
                      width={length * (1 - 2 * inset)}
                      height={hitWidth}
                      fill="transparent"
                    />
                  )}
                  {measured && (selected || hot) && (
                    <line {...line} stroke={selected ? 'var(--qt-select)' : 'var(--qt-hover)'} strokeWidth={13} />
                  )}
                  <line
                    {...line}
                    stroke={stroke}
                    strokeWidth={measured ? 9 : selected || (hot && enabled) ? 6 : related ? 4.5 : 3}
                    strokeDasharray={pair && !measured && !selected && !hot ? '5 5' : undefined}
                    opacity={candidates && !related && !hot ? 0.32 : 1}
                  />
                  {(device || showLabel) && (
                    <g
                      className={device ? 'qt-coupler' : undefined}
                      opacity={candidates && !related && !hot ? 0.46 : 1}
                      transform={
                        'translate(' + (a.x + b.x) / 2 + ' ' + (a.y + b.y) / 2 + ') scale(' + 1 / zoom + ')'
                      }
                    >
                      <rect
                        x={showLabel ? -24 : -tag / 2}
                        y={showLabel && device ? -16 : -tag * 0.28}
                        width={showLabel ? 48 : tag}
                        height={showLabel && device ? 32 : tag * 0.56}
                        rx="4"
                        fill={selected ? 'var(--qt-select)' : hot ? 'var(--qt-hover)' : 'var(--panel)'}
                        stroke={
                          selected
                            ? 'var(--qt-select)'
                            : hot
                              ? 'var(--qt-hover)'
                              : measured
                                ? stroke
                                : 'var(--qt-wire)'
                        }
                        strokeWidth={measured || related || selected || hot ? 1.8 : 1.2}
                      />
                      {device && (
                        <text
                          textAnchor="middle"
                          y={showLabel ? -2 : 3.5}
                          fontSize={Math.max(9, tag * 0.32)}
                          fontWeight="600"
                          fill={selected ? 'var(--qt-select-ink)' : hot ? 'var(--qt-paper)' : 'var(--qt-accent)'}
                        >
                          {device.id}
                        </text>
                      )}
                      {showLabel && (
                        <text
                          textAnchor="middle"
                          y={device ? 11 : 3.4}
                          fontSize="10"
                          fill={selected ? 'var(--qt-select-ink)' : hot ? 'var(--qt-paper)' : 'var(--text)'}
                        >
                          {label(value)}
                        </text>
                      )}
                    </g>
                  )}
                </g>
              );
            })}
            {nodes.map(({ resourceId: id }) => {
              const point = positions.get(id)!;
              const index = ids.indexOf(id);
              const selected = index >= 0;
              const neighbor = candidates?.includes(id);
              const focused = hover === id || hoveredEdge?.from === id || hoveredEdge?.to === id;
              const dim = candidates && !selected && !neighbor && !focused;
              const value = pair ? undefined : values.get(id);
              const t = value === undefined ? undefined : ratio(value);
              const fill = t === undefined ? 'var(--qt-plain)' : color(t);
              const ink = t === undefined ? 'var(--text)' : t < 0.34 ? '#fff' : '#071b2f';
              const shortLabel = withDevices && (layer === 't1_us' || layer === 't2_us');
              const hasValue = value !== undefined && r * zoom >= (shortLabel ? 18 : 21);
              const pick = () => {
                if (!locked && !couplersOnly) onSite(id);
              };
              const ring = selected ? 'var(--qt-select)' : focused ? 'var(--qt-hover)' : 'var(--cyan)';
              return (
                <g
                  key={id}
                  transform={'translate(' + point.x + ' ' + point.y + ')'}
                  role="button"
                  tabIndex={couplersOnly ? -1 : 0}
                  aria-pressed={selected}
                  aria-label={id}
                  aria-disabled={locked || !!couplersOnly}
                  className="qt-site"
                  onMouseEnter={() => setHover(id)}
                  onMouseLeave={() => setHover(undefined)}
                  onFocus={() => setHover(id)}
                  onBlur={() => setHover(undefined)}
                  onClick={pick}
                  onKeyDown={event => activate(event, pick)}
                >
                  <circle r={r + 2.5} fill="var(--qt-paper)" />
                  {(focused || selected || neighbor) && (
                    <circle r={r + 4} fill="none" stroke={ring} strokeWidth={selected ? 3 : focused ? 2 : 1.3} />
                  )}
                  <circle
                    r={r}
                    fill={fill}
                    opacity={dim ? 0.28 : 1}
                    stroke={pair ? 'var(--qt-wire)' : '#ffffff44'}
                    strokeWidth="1"
                  />
                  <text
                    textAnchor="middle"
                    fill={dim ? 'var(--qt-soft)' : ink}
                    fontSize={Math.max(9, Math.min(15, r * 0.66))}
                    fontWeight="650"
                    y={hasValue ? -1 : r * 0.19}
                  >
                    {id}
                  </text>
                  {hasValue && (
                    <text
                      textAnchor="middle"
                      fill={dim ? 'var(--qt-soft)' : ink}
                      fontSize={Math.min(12, r * 0.46)}
                      y={r * 0.51}
                    >
                      {label(value)}
                    </text>
                  )}
                  {selected && mode === 'two' && (
                    <g
                      transform={
                        withDevices
                          ? 'translate(0 ' + -r + ') scale(.82)'
                          : 'translate(' + r * 0.81 + ' ' + -r * 0.81 + ')'
                      }
                    >
                      <circle r={9} fill="var(--qt-select)" stroke="var(--qt-paper)" strokeWidth={1.4} />
                      <text textAnchor="middle" fontSize="11" fontWeight="700" fill="var(--qt-select-ink)" y="4">
                        {index ? 'B' : 'A'}
                      </text>
                    </g>
                  )}
                  {busy.has(id) && (
                    <circle
                      cx={-r * 0.77}
                      cy={-r * 0.77}
                      r="5.5"
                      fill="var(--qt-busy)"
                      stroke="var(--qt-paper)"
                      strokeWidth="2"
                    />
                  )}
                </g>
              );
            })}
          </svg>
        </div>
        <div className="qt-zoom">
          <button type="button" aria-label="缩小" disabled={zoom <= 1} onClick={() => setZoom(zoom - 0.25)}>
            <Minus size={15} />
          </button>
          <button type="button" aria-label="适应画布" onClick={() => setZoom(1)}>
            {zoom > 1 ? Math.round(zoom * 100) + '%' : <Focus size={15} />}
          </button>
          <button type="button" aria-label="放大" disabled={zoom >= 2.5} onClick={() => setZoom(zoom + 0.25)}>
            <Plus size={15} />
          </button>
        </div>
      </div>
      <div className="qt-legend">
        <span>{pair ? '最近完成的 XEB' : meta.unit}</span>
        {values.size > 0 && (
          <div className="qt-scale">
            <span>{label(min)}</span>
            <i
              style={{
                background: min === max ? color(0.5) : 'linear-gradient(90deg, ' + ramp.join(', ') + ')',
              }}
            />
            {max !== min && <span>{label(max)}</span>}
          </div>
        )}
        {pair && (
          <span>
            <i className="qt-unmeasured" />
            未测 {edges.length - values.size}
          </span>
        )}
        {withDevices && (
          <span>
            <i className="qt-device-key">C</i>虚拟耦合器
          </span>
        )}
        <span>
          <i className="qt-ring" />
          已选
        </span>
        {busy.size > 0 && (
          <span>
            <i className="qt-dot" />
            占用
          </span>
        )}
      </div>
      <div className="qt-info" aria-live="polite">
        {hoveredNode && params ? (
          <>
            <b>{hoveredNode.id}</b>
            <span>T₁ {String(params.t1_us ?? '—')} μs</span>
            <span>T₂ {String(params.t2_us ?? '—')} μs</span>
            <span>{typeof params.drive_hz === 'number' ? (params.drive_hz / 1e9).toFixed(3) + ' GHz' : ''}</span>
            <span>{neighbors(edges, hoveredNode.id).length} 条耦合</span>
            {busy.has(hoveredNode.id) && <b>占用中</b>}
          </>
        ) : hoveredEdge ? (
          <>
            <b>
              {hoveredEdge.from} — {hoveredEdge.to}
            </b>
            <span>
              {hoveredDevice
                ? hoveredDevice.id + ' · ' + hoveredDevice.controlLine
                : withDevices
                  ? '无独立耦合器映射'
                  : '直连耦合'}
            </span>
            {hoveredDevice && idle !== undefined && <span>闲置点 {idle.toFixed(4)} Φ₀</span>}
            {!compact && (
              <span>{hoverValue === undefined ? '暂无 XEB 结果' : 'XEB 衰减系数 ' + hoverValue.toFixed(4)}</span>
            )}
          </>
        ) : (
          <>
            <Focus size={15} className="qt-cursor" />
            {couplersOnly ? '点击带 C 编号的连线，填入耦合器编号' : field === 'qubit' ? '点击比特，填入比特编号' : hint}
          </>
        )}
      </div>
    </section>
  );
}
