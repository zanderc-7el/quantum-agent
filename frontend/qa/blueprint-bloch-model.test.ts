import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync,readFileSync} from 'node:fs';
import {deriveBlueprintBlochModel,deriveBlueprintBlochModelForAttempt} from '../src/lib/blueprintBlochModel.ts';
const fixtureUrl=new URL('./fixtures/blueprint-bloch-model-real.json',import.meta.url);
const fixture=existsSync(fixtureUrl)?JSON.parse(readFileSync(fixtureUrl,'utf8')):null;
const fixtureTest=fixture?test:(name:string,fn:()=>unknown)=>test(name,{skip:'Private local fixture is not included in the source export'},fn);
const get=(method:string,stage='selection')=>structuredClone(fixture?.cases.find((c:any)=>c.input.procedureId===method&&c.stage===stage));
const near=(a:number,b:number,tol=1e-10)=>assert.ok(Math.abs(a-b)<tol,`${a} != ${b}`);

fixtureTest('54 real archived points: native pulse starts and finite DC widths agree without using IQ as probability',()=>{
 assert.equal(fixture.replayOnly,true);assert.equal(fixture.cases.length,54);
 for(const c of fixture.cases){
  const before=JSON.stringify(c),m=deriveBlueprintBlochModel(c.input);assert.equal(m.available,true,JSON.stringify([c.input.procedureId,m]));if(!m.available)continue;
  const pulses=m.sequence.filter(s=>s.kind==='pulse'),native=c.expectedNativeTiming.filter((p:any)=>p.pulse.includes('XY'));
  assert.equal(pulses.length,native.length);
  for(let k=0;k<pulses.length;k++){near(pulses[k].startNs,native[k].start_s*1e9,1e-7);near(pulses[k].durationNs,native[k].duration_s*1e9,1e-7);}
  assert.equal(m.measuredState,false);assert.equal(m.physicalAccepted,false);assert.equal(m.kind,'ideal_sequence_model');
  near(Math.hypot(m.vector.x,m.vector.y,m.vector.z),1);near(m.modelP1,(1-m.vector.z)/2);
  for(const f of m.trajectory){near(Math.hypot(f.x,f.y,f.z),1);assert.ok(Number.isFinite(f.timeNs));}
  assert.equal(JSON.stringify(c),before);
 }
});
fixtureTest('real Ramsey negative virtual Z changes last physical drive phase, not an invented free detuning',()=>{
 const c=get('sq_ramsey'),m=deriveBlueprintBlochModel(c.input);assert.ok(m.available);if(!m.available)return;
 const phi=-c.input.point.axes['exp.cir.main.phase.params'];near(m.terminalDrivePhaseRad!,phi);
 near(m.vector.x,-Math.cos(phi)*Math.sin(phi));near(m.vector.y,-(Math.sin(phi)**2));near(m.vector.z,-Math.cos(phi));
 near(m.modelP1,(1+Math.cos(phi))/2);near(m.waitS,2.04e-6);near(m.sequence[0].envelopeNs!,178);
 const changed=structuredClone(c.input);changed.point.meanI=1000;changed.point.meanQ=-999;
 assert.deepEqual(deriveBlueprintBlochModel(changed),m,'Measured IQ cannot rotate the ideal model or set P1');
});
fixtureTest('native Echo uses X while actual CPMG uses Y, exact N and individual gaps',()=>{
 const e=deriveBlueprintBlochModel(get('sq_echo').input),c=deriveBlueprintBlochModel(get('sq_cpmg').input);
 assert.ok(e.available&&c.available);if(!e.available||!c.available)return;
 assert.equal(e.sequence.filter(s=>s.angleRad===Math.PI)[0].phaseRad,0);
 const refocus=c.sequence.filter(s=>s.angleRad===Math.PI);assert.equal(refocus.length,2);assert.ok(refocus.every(p=>p.phaseRad===Math.PI/2));
 near(c.waitS,17e-6);assert.deepEqual(c.sequence.filter(s=>s.kind==='wait').map(s=>s.durationNs),[4250,8500,4250]);
 assert.notEqual(get('sq_cpmg').attemptQuality.status,'passed');assert.equal(c.physicalAccepted,false);
});
fixtureTest('readout labels describe ideal preparation only; T1 does not invent measured relaxation',()=>{
 const g=get('ro_iq01').input;const mg=deriveBlueprintBlochModel(g);assert.ok(mg.available);if(!mg.available)return;near(mg.vector.z,1);
 const e=structuredClone(g);e.point.axes['exp.cir.default']='excited';const me=deriveBlueprintBlochModel(e);assert.ok(me.available);if(me.available)near(me.vector.z,-1);
 const t=deriveBlueprintBlochModel(get('sq_t1').input);assert.ok(t.available);if(t.available){near(t.vector.z,-1);assert.match(t.assumptions.join(' '),/无耗散/);}
});
fixtureTest('zero wait preserves ordered pulses and buffers; bounded CPMG16 stays finite',()=>{
 const c=get('sq_cpmg').input;c.parameters.pi_pulses=16;c.point.baseIndex=0;c.source.baseIndex=0;
 c.point.axes={'exp.cir.main.wait_a.params':0,...Object.fromEntries(Array.from({length:16},(_,i)=>[`exp.cir.main.wait_${i}.params`,0]))};
 const m=deriveBlueprintBlochModel(c);assert.ok(m.available);if(!m.available)return;
 assert.equal(m.sequence.filter(s=>s.kind==='pulse').length,18);assert.ok(m.trajectory.length<400);
 assert.ok(m.trajectory.every((f,i)=>i===0||f.timeNs>=m.trajectory[i-1].timeNs));
 c.parameters.pi_pulses=17;assert.equal(deriveBlueprintBlochModel(c).available,false);
});
fixtureTest('unknown versions, foreign operation, unproved calibration, axes and phase fail closed',()=>{
 const base=get('sq_ramsey').input;
 const edits=[(x:any)=>x.adapterProfileHash='0'.repeat(64),(x:any)=>x.adapterId='arclight-configurable',
  (x:any)=>x.source.attemptId='different',(x:any)=>x.source.resourceId='Q12',(x:any)=>x.source.jobId='old',
  (x:any)=>x.point.operationId=x.source.attemptId+'/verify',(x:any)=>x.parameters.pulse_compatibility='unknown',
  (x:any)=>x.parameters.half_pi_amp=.1,(x:any)=>delete x.point.axes['exp.cir.main.phase.params'],
  (x:any)=>x.point.axes['exp.cir.main.phase.params']*=-1,(x:any)=>x.point.axes['unrecognized']=1,
  (x:any)=>x.parameters.stop_s=8e-6,(x:any)=>x.parameters.rotation_hz=NaN,
  (x:any)=>x.procedureId='sq_rabi_amplitude',(x:any)=>x.procedureId='sq_rabi_time',(x:any)=>x.procedureId='sq_spectroscopy'];
 for(const change of edits){const x=structuredClone(base);change(x);assert.equal(deriveBlueprintBlochModel(x).available,false);}
});
fixtureTest('ForAttempt rejects another attempt, duplicate points and pending verify without its own parameters',()=>{
 const c=get('sq_ramsey').input;const at={id:c.source.attemptId,nodeId:c.source.nodeId,mode:'real',procedureId:c.procedureId,parameters:c.parameters};
 const live={buffer:{points:[c.point]}};const run=(s=c.source,l=live,a:any=at)=>deriveBlueprintBlochModelForAttempt(s,l,a,c.adapterId,c.adapterProfileHash);
 assert.equal(run().available,true);assert.equal(run(c.source,live,{...at,id:'other'}).available,false);
 assert.equal(run(c.source,{buffer:{points:[c.point,c.point]}}).available,false);
 const v=get('sq_ramsey','verification').input,vl={buffer:{points:[v.point]}};
 assert.equal(run(v.source,vl).available,false);
 const vr={...at,result:{parameters:v.parameters,provenance:{operationId:v.source.operationId}}};assert.equal(run(v.source,vl,vr).available,true);
 vr.result.provenance.operationId=c.source.operationId;assert.equal(run(v.source,vl,vr).available,false);
});
fixtureTest('versioned attempt never falls back to base workflow ID, even if base profile is audited',()=>{
 const c=get('sq_ramsey').input;const at={id:c.source.attemptId,nodeId:c.source.nodeId,mode:'real',procedureId:c.procedureId,parameters:c.parameters,
  executionBinding:{...c.source,adapterId:'arclight-private-f8-q11-smart-rabi16-v1',adapterProfileHash:'unknown'}};
 assert.equal(deriveBlueprintBlochModelForAttempt(c.source,{buffer:{points:[c.point]}},at,c.adapterId,c.adapterProfileHash).available,false);
});
