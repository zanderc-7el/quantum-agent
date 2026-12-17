import { topologyExample } from './topologyExamples.ts';
import type { ExampleId } from './topologyExamples.ts';
import { validCouplerId } from './configurationDiagrams.ts';
import type { TopologyEdge, ChipTopologyData } from './configurationDiagrams.ts';
import { topologyExecutionTarget } from './topologyExecutionTarget.ts';
import type { Configuration, Qubit } from './workspaceGateway.ts';

export type ManualPair = { edgeId: string; from: string; to: string; coupler?: string; previewCoupler?: true };
export type ManualTargets = { qubits: string[]; pairs: ManualPair[] };
export type ManualSelection = ManualTargets & { chipVersionId: string; deploymentVersionId: string; previewId?: ExampleId };
export const emptySelection = (): ManualSelection => ({ chipVersionId: '', deploymentVersionId: '', qubits: [], pairs: [] });

export function readSelection(project?: string, fallback = emptySelection()): ManualSelection {
  if (project) try {
    const data = JSON.parse(sessionStorage.getItem('qcal.manualTargets.v1:' + project) ?? 'null');
    const id = (s: unknown) => typeof s === 'string' && !!s.trim();
    if (typeof data?.chipVersionId === 'string' && typeof data.deploymentVersionId === 'string'
      && (data.previewId === undefined || (topologyExample(data.previewId) && !data.chipVersionId && !data.deploymentVersionId))
      && Array.isArray(data.qubits) && data.qubits.every(id)
      && Array.isArray(data.pairs) && data.pairs.every((p: ManualPair) =>
        id(p?.edgeId) && id(p.from) && id(p.to) && (p.coupler === undefined || (!data.previewId && id(p.coupler)))
          && (p.previewCoupler === undefined || (data.previewId && p.previewCoupler === true)))) return data;
  } catch { /* Private mode or an unreadable previous session. */ }
  return fallback;
}

export function rememberSelection(project: string | undefined, value: ManualSelection) {
  if (project) try {
    sessionStorage.setItem('qcal.manualTargets.v1:' + project, JSON.stringify(value));
  } catch { /* Keep using the mounted workbench state. */ }
}

// A line selects a connected pair. Only its separately registered control can
// select a coupler. A design ID, edge ID or geometric adjacency is never a route.
export function selectablePairs(topology?: ChipTopologyData, qubits: Qubit[] = []): ManualPair[] {
  const edges = topology?.edges ?? [];
  const edgeIds = new Map<string, number>();
  const couplers = new Map<string, number>();
  for (const {id, couplerId} of edges) {
    edgeIds.set(id, (edgeIds.get(id) ?? 0) + 1);
    if (couplerId) couplers.set(couplerId, (couplers.get(couplerId) ?? 0) + 1);
  }
  const confirmed = (id: string) => !!topologyExecutionTarget(topology, qubits, id).resourceId;
  const mapped = (edge: TopologyEdge) => {
    const id = edge.couplerId;
    return validCouplerId(id) && !qubits.some(q => q.id === id)
      && couplers.get(id) === 1 ? id : undefined;
  };
  return edges.filter(edge => edge.kind === 'coupling' && edge.confirmation === 'confirmed' && edge.source?.trim()
    && edge.id && edgeIds.get(edge.id) === 1
    && edge.from !== edge.to && confirmed(edge.from) && confirmed(edge.to))
    .map(edge => ({ edgeId: edge.id, from: edge.from, to: edge.to, coupler: mapped(edge) }));
}

export const couplerLabel = (pair: ManualPair) => pair.previewCoupler ? 'C' : pair.coupler;
export const pairLabel = (pair: ManualPair) => [pair.from, couplerLabel(pair), pair.to].filter(Boolean).join(' — ');

export function expandSelection(selection: ManualTargets): ManualTargets {
  return { qubits: [...new Set([...selection.qubits, ...selection.pairs.flatMap(p => [p.from, p.to])])], pairs: selection.pairs };
}

// Keep explicit individual selections separate from endpoints contributed by
// groups so removing one group cannot erase another group's shared endpoint.
export function togglePair(selection: ManualSelection, pair: ManualPair): ManualSelection {
  const previous = selection.pairs.find(p => p.edgeId === pair.edgeId);
  const pairs = selection.pairs.filter(p => p.edgeId !== pair.edgeId);
  if (!previous || previous.coupler !== pair.coupler || previous.previewCoupler !== pair.previewCoupler) pairs.push(pair);
  return { ...selection, pairs };
}

export function toggleQubit(selection: ManualSelection, id: string): ManualSelection {
  const all = expandSelection(selection).qubits;
  if (!all.includes(id)) return { ...selection, qubits: [...selection.qubits, id] };
  const pairs = selection.pairs.filter(pair => pair.from !== id && pair.to !== id);
  const remaining = expandSelection({ qubits: [], pairs }).qubits;
  const qubits = all.filter(q => q !== id && (selection.qubits.includes(q) || !remaining.includes(q)));
  return { ...selection, pairs, qubits };
}

export function selectionIssue(targets: ManualTargets, confirmed: (id: string) => boolean, available: ManualPair[]) {
  const missing = targets.qubits.filter(id => !confirmed(id));
  if (missing.length) return '请核实比特身份或重新选择 · ' + missing.join('、');
  const stale = targets.pairs.find(pair => !available.some(edge => pair.edgeId === edge.edgeId
    && pair.from === edge.from && pair.to === edge.to && (!pair.coupler || pair.coupler === edge.coupler)
    && (!pair.previewCoupler || edge.previewCoupler)));
  if (stale) return pairLabel(stale) + ' 的连接或耦合器映射已失效，请重新选择。';
}

type Version = NonNullable<Configuration['versions']>[number];

// Preflight all targets before the first POST. The controller still resolves
// the complete immutable binding and parameter bounds for every request.
export function manualBindingIssue(ids: string[], chip?: Version, wiring?: Version) {
  if (!chip) return;
  const incomplete = ids.filter(id => chip.qubits?.some(q => q.id === id && q.ready === false));
  if (incomplete.length) return '请先补全芯片配置 · ' + incomplete.join('、');
  if (!wiring) return '请通过「更改对象」补选接线版本';
  if (wiring.wiringConfirmed === false) return '当前接线尚未确认，请更换已核对的版本';
  const missing = ids.filter(id => wiring.routes ? !Object.hasOwn(wiring.routes, id) || !wiring.routes[id] : wiring.wiringConfirmed === true);
  if (missing.length) return '当前接线缺少比特映射 · ' + missing.join('、');
}
