import type {ExperimentNode,Workflow} from '../types.ts';

export type StationLine = 'drive'|'excite'|'receive'|'coupler'|'pump'|'bias';
export const lineNames:Record<StationLine,string> = {
  drive:'XY 驱动',excite:'读出激励',receive:'读出回传',coupler:'C 耦合控制',pump:'泵浦',bias:'Z / Flux 偏置',
};
const readout = new Set(['ro_resonator_survey','ro_power_shift']);
const driven = new Set(['sq_spectroscopy','sq_rabi_amplitude','sq_rabi_frequency','sq_rabi_time','sq_t1',
  'sq_cpmg','sq_ramsey','sq_echo','sq_rb','sq_allxy','ro_iq01','ro_optimize','ro_optimize_frequency','ro_s21_ge',
  'sq_shape_rabi_amplitude_repeat5','sq_shape_rabi_amplitude','sq_shape_half_verify','sq_drag_scan','sq_drag_half_scan',
  'sq_drag_irb','sq_shelve_spectrum12','sq_shelve_rabi12','sq_shelve_readout_compare']);

export function procedureLines(procedure?:string):StationLine[] {
  if(procedure==='sq_flux_point_recheck') return ['bias','drive','excite','receive'];
  if(procedure==='ro_flux_scan') return ['bias','excite','receive'];
  if(readout.has(procedure??'')) return ['excite','receive'];
  if(driven.has(procedure??'')) return ['drive','excite','receive'];
  return [];
}
export interface StationFrame {
  node?:ExperimentNode; lines:StationLine[]; mode:'idle'|'preview'|'planned'|'acquiring'|'analysis'|'offline';
  label:string; row?:number; total?:number; controls?:'execute'|'analyze';
}
export function stationFrame(workflow?:Workflow,selected?:ExperimentNode,connected=false):StationFrame {
  if(!workflow) return {mode:'idle',label:'系统原理图',lines:[]};
  const current=workflow.nodes.find(n=>n.id===workflow.currentNodeId);
  const running=workflow.mode==='real'&&workflow.status==='running';
  const node=running?current:(selected??current);
  const lines=procedureLines(node?.procedureId);
  if(!node) return {mode:'idle',label:'等待实验步骤',lines:[]};
  if(!running) return {node,lines,mode:'preview',label:workflow.mode==='replay'?'历史步骤示意':'步骤示意'};
  if(!connected) return {node,mode:'offline',label:'等待状态同步',lines:[]};
  const stage=node.engineState;
  if(node.status!=='running'||!['acquiring','verifying'].includes(stage??'')||
      !['acquiring','verifying'].includes(workflow.engineState??'')) {
    return {node,lines:[],mode:'idle',label:'等待采集'};
  }
  const t=node.telemetry;
  const expected=node.latestAttemptId+'/'+(stage==='verifying'?'verify':'measure');
  if(!node.latestAttemptId||!t||t.controllerAttemptId!==node.latestAttemptId||t.controllerOperationId!==expected)
    return {node,mode:'planned',label:'等待本次采集回执',lines:[],controls:'execute'};
  if(t.event==='acquisition_complete') return {node,mode:'analysis',label:'采集结束 · 结果处理',lines:[],controls:'analyze'};
  if(!['row_acquired','point_acquired','block_acquired','capture_block','row_set'].includes(String(t.event)))
    return {node,mode:'planned',label:'等待采集点',lines:[],controls:'execute'};
  const axes=(t.currentAxes as {axes?:Record<string,unknown>}|undefined)?.axes??{};
  const noDrive=['off','ground'].includes(String(axes['exp.cir.default']))||axes['cfg.Q1.gate.U_gates.pi_amp']===0||axes['cfg.Q1.gate.U_gates.pi_len']===0;
  return {node,mode:'acquiring',label:stage==='verifying'?'独立复测中':'采集中',controls:'execute',
    lines:noDrive?lines.filter(l=>l!=='drive'):lines,row:t.completedRows??t.rowNumber,total:t.totalRows};
}

export type StationPorts = Partial<Record<StationLine,{pair:[number,number];physical:boolean}>>;
export interface BoundStation {workflowId:string;machine:string;deploymentVersionId?:string|null;routes:Record<string,StationPorts>}

export interface DemoStationRoutes {
  workflowId: string;
  deploymentVersionId: string | null;
  routes: Record<string, Pick<StationPorts, 'drive' | 'excite' | 'receive'>>;
}

/** Share the bound signal ports with the customer tab, independently of any instrument I/O. */
export function demoStationRoutes(station: BoundStation, workflowId: string, version: string | null): DemoStationRoutes | undefined {
  if (station?.workflowId !== workflowId || (station.deploymentVersionId ?? null) !== version || !station.routes) return;
  const routes: DemoStationRoutes['routes'] = Object.create(null);
  for (const [resourceId, ports] of Object.entries(station.routes)) {
    const allowed: StationPorts = {};
    for (const role of ['drive', 'excite', 'receive'] as const) {
      const port = ports?.[role];
      if (!port || typeof port.physical !== 'boolean' || !Array.isArray(port.pair) || port.pair.length !== 2 ||
          !port.pair.every(channel => Number.isSafeInteger(channel) && channel >= 0)) continue;
      allowed[role] = { physical: port.physical, pair: [port.pair[0], port.pair[1]] };
    }
    routes[resourceId] = allowed;
  }
  return { workflowId, deploymentVersionId: version, routes };
}


// Only map a named and directionally consistent role. An arbitrary cable label
// or a port number does not identify a path on the reference drawing.
export function drawingLine(path:{label:string;direction:string}):StationLine|undefined {
  if(path.direction==='input'&&/(?:read\s*out|读出(?:回传|采集)|ADC\s*输入)/i.test(path.label))return 'receive';
  if(path.direction!=='output')return;
  if(/(?:read\s*in|读出(?:激励|输出)|读取激励)/i.test(path.label))return 'excite';
  if(/(?:\bXY\b|XY驱动|比特驱动)/i.test(path.label))return 'drive';
  if(/(?:pump|泵浦)/i.test(path.label))return 'pump';
  if(/(?:可调耦合|耦合控制)/.test(path.label))return 'coupler';
}
