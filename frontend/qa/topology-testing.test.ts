import test from 'node:test';
import assert from 'node:assert/strict';
import {
  canLocateTopology,
  lastXeb,
  linkFor,
  matchesCoupler,
  neighbors,
  parameterMap,
  placeNodes,
  publishedMap,
  resolveCouplers,
  selectTarget,
} from '../src/lib/topologyTesting.ts';
import { workspaceHash, workspaceRoute } from '../src/lib/resultComparisonRoute.ts';
import { createRemoteGateway } from '../src/lib/remoteGateway.ts';
import type { Workflow } from '../src/types.ts';

const qubits = ['Q11', 'Q12', 'Q13', 'Q16'].map(id => ({
  id,
  label: id,
  physicalId: 'SIM-' + id,
  identityStatus: 'confirmed',
  parameters: { drive_hz: 4.977e9, t1_us: 45 },
}));
const nodes = qubits.map(({ id }, index) => ({ resourceId: id, x: (index % 3) * 1.45, y: Math.floor(index / 3) }));
const edges = [
  ['Q11', 'Q12'],
  ['Q12', 'Q13'],
  ['Q11', 'Q16'],
].map(([from, to]) => ({
  id: from + '-' + to,
  from,
  to,
  kind: 'coupling',
  confirmation: 'confirmed',
  source: 'test',
}));
const chip = { id: 'version-1', revision: 1, name: 'simulation', qubits, topology: { nodes, edges } };
const wiring = {
  id: 'wiring-1',
  revision: 1,
  name: 'test',
  routes: Object.fromEntries(qubits.map(q => [q.id, { xy: [1, 2] }])),
};

test('coupling map resolves published identities, virtual routes and confirmed direct links only', () => {
  assert.deepEqual(publishedMap(chip, wiring), { nodes, edges });
  const partial = publishedMap(
    {
      ...chip,
      qubits: [...qubits.slice(0, 3), { ...qubits[3], identityStatus: 'pending' }],
      topology: { nodes, edges: [edges[0], { ...edges[1], confirmation: 'draft' }, edges[2]] },
    },
    wiring,
  );
  assert.equal(partial.nodes.length, 3);
  assert.deepEqual(partial.edges, [edges[0]]);
  assert.equal(publishedMap(chip, { ...wiring, routes: {} }).nodes.length, 0);
  assert.equal(
    publishedMap({ ...chip, topology: { nodes, edges: [edges[0], edges[0]] } }, wiring).edges.length,
    0,
  );
  assert.equal(
    publishedMap({ ...chip, topology: { nodes, edges: [{ ...edges[0], source: '' }] } }, wiring).edges.length,
    0,
  );
  assert.equal(parameterMap(chip, 'drive_hz').get('Q11'), 4.977);
});

test('point, link, and reversed pair agree, common neighbors never become targets automatically', () => {
  assert.deepEqual(neighbors(edges, 'Q11'), ['Q12', 'Q16']);
  const first = selectTarget('two', [], 'Q11', edges);
  const rejected = selectTarget('two', first.ids, 'Q13', edges);
  assert.match(rejected.warning!, /没有直连耦合.*Q12/);
  assert.deepEqual(rejected.ids, ['Q11']);
  const pair = selectTarget('two', rejected.ids, 'Q12', edges);
  assert.equal(linkFor(edges, pair.ids)?.id, edges[0].id);
  assert.equal(linkFor(edges, ['Q12', 'Q11'])?.id, edges[0].id);
  assert.deepEqual(selectTarget('two', pair.ids, 'Q12', edges).ids, ['Q11']);
  assert.deepEqual(selectTarget('two', pair.ids, 'Q13', edges).ids, ['Q13']);
  assert.deepEqual(selectTarget('batch', first.ids, 'Q13', edges).ids, ['Q11', 'Q13']);
  assert.deepEqual(selectTarget('single', first.ids, 'Q13', edges).ids, ['Q13']);
});

test('one selection resolves the same coupler by either endpoint order, with no inferred hardware', () => {
  const c = { id: 'C11', edgeId: edges[0].id, controlLine: 'SIM-Z-C11' };
  const resolved = resolveCouplers(edges, [c]);
  for (const ids of [
    ['Q11', 'Q12'],
    ['Q12', 'Q11'],
  ]) {
    const selected = ids.reduce((prior, id) => selectTarget('two', prior, id, edges).ids, [] as string[]);
    const edge = linkFor(edges, selected)!;
    assert.equal(resolved.get(edge.id)?.id, c.id);
    assert.deepEqual(resolved.get(c.edgeId)?.edge, edge);
  }
  assert.ok(linkFor(edges, ['Q11', 'Q16']));
  assert.equal(resolved.get('Q11-Q16'), undefined);
  assert.equal(resolveCouplers(edges).size, 0);
  assert.equal(resolveCouplers(edges.slice(1), [c]).size, 0);
  assert.equal(resolveCouplers(edges, [{ ...c, controlLine: '' }]).size, 0);
  assert.equal(resolveCouplers(edges, [c, { ...c, id: 'C12' }]).size, 0);
  assert.equal(resolveCouplers(edges, [c, { ...c, edgeId: edges[1].id }]).size, 0);
  assert.equal(resolveCouplers([...edges, { ...edges[0], id: 'another-path' }], [c]).size, 0);
});

