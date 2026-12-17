import assert from 'node:assert/strict';
import test from 'node:test';
import { findReferenceExperiment, referenceExperiments } from '../src/lib/manualReferenceCatalog.ts';
import {
  newReferenceDraft, parseReferenceDraft, pendingReferenceDraft, referenceDraftIssue, rememberPendingReferenceDraft,
  referenceValue, setReferenceValue,
} from '../src/lib/manualReferenceDraft.ts';
import { matchReferenceTargets, projectReferenceDraft, referenceTargetKind, referenceTargetLabel } from '../src/lib/manualReferenceTargets.ts';

const pair = { edgeId: 'design-link', from: 'Q2', to: 'Q3', coupler: 'C23' };
const linked = { qubits: ['Q2', 'Q3'], pairs: [pair] };
const bare = { qubits: ['Q2', 'Q3'], pairs: [{ edgeId: pair.edgeId, from: pair.from, to: pair.to }] };
const template = (name: string) => findReferenceExperiment(name)!;

test('every enabled template uses its actual scope, including shared-only and JPA templates', () => {
  const counts: Record<string, number> = {};
  for (const item of referenceExperiments.filter(item => item.enabled)) {
    const kind = referenceTargetKind(item);
    counts[kind] = (counts[kind] ?? 0) + 1;
    assert.ok(referenceTargetLabel(item));
    const { match, draft } = projectReferenceDraft(item, newReferenceDraft(item), linked);
    if (kind === 'jpa') {
      assert.equal(match, undefined);
      assert.ok(item.groups.some(group => group.scope === 2));
      continue;
    }
    assert.ok(match, item.name);
    assert.equal(match.scope, item.groups.find(group => group.scope !== 1)?.scope ?? 0, item.name);
    assert.equal(match.warning, undefined, item.name);
    assert.deepEqual(match.names, kind === 'qubit' ? ['Q2', 'Q3'] :
      match.scope === 5 ? ['C23'] : ['Q2 — C23 — Q3'], item.name);
    assert.deepEqual(draft.targets[match.scope], match.names);
    assert.deepEqual(draft.sessionTargets, linked);
    assert.equal(referenceDraftIssue(item, draft), undefined, item.name);
    assert.deepEqual(parseReferenceDraft(JSON.stringify(draft), item), draft);
  }
  assert.deepEqual(counts, { qubit: 30, pair: 7, coupler: 8, jpa: 8 });
});

test('Rabi and T1 deduplicate overlapping endpoints, while a bias scan uses the physical IDs only', () => {
  const selection = { qubits: ['Q1', 'Q2'], pairs: [pair, { edgeId: 'other', from: 'Q3', to: 'Q4', coupler: 'C34' }] };
  for (const name of ['RabiLengthCal', 'T1Idle', 'CouplerSpectrum']) {
    assert.deepEqual(matchReferenceTargets(template(name), selection)?.names, ['Q1', 'Q2', 'Q3', 'Q4']);
  }
  assert.deepEqual(matchReferenceTargets(template('ReadoutFreqCouplerBias'), selection)?.names, ['C23', 'C34']);
  assert.deepEqual(matchReferenceTargets(template('CZXEBCal'), selection)?.names, ['Q2 — C23 — Q3', 'Q3 — C34 — Q4']);
  assert.equal(matchReferenceTargets(template('T1Idle'), { qubits: [], pairs: [] }), undefined);
});

test('a connected pair remains draftable without inventing a physical coupler or inferring an edge', () => {
  for (const name of ['ReadoutFreqCouplerBias', 'TTGAczRoughPoint', 'CZParaOptimizer']) {
    const item = template(name);
    const match = matchReferenceTargets(item, bare)!;
    assert.match(match.warning!, /Q2 — Q3.*耦合器/);
    assert.deepEqual(match.names, match.scope === 5 ? [] : ['Q2 — Q3']);
    const { draft } = projectReferenceDraft(item, newReferenceDraft(item), bare);
    assert.equal(referenceDraftIssue(item, draft), undefined);
    assert.deepEqual(parseReferenceDraft(JSON.stringify(draft), item)?.sessionTargets, bare);
    assert.equal(parseReferenceDraft(JSON.stringify({ ...draft, sessionTargets: { qubits: [], pairs: [null] } }), item), undefined);
    const separate = matchReferenceTargets(item, { qubits: bare.qubits, pairs: [] })!;
    assert.deepEqual(separate.names, []);
    assert.match(separate.warning!, /拓扑/);
  }
});

