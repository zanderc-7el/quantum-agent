import assert from 'node:assert/strict';
import test from 'node:test';
import { examplePairs, topologyExample } from '../src/lib/topologyExamples.ts';
import { emptySelection, expandSelection, pairLabel, readSelection, selectablePairs, selectionIssue, togglePair } from '../src/lib/manualTargetSession.ts';
import type { ManualSelection } from '../src/lib/manualTargetSession.ts';

const grid = topologyExample('example:grid36')!;
const bus = topologyExample('example:readout13')!;
const q = (i: number) => 'Q' + String(i).padStart(2, '0');

test('6×6 is row-major, with every horizontal and vertical neighbor exactly once and no physical IDs', () => {
  const { nodes, edges } = grid.topology;
  assert.equal(nodes.length, 36);
  const expected = new Set<string>();
  nodes.forEach((node, i) => {
    assert.equal(node.resourceId, q(i));
    assert.equal(node.x, nodes[i % 6].x);
    assert.equal(node.y, nodes[i - i % 6].y);
    if (i % 6) { assert.ok(node.x > nodes[i - 1].x); expected.add(q(i-1) + '-' + q(i)); }
    if (i >= 6) { assert.ok(node.y > nodes[i - 6].y); expected.add(q(i-6) + '-' + q(i)); }
  });
  assert.equal(edges.length, 60);
  assert.equal(new Set(edges.map(edge => edge.id)).size, 60);
  assert.deepEqual(new Set(edges.map(edge => edge.from + '-' + edge.to)), expected);
  assert.ok(edges.every(e => !e.couplerId));
  assert.deepEqual(selectablePairs(grid.topology), []);
  const history = [31,30,24,18,19,13,7,1,2,3,4,10,16,17,23,29,28,27,26,25].map(q);
  assert.deepEqual(grid.access?.nodes, new Set(history));
  assert.deepEqual(new Set(edges.filter(e => grid.access?.edges.has(e.id)).map(e => e.from + '-' + e.to)),
    new Set(history.slice(1).map((id, i) => [history[i], id].sort().join('-'))));
  assert.equal(grid.access?.edges.size, 19);
});

test('the 13-bit layout has 19 branches on the shared feedline and no inferred pairs', () => {
  assert.deepEqual(bus.topology.nodes.map(n => n.resourceId), Array.from({length:13}, (_, i) => 'Q'+(i+1)));
  assert.equal(bus.readout?.branches.length, 19);
  assert.deepEqual(bus.readout?.branches.map(b => b.label).filter(id => id.startsWith('R')).sort(),
    ['R1','R2','R3','R4','R5','R6']);
  assert.deepEqual(examplePairs(bus), []);
  assert.equal(bus.access, undefined);
});

test('line and example C on one connection are distinct, and the session rejects mixed live/preview identities', t => {
  const fallback: ManualSelection = {...emptySelection(), previewId:grid.id};
  const groups = examplePairs(grid);
  const group = groups[0];
  const pair = {edgeId:group.edgeId, from:group.from, to:group.to};
  const selected = togglePair(togglePair(fallback, pair), group);
  assert.deepEqual(selected.pairs, [group]);
  assert.equal(pairLabel(group), 'Q00 — C — Q01');
  assert.equal(group.coupler, undefined);
  assert.deepEqual(togglePair(selected, pair).pairs, [pair]);
  assert.equal(selectionIssue(expandSelection(selected), () => true, groups), undefined);
  assert.ok(selectionIssue(expandSelection(selected), () => true, [pair]));
  const old = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
  let saved = JSON.stringify(selected);
  Object.defineProperty(globalThis, 'sessionStorage', { configurable:true, value:{ getItem:() => saved } });
  t.after(() => { if (old) Object.defineProperty(globalThis, 'sessionStorage', old); else Reflect.deleteProperty(globalThis, 'sessionStorage'); });
  assert.deepEqual(readSelection('tab',fallback), selected);
  for (const patch of [{chipVersionId:'published'}, {deploymentVersionId:'wiring'}, {previewId:'unknown'}, {previewId:undefined},
    {pairs:[{...group,coupler:'C11'}]}]) {
    saved = JSON.stringify({...selected,...patch});
    assert.deepEqual(readSelection('tab',fallback), fallback);
  }
  saved = JSON.stringify(emptySelection());
  assert.deepEqual(readSelection('tab',fallback), emptySelection(), 'explicit legacy executor selection survives refresh');
});
