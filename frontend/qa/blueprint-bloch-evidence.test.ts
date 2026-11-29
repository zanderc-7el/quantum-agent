import test from 'node:test';
import assert from 'node:assert/strict';
import {deriveBlueprintBlochEvidence as derive} from '../src/lib/blueprintBlochEvidence.ts';
import type {ExperimentNode,Workflow} from '../src/types.ts';
import type {BlueprintLiveContext} from '../src/lib/blueprintLiveFeed.ts';
import type {LivePoint} from '../src/lib/liveSeries.ts';

const wfId='wf-test',attempt='attempt-test',op=attempt+'/measure',axis='cfg.Q1.para.drivFreq';
const n={id:'qubit_spectroscopy',resourceId:'Q11',latestAttemptId:attempt,procedureId:'sq_spectrum',engineState:'acquiring',
  telemetry:{controllerAttemptId:attempt,controllerOperationId:op,completedRows:8,totalRows:84,jobIndex:1,jobCount:2}} as ExperimentNode;
const wf={id:wfId,mode:'real',nodes:[n],status:'running'} as Workflow;
const p=(changes:Partial<LivePoint>={}):LivePoint=>({operationId:op,jobId:'job-a',jobName:'Spectrum',pointIndex:7,baseIndex:35,capture:0,
  axes:{[axis]:4.99e9},meanI:3,meanQ:4,meanAbs:5,meanMagnitude:5,shots:4000,pointSha256:'a'.repeat(64),pointFile:'path/point_0007.npz',cursor:123,...changes});
function feed(points:LivePoint[]=[p()]):BlueprintLiveContext {
  const cursor=Math.max(0,...points.map(point=>point.cursor));
  return {scope:{workflowId:wfId,nodeId:n.id,attemptId:attempt,operationId:op,phase:'measure'},
    buffer:{operationId:op,cursor,points},page:{operationId:op,cursor,points,hasMore:false,state:'acquiring',source:'live_acquired_points',quality:'unverified',terminal:false,complete:false},
    pinned:false,status:'live',error:'',axis};
}
test('readout-only circle uses atan2(Q,I), |mean(I+iQ)| and the same completed row; it never emits a state',()=>{
 const got=derive(wf,n,feed());assert.equal(got.kind,'iq');assert.equal(got.iq?.magnitude,5);assert.equal(got.iq?.phaseRad,Math.atan2(4,3));
 assert.equal(got.iq?.phaseDeg,Math.atan2(4,3)*180/Math.PI);assert.deepEqual(got.axis,{label:'驱动频率',value:4.99,unit:'GHz'});
 assert.deepEqual(got.progress,{completed:8,total:84,jobIndex:1,jobCount:2});assert.equal(got.source?.capture,0);assert.equal(got.source?.pointIndex,7);
 assert.equal(got.source?.baseIndex,35);assert.equal(got.source?.pointSha256,'a'.repeat(64));assert.equal(got.source?.shots,4000);
 for(const field of ['x','y','z','p1','calibrated','acquiredAt'])assert.equal(field in got,false);
});
test('IQ zero has no phase; negative I/Q retain the correct quadrant and sign',()=>{
 for(const [i,q] of [[-3,-4],[-2,3],[0,-2],[1,0],[0,0]]){const got=derive(wf,n,feed([p({meanI:i,meanQ:q})]));
 assert.equal(got.iq?.phaseRad,Math.hypot(i,q)===0?null:Math.atan2(q,i));} 
});
test('cursor order rather than randomized axis or baseIndex; explicit pin binds immutable stored observation',()=>{
 const prior=p({cursor:1,baseIndex:150,pointIndex:80}),last=p({cursor:3,baseIndex:2,pointIndex:81,meanI:-9});
 const live=feed([last,prior]);live.selectedPoint=prior;assert.equal(derive(wf,n,live).iq?.i,-9);
 live.pinned=true;live.selectedPoint={...prior,meanI:800};assert.equal(derive(wf,n,live).iq?.i,3);
 live.selectedPoint={...prior,pointSha256:'b'.repeat(64)};assert.equal(derive(wf,n,live).iq,undefined);
});
test('first/verification, node, workflow, attempt, resource, and latest operation buffer cannot cross-bind',()=>{
 for(const partial of [{workflowId:'other'},{nodeId:'other'},{attemptId:'old'},{phase:'verify' as const},{operationId:attempt+'/verify',phase:'verify' as const}]){
  const live=feed();live.scope={...live.scope,...partial};assert.equal(derive(wf,n,live).iq,undefined);
 }
 const live=feed();live.buffer.operationId='old/measure';assert.equal(derive(wf,n,live).iq,undefined);
 assert.equal(derive(wf,{...n,resourceId:'Q10'},feed()).iq,undefined);assert.equal(derive({...wf,mode:'replay'},n,feed()).kind,'idle');
 const otherPage=feed();otherPage.page!.operationId='other';assert.equal(derive(wf,n,otherPage).iq,undefined);
 const foreign=feed([p({operationId:'other'})]);assert.equal(derive(wf,n,foreign).iq,undefined);
});
test('current verification uses its own receipt and measurements only',()=>{
 const verify=attempt+'/verify';const node={...n,engineState:'verifying',telemetry:{...n.telemetry,controllerOperationId:verify}};
 const ctx=feed([p({operationId:verify})]);ctx.scope={...ctx.scope,operationId:verify,phase:'verify'};ctx.page!.operationId=verify;ctx.buffer.operationId=verify;
 assert.equal(derive({...wf,nodes:[node]},node,ctx).source?.operationId,verify);assert.equal(derive({...wf,nodes:[node]},node,ctx).kind,'iq');
 assert.equal(derive({...wf,nodes:[node]},node,feed()).iq,undefined);
});
test('progress-only receipt can illuminate activity without deriving an axis, probability or state',()=>{
 const live=feed([]);live.scope.operationId=null;live.scope.phase='unknown';live.page=undefined;live.buffer.operationId=null;
 const got=derive(wf,n,live);assert.equal(got.kind,'activity');assert.equal(got.progress?.completed,8);assert.equal(got.iq,undefined);assert.equal(got.axis,undefined);
 for (const telemetry of [{...n.telemetry,controllerAttemptId:'other'},{...n.telemetry,completedRows:90},{...n.telemetry,completedRows:0},{...n.telemetry,resourceId:'Q1'}]){
 const node={...n,telemetry};assert.equal(derive({...wf,nodes:[node]},node,live).kind,'idle');}
});
test('cache observations stay labelled while reconnecting, paging, terminal, pinned',()=>{
 const live=feed();live.status='reconnecting';assert.match(derive(wf,n,live).title,/重连前/);
 live.status='terminal';assert.match(derive(wf,n,live).title,/归档/);live.status='live';live.page!.hasMore=true;assert.match(derive(wf,n,live).title,/已载入/);
 live.selectedPoint=p();live.pinned=true;assert.match(derive(wf,n,live).title,/选中/);
});
test('missing receipt, corrupted point or nonfinite IQ never produces a Bloch position; unknown axis has no invented physical unit',()=>{
 for (const edit of [{meanI:NaN},{shots:0},{cursor:-1},{pointSha256:'invalid'},{baseIndex:-1},{meanI:Number.MAX_VALUE,meanQ:Number.MAX_VALUE}]){
 assert.equal(derive(wf,n,feed([p(edit)])).iq,undefined);}
 const extra=feed([p({axes:{labArbitrary:[9]}})]);extra.axis='labArbitrary';assert.deepEqual(derive(wf,n,extra).axis,{label:'labArbitrary',unit:'单位未记录',value:9});
 extra.axis='missingAxis';assert.equal(derive(wf,n,extra).axis,undefined);extra.axis='$pointIndex';assert.equal(derive(wf,n,extra).axis?.value,7);
 const fake=p() as LivePoint & {p1:number; tomography:{x:number;y:number;z:number}};fake.p1=.8;fake.tomography={x:1,y:0,z:-.6};assert.equal('z' in derive(wf,n,feed([fake])),false);
});

