import assert from 'node:assert/strict';
import test from 'node:test';
import { findReferenceExperiment } from '../src/lib/manualReferenceCatalog.ts';
import type { ReferenceField } from '../src/lib/manualReferenceCatalog.ts';
import {
  newReferenceDraft, parseReferenceDraft, referenceDraftIssue, referenceDraftKey, referenceValue, removeReferenceTarget,
  savedReferenceNames, setReferenceValue,
} from '../src/lib/manualReferenceDraft.ts';

function namedField(fields: ReferenceField[], key: string): ReferenceField {
  const flat = (items: ReferenceField[]): ReferenceField[] => items.flatMap(item => [item, ...flat(item.children ?? [])]);
  const field = flat(fields).find(item => item.key === key);
  assert.ok(field);
  return field;
}

test('reference drafts preserve independent settings for each qubit through save, restore and removal', () => {
  const template = findReferenceExperiment('RabiLengthCal')!;
  const group = template.groups.find(item => item.scope === 4)!;
  const field = namedField(group.fields, 'drv_amp');
  let draft = newReferenceDraft(template);
  assert.match(referenceDraftIssue(template, draft)!, /量子比特/);
  draft.targets[4] = ['Q11', 'Q18'];
  draft = setReferenceValue(draft, 4, 'Q11', field.id, '0.33');
  assert.equal(referenceValue(draft, 4, 'Q18', field), field.defaultValue);
  assert.equal(referenceDraftIssue(template, draft), undefined);
  assert.deepEqual(parseReferenceDraft(JSON.stringify(draft), template), draft);
  const removed = removeReferenceTarget(draft, 4, 'Q18');
  assert.deepEqual(removed.targets[4], ['Q11']);
  assert.equal(referenceValue(removed, 4, 'Q11', field), '0.33');
  assert.equal(referenceValue(removeReferenceTarget(removed, 4, 'Q11'), 4, 'Q11', field), field.defaultValue);
});

test('hidden conditional fields keep their edits but do not block saving until switched on', () => {
  const template = findReferenceExperiment('ReadoutFreqAmpSweep')!;
  const shared = template.groups.find(item => item.scope === 1)!;
  const toggle = namedField(shared.fields, 'sweep_att');
  const child = namedField(toggle.children!, 'meas_amp');
  let draft = newReferenceDraft(template);
  for (const group of template.groups) if (group.scope !== 1) draft.targets[group.scope] = ['Q11'];
  draft = setReferenceValue(draft, 1, '', child.id, '');
  assert.match(referenceDraftIssue(template, draft)!, /探测幅度/);
  draft = setReferenceValue(draft, 1, '', toggle.id, 'false');
  assert.equal(referenceDraftIssue(template, draft), undefined);
  draft = setReferenceValue(draft, 1, '', toggle.id, 'true');
  assert.match(referenceDraftIssue(template, draft)!, /探测幅度/);
});

test('a mismatched or malformed reference draft is ignored when reopening the editor', () => {
  const template = findReferenceExperiment('ReadoutFreqDip')!;
  const draft = newReferenceDraft(template);
  assert.equal(parseReferenceDraft(JSON.stringify(draft), findReferenceExperiment('ReadoutFreqMulti')!), undefined);
  assert.equal(parseReferenceDraft('null', template), undefined);
  assert.equal(parseReferenceDraft('{', template), undefined);
  assert.equal(parseReferenceDraft(JSON.stringify({ ...draft, values: { 'fake': { '232': {} } } }), template), undefined);
});

test('the picker reads only its example draft namespace and keeps the original unscoped drafts', t => {
  const original = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'localStorage', original);
    else Reflect.deleteProperty(globalThis, 'localStorage');
  });
  const bias = findReferenceExperiment('ReadoutFreqCouplerBias')!;
  const rabi = findReferenceExperiment('RabiLengthCal')!;
  const project = 'example:36';
  assert.equal(referenceDraftKey(rabi), 'qcal.manualReference.v1::' + rabi.id);
  const saved = new Map([
    [referenceDraftKey(rabi), JSON.stringify(newReferenceDraft(rabi))],
    [referenceDraftKey(bias, project), JSON.stringify(newReferenceDraft(bias))],
  ]);
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key: string) => saved.get(key) ?? null,
  } });
  assert.deepEqual([...savedReferenceNames([bias, rabi])], [rabi.name]);
  assert.deepEqual([...savedReferenceNames([bias, rabi], project)], [bias.name]);
  assert.deepEqual([...savedReferenceNames([bias, rabi], 'example:13')], []);
});
