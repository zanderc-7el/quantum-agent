import assert from 'node:assert/strict';
import test from 'node:test';
import { initialPlan, preparePlan, replaySelection } from '../src/lib/experimentPlan.ts';
import { emptySelection } from '../src/lib/manualTargetSession.ts';
import { workspaceHash, workspaceRoute } from '../src/lib/resultComparisonRoute.ts';
import type { Catalog } from '../src/types.ts';
import type { Configuration } from '../src/lib/workspaceGateway.ts';

const catalog = {
  resources: [{id:'Q11',label:'固定 Q11'},{id:'Q18',label:'固定 Q18'}],
  capabilities: {resources:['Q11']},
} as unknown as Catalog;
const version = (id: string) => ({id:id+'v',entityId:id,name:id,digest:'a'.repeat(64),publishedAt:'2026-12-17'});
const chip = { ...version('chip'), qubits:[{id:'Q11',label:'芯片 Q11',identityStatus:'confirmed',physicalId:'P88',parameters:{}}] };
const route = { ...version('route'), machine:'九号机', wiringConfirmed:true, routes:{Q11:{}} };
const chips = [{id:'chip',name:'草稿',revision:2,versions:[chip]}] as Configuration[];
const deployments = [{id:'route',name:'旧接线',revision:3,versions:[route]}] as Configuration[];
const fixed = {...emptySelection(), qubits:['Q11']};
const published = {...fixed, chipVersionId:chip.id, deploymentVersionId:route.id};

test('new entry and existing manual, campaign and blueprint links all round-trip', () => {
  for (const view of ['dashboard','experiment','manual','campaigns','blueprint'] as const) {
    assert.deepEqual(workspaceRoute(workspaceHash({view})), {view});
  }
});

test('a published plan uses its frozen machine and initialization, never an identically named fixed resource', () => {
  const {form}=preparePlan(initialPlan,published,chips,deployments,catalog);
  assert.equal(form?.target,'芯片 Q11');
  assert.equal(form?.machine,'九号机');
  assert.equal(form?.chipVersionId,'chipv');
  assert.equal(form?.deploymentVersionId,'routev');
  assert.equal(form?.policy,'autopilot');
  assert.equal(form?.manualProcedureId,undefined);
  assert.equal(form?.manualWorkingPointId,undefined);
  assert.match(preparePlan(initialPlan,{...published,deploymentVersionId:''},chips,deployments,catalog).issue!,/接线/);
  assert.match(preparePlan({...initialPlan,experiment:'two'},published,chips,deployments,catalog).issue!,/发布配置/);
  assert.ok(preparePlan({...initialPlan,coverage:'working_point'},published,chips,deployments,catalog).issue);
  const bad = [{...deployments[0],versions:[{...route,routes:{}}]}];
  assert.match(preparePlan(initialPlan,published,chips,bad,catalog).issue!,/缺少比特映射/);
  assert.ok(preparePlan(initialPlan,published,[],deployments,catalog).issue);
});

test('a historical example cannot be promoted to real or replay by ID, even for the only executable Q11', () => {
  const example={...fixed,previewId:'example:grid36' as const};
  for(const mode of ['real','replay'] as const){
    assert.match(preparePlan({...initialPlan,mode},example,chips,deployments,catalog).issue!,/示例/);
  }
  assert.deepEqual(replaySelection(example,catalog),emptySelection());
  assert.deepEqual(replaySelection(published,catalog),emptySelection());
  assert.deepEqual(replaySelection(fixed,catalog),fixed);
});

test('only a replay can use Q18 here, with two distinct IDs in the operator-selected order', () => {
  const targets={...emptySelection(),qubits:['Q18','Q11']};
  const two={...initialPlan,experiment:'two' as const};
  assert.ok(preparePlan(two,targets,chips,deployments,catalog).issue);
  const replay={...two,mode:'replay' as const};
  const {form}=preparePlan(replay,targets,chips,deployments,catalog);
  assert.deepEqual(form?.resourceIds,['Q18','Q11']);
  assert.equal(form?.coverage,'main');
  assert.equal(form?.policy,'threshold');
  assert.equal(form?.chipVersionId,undefined);
  assert.equal(form?.deploymentVersionId,undefined);
  assert.ok(preparePlan(replay,{...targets,qubits:['Q11','Q11']},chips,deployments,catalog).issue);
  assert.ok(preparePlan(replay,published,chips,deployments,catalog).issue);
});