test('stored coupler labels are tied to the two observed qubits, control line and the edge', () => {
  const c = { id: 'C11', edgeId: edges[0].id, controlLine: 'SIM-Z-C11', edge: edges[0] };
  const saved = { edgeId: c.edgeId, couplerId: c.id, couplerLine: c.controlLine, protocol: 'tq_exchange_off' };
  const wf = { resourceIds: ['Q12', 'Q11'], topologyRun: saved } as Workflow;
  assert.equal(matchesCoupler(wf, c), true);
  assert.equal(matchesCoupler(wf, { ...c, id: 'C12' }), false);
  assert.equal(matchesCoupler(wf, { ...c, controlLine: 'other' }), false);
  assert.equal(matchesCoupler(wf, { ...c, edgeId: 'other' }), false);
  assert.equal(matchesCoupler({ ...wf, resourceIds: ['Q11', 'Q16'] }, c), false);
  assert.equal(matchesCoupler({ ...wf, topologyRun: undefined }, c), false);
});

test('chip axes project down-right and down-left at equal pitch with or without coupler labels', () => {
  for (const width of [340, 820])
    for (const fitLabels of [true, false]) {
      const { positions, radius } = placeNodes(nodes, width, 500, fitLabels);
      assert.deepEqual(
        [...positions.keys()],
        qubits.map(q => q.id),
      );
      const a = positions.get('Q11')!,
        b = positions.get('Q12')!,
        c = positions.get('Q16')!;
      const dist = (p: typeof a) => Math.hypot(p.x - a.x, p.y - a.y);
      assert.ok(b.x > a.x && c.x < a.x && b.y > a.y && c.y > a.y);
      assert.ok(Math.abs(dist(b) - dist(c)) < 1e-6);
      assert.deepEqual(placeNodes([...nodes].reverse(), width, 500, fitLabels).positions, positions);
      for (const { x, y } of positions.values())
        assert.ok(x > radius && x < width - radius && y > radius && y < 500 - radius);
    }
});

test('edge layer keeps the latest completed XEB for that edge and leaves unmeasured pairs empty', () => {
  const wf = (procedureId: string, status: string, value: number) =>
    ({
      experiment: 'two',
      status,
      resourceIds: ['Q12', 'Q11'],
      nodes: [{ procedureId, result: { metrics: { 衰减系数: value } } }],
    }) as Workflow;
  const result = lastXeb(
    [
      wf('tq_xeb', 'running', 0.98),
      wf('sq_rb', 'completed', 0.99),
      wf('tq_xeb', 'completed', 0.9674),
      wf('tq_xeb', 'completed', 0.96),
    ],
    edges,
  );
  assert.deepEqual([...result], [['Q11-Q12', 0.9674]]);
});

test('locating a workflow checks the original pair, versions and control line before prefilling', () => {
  const c = { id: 'C11', edgeId: edges[0].id, controlLine: 'SIM-Z-C11' };
  const original = { resourceIds: ['Q12', 'Q11'], experiment: 'two' } as Workflow;
  const binding = {
    chipVersionId: chip.id,
    deploymentVersionId: wiring.id,
    edgeId: c.edgeId,
    protocol: 'tq_exchange_off',
    couplerId: c.id,
    couplerLine: c.controlLine,
  };
  const task = { ...original, topologyRun: binding };
  assert.ok(canLocateTopology(original, chip, wiring));
  assert.ok(canLocateTopology(task, chip, wiring, [c]));
  assert.ok(!canLocateTopology(task, chip, wiring));
  assert.ok(!canLocateTopology(task, chip, { ...wiring, id: 'another-wiring' }, [c]));
  assert.ok(!canLocateTopology(task, chip, wiring, [{ ...c, controlLine: 'another-line' }]));
  assert.ok(!canLocateTopology({ ...task, resourceIds: ['Q11', 'Q16'] }, chip, wiring, [c]));
  assert.ok(!canLocateTopology({ ...original, resourceIds: ['Q11', 'Q13'] }, chip, wiring));
  assert.ok(canLocateTopology({ ...original, resourceIds: ['Q11'], experiment: 'single' }, chip, wiring));
});

test('dashboard and old list links open the same task list', () => {
  assert.deepEqual(workspaceRoute('#dashboard'), { view: 'dashboard' });
  assert.equal(workspaceHash(workspaceRoute('#dashboard?tab=list')), '#dashboard');
  assert.deepEqual(workspaceRoute('#chips?tab=list'), { view: 'chips' });
});

test('session renewal uses the same operation and frozen topology binding', async () => {
  const requests: string[] = [];
  let sessionCount = 0;
  const fake: typeof fetch = async (path, init) => {
    if (String(path).endsWith('/session')) return Response.json({ token: String(++sessionCount) });
    assert.ok(String(path).endsWith('/api/simulation/topology-runs'));
    requests.push(String(init?.body));
    assert.equal(new Headers(init?.headers).get('X-Qcal-Token'), String(requests.length));
    return requests.length === 1
      ? Response.json({ error: { code: 'INVALID_SESSION' } }, { status: 401 })
      : Response.json({ workflowIds: ['workflow'], campaignId: null }, { status: 201 });
  };
  const api = createRemoteGateway({ fetch: fake });
  const input = {
    operationId: 'run-1',
    name: '双比特复测',
    start: false,
    protocol: 'tq_xeb' as const,
    resourceIds: ['Q11', 'Q12'],
    edgeId: edges[0].id,
    couplerId: 'C11',
    chipVersionId: chip.id,
    deploymentVersionId: wiring.id,
  };
  const receipt = await api.launchTopology(input);
  assert.deepEqual(receipt.workflowIds, ['workflow']);
  assert.deepEqual(requests, [JSON.stringify(input), JSON.stringify(input)]);
});