// Source: Q11 2026-11-27, attempt-8171ebc1b7af4ce6a52a0763521c2042/measure.
// Registration cursor below is local to this isolated replay; the archive records physical row 0, base index 160.
test('real retained 16,000-shot spectroscopy point is represented as IQ only, at its measured drive frequency',()=>{
 const point=p({meanI:0.0008121925833691808,meanQ:0.0004901805185026864,meanMagnitude:0.000948648371737108,
  pointSha256:'3fa311c145b5468a0fd60eadf7022c1a42490b1dbf15790d9b0334729b5bc2d7',
  axes:{[axis]:4868800000,'exp.cir.default':'off'},shots:16000,pointIndex:0,baseIndex:160});
 const got=derive(wf,n,feed([point]));assert.ok(got.iq);assert.equal(got.kind,'iq');
 assert.ok(Math.abs(got.iq.magnitude-point.meanMagnitude)<1e-15);
 assert.ok(Math.abs(got.iq.phaseDeg-31.112134099401768)<1e-12);
 assert.equal(got.axis?.value,4.8688);assert.equal(got.source?.shots,16000);assert.equal(got.source?.baseIndex,160);
});

test('legacy acquiring label permits explicit same-attempt controller verification receipt only',()=>{
 const verify=attempt+'/verify',node={...n,telemetry:{...n.telemetry,controllerOperationId:verify}};
 const live=feed([p({operationId:verify})]);live.scope.phase='verify';live.scope.operationId=verify;
 live.buffer.operationId=verify;live.page!.operationId=verify;
 assert.equal(derive({...wf,nodes:[node]},node,live).kind,'iq');
 assert.equal(derive(wf,n,live).iq,undefined);
 const legacy={...node,telemetry:{operationId:verify}};
 assert.equal(derive({...wf,nodes:[legacy]},legacy,live).kind,'iq');
 const old={...node,telemetry:{...node.telemetry,controllerAttemptId:'old-attempt'}};
 assert.equal(derive({...wf,nodes:[old]},old,live).iq,undefined);
 assert.equal(derive({...wf,nodes:[node]},node,feed()).iq,undefined);
});
