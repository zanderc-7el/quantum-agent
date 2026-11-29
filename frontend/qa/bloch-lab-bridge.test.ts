import test from 'node:test';import assert from 'node:assert/strict';import {existsSync,readFileSync} from 'node:fs';
import {BLOCH_BRIDGE_SCHEMA,blochRecordPayload,checkedLabState,readLabSnapshots,scopedBlochRecord,snapshotStorageKey,validLabMessage,writeLabSnapshots} from '../src/lib/blochLabBridge.ts';
import type {LabScope,LocalBlochSnapshot} from '../src/lib/blochLabBridge.ts';
const fixtureUrl=new URL('./fixtures/bloch-historical-records.json',import.meta.url);
const fixtureAvailable=existsSync(fixtureUrl);
const fixtureOptions={skip:!fixtureAvailable&&'Private regression fixture excluded from source release'};
const records=fixtureAvailable?JSON.parse(readFileSync(fixtureUrl,'utf8')).records:[];
const cpmg=records.find((r:any)=>r.result.procedureId==='sq_cpmg');const scope:LabScope={workflowId:cpmg?.scope?.workflowId??'fixture-workflow',resourceIds:['Q11']};
test('actual failed CPMG source keeps exact ADC axes, native status, N2 and phase separate from model',fixtureOptions,()=>{
 const before=JSON.stringify(cpmg),value=blochRecordPayload(cpmg,scope);
 assert.equal(value.source.type,'acquisition');assert.equal(value.source.quality.status,'failed');assert.equal(value.source.physicalAcceptance,false);
 assert.deepEqual(value.rawObservation.axis,cpmg.result.axes.x);assert.deepEqual(value.rawObservation.series,cpmg.result.sourceSeries??cpmg.result.series);
 assert.equal(value.modelInput.piPulses,2);assert.equal(value.modelInput.analysisPhaseHz,0);assert.equal(value.modelInput.detuningHz,0);
 assert.equal(value.source.probabilityCalibration,'not_provided');assert.ok(value.source.provenance.missingFields.some((s:string)=>s.includes('T₂')));
 assert.equal(value.modelInput.t2Ns,30000);assert.equal(JSON.stringify(cpmg),before);
});
test('scope, resource, incomplete source and reference cross-links fail before any frame message',fixtureOptions,()=>{
 for(const damage of [{scope:{...cpmg.scope,workflowId:'other'}},{scope:{...cpmg.scope,resourceId:'Q18'}},{summary:true},{reference:{...cpmg.reference,workflowId:'other'}}])assert.throws(()=>blochRecordPayload({...cpmg,...damage},scope));
 assert.equal(scopedBlochRecord({...cpmg,kind:'predistortion'},scope),false);
 const damaged={...cpmg,evidenceIntact:false};assert.equal(blochRecordPayload(damaged,scope).modelInput,null);
});
test('old saved bloch inputs and model result retain their own version and never become measured observations',fixtureOptions,()=>{
 const record={id:'TEST_ONLY-old-model',kind:'bloch',scope:cpmg.scope,input:{sequence:'echo',durationNs:20000,detuningHz:25000},result:{modelVersion:'old-model',dataKind:'simulation',trajectory:[{t:0,x:1,y:0,z:0,p1:.5}],metrics:{foo:1}}};
 const value=blochRecordPayload(record,scope);assert.deepEqual(value.modelInput,record.input);assert.equal(value.modelResult.modelVersion,'old-model');assert.equal(value.source.type,'saved_model');assert.equal(value.rawObservation,undefined);
});
test('only current frame, origin and session can acknowledge or save',()=>{
 const frame={} as Window,other={} as Window;const event={source:frame,origin:'http://localhost:1000',data:{schema:BLOCH_BRIDGE_SCHEMA,type:'snapshot-result',sessionId:'current'}};
 assert.ok(validLabMessage(event,frame,event.origin,'current'));
 assert.equal(validLabMessage({...event,source:other},frame,event.origin,'current'),false);
 assert.equal(validLabMessage({...event,origin:'https://foreign.invalid'},frame,event.origin,'current'),false);
 assert.equal(validLabMessage(event,frame,event.origin,'old'),false);
 assert.ok(validLabMessage({...event,data:{schema:BLOCH_BRIDGE_SCHEMA,type:'ready'}},frame,event.origin,'current'));
});
test('local snapshots are bounded, model-only, scope-isolated and tolerate old or corrupt browser data',()=>{
 const map=new Map<string,string>();const store={getItem:(k:string)=>map.get(k)??null,setItem:(k:string,v:string)=>{map.set(k,v);}};
 const row:LocalBlochSnapshot={id:'one',label:'TEST_ONLY',createdAt:'2026-11-27T00:00:00Z',scope,modelOnly:true,state:{page:'lab',scene:'cpmg',parameters:{piPulses:2},cursor:0}};
 writeLabSnapshots(store,scope,[row]);assert.deepEqual(readLabSnapshots(store,scope),[row]);assert.deepEqual(readLabSnapshots(store,{...scope,workflowId:'other'}),[]);
 assert.throws(()=>writeLabSnapshots(store,{...scope,workflowId:'other'},[row]));
 map.set(snapshotStorageKey(scope),'not json');assert.deepEqual(readLabSnapshots(store,scope),[]);
 for(const state of [{...row.state,parameters:{x:NaN}},{...row.state,source:{type:'acquisition'}},{...row.state,parameters:JSON.parse('{"__proto__":{"accepted":true}}')},{...row.state,circuit:Array(257).fill({})}])assert.throws(()=>checkedLabState(state));
});
