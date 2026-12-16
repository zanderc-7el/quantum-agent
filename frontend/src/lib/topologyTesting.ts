import type { SimulationCoupler, Workflow } from '../types.ts';
import type { Configuration } from './workspaceGateway.ts';
import type { TopologyEdge, TopologyNode } from './configurationDiagrams.ts';
import { topologyExecutionTarget } from './topologyExecutionTarget.ts';

export const modes = { single: '单比特', two: '双比特', batch: '批量' } as const;
export type Mode = keyof typeof modes;
export const protocols = {
  two: [
    { id: 'cz_full', label: 'CZ 全流程', description: '16 项单比特标定 + 7 项联合测试' },
    { id: 'tq_xeb', label: '双比特 XEB', description: '单项模拟 · 交叉熵基准测试' },
    { id: 'tq_cz_chevron', label: 'CZ Chevron', description: '单项模拟 · 测量首个返回周期' },
    { id: 'tq_exchange_off', label: '耦合器闲置点扫描', description: '扫描虚拟偏置，找出两端交换强度最低的点' },
  ],
  single: [
    { id: 'single_full', label: '单比特标定', description: '8 项测试 · 从读出腔扫频到随机基准测试' },
    { id: 'sq_t1', label: '弛豫时间 T₁', description: '单项模拟 · 测量能量弛豫时间' },
    { id: 'sq_rabi_amplitude', label: 'Rabi 定幅', description: '单项模拟 · 扫描驱动幅度' },
  ],
  batch: [{ id: 'batch_full', label: '批量单比特标定', description: '每个比特独立运行 8 项测试，按顺序执行' }],
} as const;
export type Protocol = (typeof protocols)[Mode][number]['id'];
export const manualPairTests = protocols.two.filter(p => p.id !== 'cz_full');
export type ManualPairTest = (typeof manualPairTests)[number]['id'];
export type TopologyRequest = {
  operationId: string;
  start?: boolean;
  manual?: true;
  name?: string;
  protocol: Protocol;
  resourceIds: string[];
  edgeId?: string;
  couplerId?: string;
  chipVersionId: string;
  deploymentVersionId: string;
};
export type Receipt = { workflowIds: string[]; campaignId: string | null };
export const pairKey = (ids: readonly string[]) => JSON.stringify([...ids].sort());

export function publishedMap(chip: Configuration, wiring: Configuration) {
  const layout = chip.topology;
  const nodes = (layout?.nodes ?? []).filter(
    ({ resourceId }) =>
      topologyExecutionTarget(layout, chip.qubits ?? [], resourceId).resourceId && wiring.routes?.[resourceId],
  );
  const ids = new Set(nodes.map(node => node.resourceId));
  const edges = (layout?.edges ?? []).filter(
    e =>
      e.kind === 'coupling' &&
      e.confirmation === 'confirmed' &&
      e.source?.trim() &&
      e.from !== e.to &&
      ids.has(e.from) &&
      ids.has(e.to) &&
      e.id &&
      layout?.edges.filter(other => other.id === e.id).length === 1,
  );
  return { nodes, edges };
}

export function neighbors(edges: readonly TopologyEdge[], id: string) {
  return edges.flatMap(e => (e.from === id ? [e.to] : e.to === id ? [e.from] : []));
}

export function linkFor(edges: readonly TopologyEdge[], ids: readonly string[]) {
  return ids.length === 2
    ? edges.find(e => (e.from === ids[0] && e.to === ids[1]) || (e.from === ids[1] && e.to === ids[0]))
    : undefined;
}

export type Coupler = SimulationCoupler & { edge: TopologyEdge };

// Resolve against the filtered graph. Do not guess a device from geometry or
// choose the first route when a chip has more than one path between endpoints.
export function resolveCouplers(edges: TopologyEdge[], devices: SimulationCoupler[] = []) {
  const result = new Map<string, Coupler>();
  for (const device of devices) {
    const edge = edges.find(e => e.id === device.edgeId);
    if (!edge || !device.id || !device.controlLine?.trim()) continue;
    if (devices.filter(c => c.id === device.id || c.edgeId === device.edgeId).length !== 1) continue;
    if (edges.filter(e => pairKey([e.from, e.to]) === pairKey([edge.from, edge.to])).length !== 1) continue;
    result.set(edge.id, { ...device, edge });
  }
  return result;
}

export function matchesCoupler(wf: Workflow, coupler: Coupler | undefined) {
  const saved = wf.topologyRun;
  return (
    !!coupler &&
    saved?.edgeId === coupler.edgeId &&
    saved.couplerId === coupler.id &&
    saved.couplerLine === coupler.controlLine &&
    pairKey(wf.resourceIds ?? []) === pairKey([coupler.edge.from, coupler.edge.to])
  );
}

