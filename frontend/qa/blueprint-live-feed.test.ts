import test from 'node:test';import assert from 'node:assert/strict';
import {blueprintAttemptContext,liveFeedBinding,liveFeedScope,newestLivePoint,subscribeLiveFeed} from '../src/lib/blueprintLiveFeed.ts';
import type {LiveFeedSnapshot} from '../src/lib/blueprintLiveFeed.ts';
import type {LivePoint,LiveSeriesPage} from '../src/lib/liveSeries.ts';
const node:any={id:'Q11:rabi',latestAttemptId:'attempt-a',attempt:1,engineState:'acquiring',telemetry:{controllerAttemptId:'attempt-a',controllerOperationId:'attempt-a/measure'}};
const point=(cursor:number,operationId='attempt-a/measure'):LivePoint=>({operationId,jobId:'job',jobName:'Rabi',pointIndex:cursor,capture:0,baseIndex:cursor,axes:{amp:cursor},meanI:.1,meanQ:.2,meanAbs:.3,meanMagnitude:Math.hypot(.1,.2),shots:2000,pointSha256:'sha'+cursor,pointFile:'point'+cursor,cursor});
const page=(points:LivePoint[],extra:Partial<LiveSeriesPage>={}):LiveSeriesPage=>({operationId:points[0]?.operationId??'attempt-a/measure',cursor:points.at(-1)?.cursor??0,points,hasMore:false,complete:false,terminal:false,state:'running',source:'live_acquired_points',quality:'unverified',...extra});
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function clock(){let next=0;const timers=new Map<number,{callback:()=>void,delay:number}>();return {timers,schedule(callback:()=>void,delay:number){const id=++next;timers.set(id,{callback,delay});return id as any;},cancel(id:any){timers.delete(id);},fire(delay:number){const row=[...timers].find(([,v])=>v.delay===delay);assert.ok(row,'timer '+delay);timers.delete(row[0]);row[1].callback();}};}
test('point progress does not restart feed; attempt/measure/verify and task changes do',()=>{
 const a=liveFeedBinding('wf',node);assert.equal(a.key,liveFeedBinding('wf',{...node,progress:99,telemetry:{...node.telemetry,completedRows:70}}).key);
 const verify=liveFeedBinding('wf',{...node,engineState:'verifying'});assert.equal(verify.expectedOperationId,'attempt-a/verify');assert.notEqual(verify.key,a.key);
 const next=liveFeedBinding('wf',{...node,latestAttemptId:'attempt-b'});assert.equal(next.expectedOperationId,'attempt-b/measure');assert.notEqual(next.key,a.key);
 assert.notEqual(liveFeedBinding('other',node).key,a.key);assert.notEqual(liveFeedBinding('wf',{...node,id:'other'}).key,a.key);
 assert.equal(liveFeedScope(verify,'attempt-a/verify').phase,'verify');assert.equal(liveFeedScope(verify,'unknown').phase,'unknown');
});
test('one shared incremental GET loop; terminal pages drain then stop without extra polling',async()=>{
 const c=clock(),values:LiveFeedSnapshot[]=[],calls:any[]=[];const responses=[page([point(2),point(1)],{cursor:2,terminal:true,complete:true,hasMore:true}),page([point(3)],{terminal:true,complete:true})];
 const close=subscribeLiveFeed({binding:liveFeedBinding('wf',node),...c,onValue:v=>values.push(v),read:async(...args)=>{calls.push(args);return responses.shift()!;}});
 await settle();assert.equal(calls.length,1);assert.equal(values.at(-1)?.buffer.points.length,2);c.fire(2500);await settle();assert.equal(calls.length,2);assert.deepEqual(calls.map(c=>c.slice(0,2)),[[0,null],[2,'attempt-a/measure']]);assert.equal(values.at(-1)?.status,'terminal');assert.equal(c.timers.size,0);close();
});
test('same-operation reconnect preserves exact points and cursor, without duplicate merge',async()=>{
 const c=clock(),values:LiveFeedSnapshot[]=[],calls:any[]=[];let count=0;
 const close=subscribeLiveFeed({binding:liveFeedBinding('wf',node),...c,onValue:v=>values.push(v),read:async(...args)=>{calls.push(args);if(++count===2)throw Error('TEST_ONLY disconnect');return page(count===1?[point(1)]:[point(1),point(2)]);}});
 await settle();c.fire(2500);await settle();assert.equal(values.at(-1)?.status,'reconnecting');assert.equal(values.at(-1)?.buffer.points.length,1);c.fire(2500);await settle();assert.equal(values.at(-1)?.buffer.points.length,2);assert.deepEqual(calls[2].slice(0,2),[1,'attempt-a/measure']);close();assert.equal(c.timers.size,0);
});
test('disposed in-flight response cannot populate another task, node, attempt or phase',async()=>{
 const c=clock(),values:LiveFeedSnapshot[]=[];let finish!:(p:LiveSeriesPage)=>void,signal!:AbortSignal;
 const close=subscribeLiveFeed({binding:liveFeedBinding('wf',node),...c,onValue:v=>values.push(v),read:(_a,_o,s)=>{signal=s;return new Promise(r=>finish=r);}});
 close();assert.equal(signal.aborted,true);finish(page([point(1)]));await settle();assert.equal(values.length,1);assert.equal(values[0].buffer.points.length,0);assert.equal(c.timers.size,0);
});
test('foreign attempt and delayed selection response cannot be consumed as verification',async()=>{
 for(const operation of ['attempt-other/verify','attempt-a/measure']){const c=clock(),values:LiveFeedSnapshot[]=[];
  const close=subscribeLiveFeed({binding:liveFeedBinding('wf',{...node,engineState:'verifying'}),...c,onValue:v=>values.push(v),read:async()=>page([point(1,operation)])});await settle();assert.equal(values.at(-1)?.buffer.points.length,0);assert.equal(values.at(-1)?.status,'reconnecting');close();
 }
});
test('timeout aborts owned read and preserves reconnect behavior, never writes',async()=>{
 const c=clock(),values:LiveFeedSnapshot[]=[];let signal!:AbortSignal;
 const close=subscribeLiveFeed({binding:liveFeedBinding('wf',node),...c,onValue:v=>values.push(v),read:(_a,_o,s)=>{signal=s;return new Promise((_r,reject)=>s.addEventListener('abort',()=>reject(Error('aborted'))));}});
 c.fire(10000);await settle();assert.equal(signal.aborted,true);assert.equal(values.at(-1)?.error,'实时采集摘要请求超时');assert.equal(values.at(-1)?.status,'reconnecting');close();assert.equal(c.timers.size,0);
});
test('default latest cursor is taken from the whole operation, independent of amplitude order or group pages',()=>{
 const points=[point(2),{...point(9),capture:10},point(1)];assert.equal(newestLivePoint(points)?.cursor,9);assert.equal(newestLivePoint([]),undefined);
});
test('aborted node with no operation closes after one readonly result and legacy identity stays unknown',async()=>{
 const c=clock(),values:LiveFeedSnapshot[]=[];const binding=liveFeedBinding('wf',{id:'old'} as any,true);
 const close=subscribeLiveFeed({binding,...c,onValue:v=>values.push(v),read:async()=>page([],{operationId:null,pending:true})});await settle();assert.equal(values.at(-1)?.status,'terminal');assert.equal(c.timers.size,0);assert.equal(liveFeedScope(binding,null).phase,'unknown');close();
});
test('shared node detail supplies only the exact attempt and real execution adapter, never another phase or base fallback',()=>{
 const wf:any={id:'wf',adapterId:'base-v3',adapterProfileHash:'base-sha'},n:any={...node,resourceId:'Q11',procedureId:'sq_rabi_amplitude'};
 const a:any={id:n.latestAttemptId,nodeId:n.id,operationId:n.latestAttemptId+'/measure',parameters:{drive_length_s:375e-9}};
 const snapshot:any={workflowId:wf.id,nodeId:n.id,value:{node:n,attempts:[a]}};
 const got=blueprintAttemptContext(wf,n,snapshot);assert.equal(got.attempt,a);assert.equal(got.adapterId,'base-v3');
 for(const bad of [{...snapshot,workflowId:'other'},{...snapshot,nodeId:'other'},{...snapshot,value:{...snapshot.value,node:{...n,latestAttemptId:'other'}}}])assert.deepEqual(blueprintAttemptContext(wf,n,bad),{});
 assert.deepEqual(blueprintAttemptContext(wf,{...n,engineState:'verifying'},snapshot),{});
 a.executionBinding={schema:'qcal-smart-attempt-execution-binding/1',workflowId:'wf',nodeId:n.id,attemptId:a.id,resourceId:'Q11',procedureId:n.procedureId,baseAdapterId:'base-v3',baseAdapterProfileHash:'base-sha',selectionOperationId:a.operationId,verificationOperationId:a.id+'/verify',adapterId:'smart16',adapterProfileHash:'actual-sha'};
 assert.equal(blueprintAttemptContext(wf,n,snapshot).adapterId,'smart16');a.executionBinding.workflowId='foreign';assert.equal(blueprintAttemptContext(wf,n,snapshot).adapterId,undefined);assert.equal(blueprintAttemptContext(wf,n,snapshot).attempt,a);
});
