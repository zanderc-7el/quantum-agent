import assert from 'node:assert/strict';
import path from 'node:path';
import test from 'node:test';
import {reportEvidencePath} from '../scripts/report_evidence_paths.mjs';

test('old machine and project-relative snapshot paths resolve under the relocated project',()=>{
  const target=path.resolve('temporary-copy');
  const relative='data/runs/Q11/plot.png';
  assert.equal(reportEvidencePath('D:/豆包/量子/quantum-control-platform/'+relative,target),path.join(target,relative));
  assert.equal(reportEvidencePath(relative,target),path.join(target,relative));
  assert.equal(reportEvidencePath('D:/豆包/量子/quantum-control-platform/data',target),path.join(target,'data'));
  assert.throws(()=>reportEvidencePath('D:/豆包/量子/quantum-control-platform/config/runtime.local.json',target));
  assert.throws(()=>reportEvidencePath('data/runs/../config/file',target));
});
