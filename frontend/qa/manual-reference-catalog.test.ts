import test from 'node:test';
import assert from 'node:assert/strict';
import {
  filterReferenceExperiments, findReferenceExperiment, referenceCategories, referenceExperiments, referenceSubcategories,
} from '../src/lib/manualReferenceCatalog.ts';
import type { ReferenceField } from '../src/lib/manualReferenceCatalog.ts';

function flatten(fields: ReferenceField[]): ReferenceField[] {
  return fields.flatMap(field => [field, ...flatten(field.children ?? [])]);
}

test('reference catalog retains numbered paths, archived experiments and all source fields in coverage totals', () => {
  assert.equal(referenceCategories.length, 5);
  assert.equal(referenceSubcategories.length, 29);
  assert.equal(referenceExperiments.length, 66);
  assert.equal(new Set(referenceExperiments.map(experiment => experiment.name)).size, 66);
  assert.equal(filterReferenceExperiments({ enabledOnly: true }).length, 53);
  const groups = referenceExperiments.flatMap(experiment => experiment.groups);
  const visibleTree = groups.flatMap(group => flatten(group.fields));
  assert.equal(groups.length, 115);
  assert.equal(visibleTree.length, 757);
  assert.equal(new Set(visibleTree.map(field => field.id)).size, visibleTree.length);
  assert.equal(referenceExperiments.reduce((sum, row) => sum + row.unboundFieldCount, 0), 9);
  assert.equal(referenceExperiments.reduce((sum, row) => sum + row.orphanFieldCount, 0), 9);
  for (const experiment of referenceExperiments) {
    assert.ok(referenceSubcategories.some(subcategory =>
      subcategory.category === experiment.category && subcategory.id === experiment.subcategory));
  }
});

test('filters use category, subcategory, activation and search terms together', () => {
  assert.deepEqual(
    filterReferenceExperiments({ category: 'readout', subcategory: 'readout_freq_calibrate', query: ' dip  拟合 ' })
      .map(experiment => experiment.name),
    ['ReadoutFreqDip'],
  );
  assert.ok(referenceSubcategories.find(subcategory => subcategory.id === 'z_crosstalk'));
  assert.equal(filterReferenceExperiments({ subcategory: 'z_crosstalk', enabledOnly: true }).length, 0);
  assert.equal(filterReferenceExperiments({ category: 'crosstalk' }).length, 4);
  assert.equal(findReferenceExperiment('readoutfreqdip'), undefined);
  assert.equal(findReferenceExperiment('ReadoutFreqDip')?.number, '2.1.2');
});

test('scoped field trees retain original defaults, selector options and conditional branches', () => {
  const dip = findReferenceExperiment('ReadoutFreqDip')!;
  assert.deepEqual(dip.groups[0].fields.map(f => [f.key, f.kind, f.defaultValue]), [
    ['record_count', 'integer', '1000'], ['freq_step', 'number', '200000'],
    ['left_freq_span', 'number', '2500000'], ['right_freq_span', 'number', '2500000'],
    ['is_concurrent', 'boolean', 'true'],
  ]);
  assert.deepEqual(dip.groups[0].fields.filter(f => f.unit === 'Hz').map(f => f.key), ['freq_step', 'left_freq_span', 'right_freq_span']);
  assert.equal(dip.orphanFieldCount, 1);
  const select = findReferenceExperiment('IqToProbability')!.groups[0].fields.find(f => f.key === 'readout_type')!;
  assert.deepEqual([select.options, select.defaultValue], [['01', '012'], '01']);
  const conditional = findReferenceExperiment('ReadoutFreqAmpSweep')!.groups[0].fields.find(f => f.key === 'sweep_att')!;
  assert.equal(conditional.conditional, true);
  assert.deepEqual(conditional.children?.map(f => f.key), ['meas_amp', 'att_start', 'att_stop', 'att_step']);
  const [overall, jpa] = findReferenceExperiment('JPAPhase')!.groups;
  assert.deepEqual([overall.scope, jpa.scope], [1, 2]);
  assert.equal(jpa.fields[0].kind, 'group');
  assert.ok(jpa.fields[0].children?.some(f => f.key === 'freq_sweep_start'));
});