// Older simulated tasks only carry resource IDs. Never silently substitute a
// different connection for a task that also recorded its topology binding.
export function canLocateTopology(
  wf: Workflow,
  chip: Configuration,
  wiring: Configuration,
  couplers?: SimulationCoupler[],
) {
  const saved = wf.topologyRun;
  if (saved && (saved.chipVersionId !== chip.id || saved.deploymentVersionId !== wiring.id)) return false;
  const { nodes, edges } = publishedMap(chip, wiring);
  const ids = wf.resourceIds ?? [];
  if (wf.experiment !== 'two') return ids.length === 1 && nodes.some(node => node.resourceId === ids[0]);
  const link = linkFor(edges, ids);
  if (!link || (saved && link.id !== saved.edgeId)) return false;
  if (!saved) return true;
  if (!protocols.two.some(p => p.id === saved.protocol)) return false;
  if (!saved.couplerId) return !saved.couplerLine && saved.protocol !== 'tq_exchange_off';
  return matchesCoupler(wf, resolveCouplers(edges, couplers).get(link.id));
}

export function selectTarget(mode: Mode, selected: string[], id: string, edges: readonly TopologyEdge[]) {
  if (selected.includes(id)) return { ids: selected.filter(value => value !== id) };
  if (mode === 'single' || (mode === 'two' && selected.length === 2)) return { ids: [id] };
  if (mode === 'two' && selected.length === 1 && !linkFor(edges, [selected[0], id])) {
    const others = neighbors(edges, id);
    const shared = neighbors(edges, selected[0]).filter(q => others.includes(q));
    return {
      ids: selected,
      warning:
        selected[0] +
        ' 与 ' +
        id +
        ' 没有直连耦合。' +
        (shared.length ? '两者都与 ' + shared.join('、') + ' 相连，请改选一对。' : '请选择高亮的相邻比特。'),
    };
  }
  return { ids: [...selected, id] };
}

export function reading(workflow: Workflow | undefined, procedure: string, name: string) {
  const value = workflow?.nodes.find(n => n.procedureId === procedure)?.result?.metrics?.[name];
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined;
}

// A later Chevron-only run must not erase an earlier XEB measurement.
export function lastXeb(workflows: Workflow[], edges: TopologyEdge[]) {
  const values = new Map<string, number>();
  for (const wf of workflows) {
    if (wf.status !== 'completed' || wf.experiment !== 'two') continue;
    const edge = linkFor(edges, wf.resourceIds ?? []);
    if (!edge || values.has(edge.id)) continue;
    const value = reading(wf, 'tq_xeb', '衰减系数');
    if (value !== undefined) values.set(edge.id, value);
  }
  return values;
}

export const layers = {
  t1_us: { label: 'T₁ 弛豫时间', unit: 'μs', digits: 0, divisor: 1 },
  t2_us: { label: 'T₂ 退相干时间', unit: 'μs', digits: 0, divisor: 1 },
  drive_hz: { label: '驱动频率', unit: 'GHz', digits: 3, divisor: 1e9 },
  assignment_pct: { label: '读出正确率', unit: '%', digits: 1, divisor: 1 },
  xeb: { label: '双比特 XEB 衰减系数', unit: '', digits: 4, divisor: 1 },
} as const;
export type Layer = keyof typeof layers;

export function parameterMap(chip: Configuration, layer: Layer) {
  const values = new Map<string, number>();
  for (const qubit of chip.qubits ?? []) {
    const n = qubit.parameters?.[layer];
    if (typeof n === 'number' && Number.isFinite(n)) values.set(qubit.id, n / layers[layer].divisor);
  }
  return values;
}

// Normalize the two chip axes so adjacent sites are equally spaced in the diamond.
function pitch(values: number[]) {
  const sorted = [...new Set(values)].sort((a, b) => a - b);
  return sorted.length < 2 ? 1 : Math.min(...sorted.slice(1).map((value, i) => value - sorted[i]));
}
export function placeNodes(nodes: TopologyNode[], width: number, height: number, fitLabels = false) {
  const dx = pitch(nodes.map(n => n.x)),
    dy = pitch(nodes.map(n => n.y));
  // Vary the angle of the schematic to fit the viewport.
  const margin = Math.min(52, width * (fitLabels ? 0.078 : 0.093), height * 0.11);
  const slope = fitLabels ? Math.max(0.52, Math.min(1, (height - 2 * margin) / (width - 2 * margin))) : 0.68;
  const points = nodes.map(({ resourceId: id, x, y }) => ({
    id, x: x / dx - y / dy, y: (x / dx + y / dy) * slope,
  }));
  const xs = points.map(p => p.x),
    ys = points.map(p => p.y);
  const left = Math.min(...xs),
    top = Math.min(...ys);
  const w = Math.max(...xs) - left || 0,
    h = Math.max(...ys) - top || 0;
  const scale = Math.min((width - 2 * margin) / (w || 1), (height - 2 * margin) / (h || 1));
  const positions = new Map(
    points.map(p => [
      p.id,
      {
        x: (p.x - left - w / 2) * scale + width / 2,
        y: (p.y - top - h / 2) * scale + height / 2,
      },
    ]),
  );
  const spacing = scale * Math.hypot(1, slope);
  return { positions, radius: Math.min(32, margin * 0.66, spacing * (fitLabels ? 0.235 : 0.294)) };
}
