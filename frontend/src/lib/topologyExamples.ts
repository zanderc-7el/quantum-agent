import type { ChipTopologyData, TopologyEdge } from './configurationDiagrams.ts';
import type { ManualPair } from './manualTargetSession.ts';

// Historical design coordinates are deliberately separate from the chip catalog.
// These examples supply neither physical identities nor executable routes.
export type ExampleId = 'example:grid36' | 'example:readout13';
type Branch = { label: string; x: number; y: number; lineX: number; lineY: number };
export interface TopologyExample {
  id: ExampleId;
  name: string;
  topology: ChipTopologyData;
  frame: { width: number; height: number; radius: number };
  access?: { nodes: ReadonlySet<string>; edges: ReadonlySet<string> };
  readout?: { path: string; branches: Branch[] };
}

const q = (i: number) => 'Q' + String(i).padStart(2, '0');
const edgeId = (a: number, b: number) => q(Math.min(a, b)) + '/' + q(Math.max(a, b));
function grid36(): TopologyExample {
  const source = '《超导量子计算机单双比特校准手册》V1 · 范围首图';
  const nodes = Array.from({ length: 36 }, (_, i) => ({
    resourceId: q(i), x: 40 + 96 * (i % 6), y: 25 + 72 * Math.floor(i / 6),
  }));
  const edges: TopologyEdge[] = [];
  function connect(from: number, to: number) {
    edges.push({ id: edgeId(from, to), from: q(from), to: q(to), kind: 'coupling', confirmation: 'confirmed', source });
  }
  for (let i = 0; i < nodes.length; i++) {
    if (i % 6 < 5) connect(i, i + 1);
    if (i < 30) connect(i, i + 6);
  }
  // The source highlights a chain without implying a signal direction.
  const chain = [31, 30, 24, 18, 19, 13, 7, 1, 2, 3, 4, 10, 16, 17, 23, 29, 28, 27, 26, 25];
  return {
    id: 'example:grid36', name: '36 比特 · 60 耦合器', topology: { nodes, edges, source },
    frame: { width: 560, height: 410, radius: 17 },
    access: { nodes: new Set(chain.map(q)), edges: new Set(chain.slice(1).map((n, i) => edgeId(n, chain[i]))) },
  };
}

function readout13(): TopologyExample {
  // Page 2 of the #8 chip presentation. R branches share the readout feedline
  // with the Q branches. Neither the bus nor its branches are coupling edges.
  const branches: Branch[] = [];
  function row(labels: string[], xs: number[], y: number, lineY: number) {
    labels.forEach((label, i) => branches.push({ label, x: xs[i], y, lineX: xs[i], lineY }));
  }
  row(['Q2', 'Q4', 'Q6', 'Q8', 'R1'], [138, 233, 328, 423, 524], 28, 76);
  row(['Q1', 'Q3', 'Q5', 'Q7', 'Q9'], [93, 187, 281, 376, 470], 124, 76);
  row(['Q11', 'Q13', 'R5'], [180, 315, 463], 206, 254);
  row(['Q10', 'Q12', 'R4', 'R6'], [113, 248, 382, 544], 302, 254);
  branches.push({ label: 'R3', x: 547, y: 139, lineX: 600, lineY: 139 },
    { label: 'R2', x: 547, y: 199, lineX: 600, lineY: 199 });
  const nodes = branches.filter(item => item.label.startsWith('Q'))
    .map(({ label, x, y }) => ({ resourceId: label, x, y }))
    .sort((a, b) => Number(a.resourceId.slice(1)) - Number(b.resourceId.slice(1)));
  return {
    id: 'example:readout13', name: '13 比特 · 共用读出线',
    topology: { nodes, edges: [], source: '八号机芯片说明 · TGQ-CD1QV2.03 · 2026-11-14 第 2 页' },
    frame: { width: 630, height: 330, radius: 20 },
    readout: { path: 'M24 76 H600 V254 H24', branches },
  };
}

export const topologyExamples = [grid36(), readout13()];
export const topologyExample = (id?: string) => topologyExamples.find(item => item.id === id);

export function examplePairs(example: TopologyExample): ManualPair[] {
  return example.topology.edges.map(({ id, from, to }) => ({ edgeId: id, from, to, previewCoupler: true }));
}
