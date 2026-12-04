import test from 'node:test';
import assert from 'node:assert/strict';
import {procedureLines,stationFrame,drawingLine,demoStationRoutes, type BoundStation} from '../src/lib/stationActivity.ts';
import type {ExperimentNode,Workflow} from '../src/types.ts';

const cavity={id:'survey',label:'扫腔',procedureId:'ro_resonator_survey',status:'success'} as ExperimentNode;
const rabi={id:'rabi',label:'幅度 Rabi',procedureId:'sq_rabi_amplitude',status:'running',
  latestAttemptId:'a1',engineState:'acquiring',
  telemetry:{controllerAttemptId:'a1',controllerOperationId:'a1/measure',event:'row_acquired',completedRows:2,totalRows:30}} as ExperimentNode;
const run={mode:'real',status:'running',currentNodeId:'rabi',nodes:[cavity,rabi],engineState:'acquiring'} as Workflow;
test('current step follows the workflow and changes routes when returning to readout',()=>{
  assert.deepEqual(stationFrame(run,cavity,true).lines,['drive','excite','receive']);
  const repeat={...rabi,...{id:'survey',procedureId:cavity.procedureId}};
  const next=stationFrame({...run,currentNodeId:'survey',nodes:[repeat,rabi]},rabi,true);
  assert.deepEqual([next.label,next.lines,next.row],['采集中',['excite','receive'],2]);
  assert.equal(stationFrame({...run,status:'paused'},cavity,true).mode,'preview');
  assert.equal(stationFrame({...run,mode:'replay'},rabi,true).mode,'preview');
  assert.equal(stationFrame({...run,currentNodeId:undefined},rabi,true).mode,'idle');
});
test('disconnect, pending verification, completed capture and software waits clear active lines',()=>{
  assert.deepEqual(stationFrame(run,rabi,false).lines,[]);
  assert.deepEqual(stationFrame({...run,engineState:'waiting_hardware'},rabi,true).lines,[]);
  assert.deepEqual(stationFrame({...run,nodes:[{...rabi,engineState:'verifying'}]},rabi,true).lines,[]);
  assert.deepEqual(stationFrame({...run,nodes:[{...rabi,telemetry:{...rabi.telemetry,event:'acquisition_complete'}}]},rabi,true).controls,'analyze');
  const verify={...rabi,engineState:'verifying',telemetry:{...rabi.telemetry,controllerOperationId:'a1/verify'}};
  assert.equal(stationFrame({...run,nodes:[verify]},undefined,true).label,'独立复测中');
});
test('row-level ground/off settings and unsupported methods do not activate a drive',()=>{
  const off={...rabi,telemetry:{...rabi.telemetry,currentAxes:{axes:{'exp.cir.default':'off'}}}};
  assert.deepEqual(stationFrame({...run,nodes:[off]},undefined,true).lines,['excite','receive']);
  assert.deepEqual(procedureLines('unknown'),[]);
  assert.deepEqual(procedureLines('ro_flux_scan'),['bias','excite','receive']);
  assert.equal(drawingLine({label:'Read out 4 路',direction:'input'}),'receive');
  assert.equal(drawingLine({label:'Read out 4 路',direction:'output'}),undefined);
  assert.equal(drawingLine({label:'待核对线 4',direction:'bidirectional'}),undefined);
});

test('customer projection binds the task and wiring version and limits the data to signal ports', () => {
  const route = {
    workflowId: 'w#1', machine: '8', deploymentVersionId: 'v1',
    routes: { Q11: {
      drive: { pair: [0, 0], physical: true, token: 'private' },
      excite: { pair: [0, 4], physical: false },
      receive: { pair: [1, -1], physical: true },
      bias: { pair: [2, 4], physical: true },
    } }
  } as unknown as BoundStation;
  const clean = demoStationRoutes(route, 'w#1', 'v1')!;
  assert.deepEqual(Object.keys(clean).sort(), ['deploymentVersionId','routes','workflowId']);
  assert.deepEqual(clean.routes.Q11, { drive: { pair: [0, 0], physical: true }, excite: { pair: [0, 4], physical: false } });
  assert.equal(demoStationRoutes(route, 'other', 'v1'), undefined);
  assert.equal(demoStationRoutes(route, 'w#1', 'v2'), undefined);
  assert.equal(demoStationRoutes({...route, deploymentVersionId:null}, 'w#1', null)?.deploymentVersionId, null);
});