test('example C controls use their endpoints as distinct draft labels, never a physical ID', () => {
  const first = { edgeId: 'a', from: 'Q00', to: 'Q01', previewCoupler: true as const };
  const second = { edgeId: 'b', from: 'Q01', to: 'Q07', previewCoupler: true as const };
  const selection = { qubits: [], pairs: [first, second] };
  const labels = ['Q00 — C — Q01', 'Q01 — C — Q07'];
  for (const name of ['ReadoutFreqCouplerBias', 'TTGAczRoughPoint', 'CZXEBCal']) {
    const item = template(name);
    const { draft, match } = projectReferenceDraft(item, newReferenceDraft(item), selection);
    assert.deepEqual(match!.names, labels);
    assert.match(match!.warning!, /示例.*未映射/);
    assert.deepEqual(draft.targets[match!.scope], labels);
    assert.equal(referenceDraftIssue(item, draft), undefined);
    assert.deepEqual(parseReferenceDraft(JSON.stringify(draft), item)?.sessionTargets, selection);
  }
  const bias = template('ReadoutFreqCouplerBias');
  const field = bias.groups.find(group => group.scope === 5)!.fields[0].children!.find(field => field.key === 'voltage_sweep_start')!;
  const initial = projectReferenceDraft(bias, newReferenceDraft(bias), selection).draft;
  const changed = setReferenceValue(initial, 5, labels[0], field.id, '-0.2');
  const saved = parseReferenceDraft(JSON.stringify(changed), bias)!;
  assert.equal(referenceValue(saved, 5, labels[0], field), '-0.2');
  assert.equal(referenceValue(saved, 5, labels[1], field), field.defaultValue);
  const onlyLine = { edgeId: 'c', from: 'Q01', to: 'Q02' };
  const mixed = matchReferenceTargets(bias, { qubits: [], pairs: [first, onlyLine] })!;
  assert.deepEqual(mixed.names, [labels[0]]);
  assert.match(mixed.warning!, /示例.*未映射/);
  assert.match(mixed.warning!, /Q01 — Q02.*未指定耦合器/);
  for (const invalid of [{ ...first, coupler: 'C' }, { ...first, previewCoupler: 'true' }]) {
    const malformed = { ...saved, sessionTargets: { qubits: [], pairs: [invalid] } };
    assert.equal(parseReferenceDraft(JSON.stringify(malformed), bias), undefined);
  }
});

test('changing or clearing active objects preserves per-target parameters and old manual drafts', () => {
  const rabi = template('RabiLengthCal');
  const legacy = { ...newReferenceDraft(rabi), targets: { 4: ['Q11'] } };
  const edited = setReferenceValue(legacy, 4, 'Q2', 123, '0.25');
  const empty = { qubits: [], pairs: [] };
  const current = projectReferenceDraft(rabi, edited, linked).draft;
  assert.deepEqual(current.targets, { 4: ['Q2', 'Q3'] });
  assert.deepEqual(projectReferenceDraft(rabi, edited, empty).draft, edited);
  const cleared = projectReferenceDraft(rabi, current, empty).draft;
  assert.deepEqual(cleared.targets, {});
  assert.deepEqual(cleared.values, edited.values);
  assert.deepEqual(projectReferenceDraft(rabi, cleared, linked).draft, current);
});

test('manual fallback for an unresolved edge cannot become another edge’s mapped coupler', () => {
  const bias = template('ReadoutFreqCouplerBias');
  const unresolved = projectReferenceDraft(bias, newReferenceDraft(bias), bare).draft;
  const edited = { ...unresolved, targets: { 5: ['C-manual'] } };
  const local = projectReferenceDraft(bias, edited, bare);
  assert.deepEqual(local.draft.targets[5], ['C-manual']);
  assert.match(local.match!.warning!, /未指定耦合器/);
  assert.deepEqual(local.match!.names, []);
  assert.deepEqual(projectReferenceDraft(bias, edited, linked).draft.targets[5], ['C23']);
  assert.deepEqual(projectReferenceDraft(bias, edited, { qubits: ['Q1'], pairs: [] }).draft.targets[5], []);
});

test('unsaved edits stay per template and chip even when browser storage is unavailable', t => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'sessionStorage', original);
    else Reflect.deleteProperty(globalThis, 'sessionStorage');
  });
  const records = new Map<string, string>();
  const storage = {
    getItem: (key: string) => records.get(key) ?? null,
    setItem: (key: string, value: string) => records.set(key, value),
    removeItem: (key: string) => records.delete(key),
  };
  const rabi = template('RabiLengthCal'), t1 = template('T1Idle');
  const first = setReferenceValue(newReferenceDraft(rabi), 4, 'Q2', 123, '0.25');
  const second = { ...newReferenceDraft(t1), name: 'T1_Test' };
  for (const value of [storage, undefined]) {
    Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value });
    rememberPendingReferenceDraft(rabi, 'P:chip1', first);
    rememberPendingReferenceDraft(t1, 'P:chip1', second);
    assert.deepEqual(pendingReferenceDraft(rabi, 'P:chip1'), first);
    assert.equal(pendingReferenceDraft(rabi, 'P:chip2'), undefined);
    assert.equal(pendingReferenceDraft(rabi, 'other:chip1'), undefined);
    rememberPendingReferenceDraft(rabi, 'P:chip1');
    assert.equal(pendingReferenceDraft(rabi, 'P:chip1'), undefined);
    assert.deepEqual(pendingReferenceDraft(t1, 'P:chip1'), second);
    rememberPendingReferenceDraft(t1, 'P:chip1');
  }
});
