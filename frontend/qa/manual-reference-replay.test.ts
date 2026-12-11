import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const records = JSON.parse(readFileSync(new URL('../src/assets/manualReplay.json', import.meta.url), 'utf8'));
const [dip, multi] = records;
type Sample = { frequency_hz: number; I: number; Q: number; modu: number; phase: number };

test('Q11 replay retains the recorded scan grid, channels and cavity analysis marker', () => {
  assert.equal(dip.experimentId, 31488);
  assert.equal(dip.taskId, 8354);
  assert.deepEqual(dip.qubits, ['Q11']);
  assert.equal(dip.points.length, 51);
  for (const [index, sample] of (dip.points as Sample[]).entries()) {
    assert.equal(sample.frequency_hz, 7180800000 + index * 200000);
    assert.ok(Math.abs(Math.hypot(sample.I, sample.Q) - sample.modu) < 1e-20);
    assert.ok(Math.abs(Math.atan2(sample.Q, sample.I) - sample.phase) < 1e-13);
  }
  const minimum = (dip.points as Sample[]).reduce((a, b) => a.modu < b.modu ? a : b);
  assert.equal(dip.analysis.value, 7189800000);
  assert.equal(dip.analysis.unit, 'Hz');
  assert.equal(minimum.frequency_hz, dip.analysis.value);
});

test('multi-resonator replay retains its own pending snapshot without a measured series', () => {
  assert.equal(multi.experimentId, 31489);
  assert.equal(multi.taskId, 8355);
  assert.deepEqual(multi.qubits, ['Q00', 'Q18']);
  assert.equal(multi.status, 1);
  assert.equal(multi.progress, 0);
  assert.equal(multi.parameters.record_count, 800);
  assert.equal(multi.points, undefined);
  assert.equal(multi.analysis, undefined);
});
