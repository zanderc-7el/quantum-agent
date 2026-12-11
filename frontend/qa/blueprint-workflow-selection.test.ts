import test from 'node:test';
import assert from 'node:assert/strict';
import {alternativeBlueprintRecording,blueprintLinkedId,blueprintRecordedNode,blueprintRouteUrl,blueprintStorageKey,nodeHasAcquiredPoints,selectedBlueprintWorkflow,suggestedBlueprint} from '../src/lib/blueprintWorkflowSelection.ts';
import type {ExperimentNode,Workflow} from '../src/types.ts';
const stub=(id:string,state:Workflow['status'],rows=0)=>{
 const attempt=id+'-attempt',n={id:'Q11:s02_qubit_frequency',resourceId:'Q11',status:state==='running'?'running':'attention',
 latestAttemptId:attempt,engineState:state==='running'?'acquiring':'execution_failed',
 ...(rows?{telemetry:{controllerAttemptId:attempt,controllerOperationId:attempt+'/measure',completedRows:rows,totalRows:648}}:{})} as ExperimentNode;
 return {id,name:id,status:state,mode:'real',currentNodeId:n.id,nodes:[n]} as Workflow;
};
const empty=stub('wf-c86d30fd81714420908722556e77e033','paused'),stored=stub('wf-6d6e27baed784a9b9fed21bc8241e93e','failed',648);
test('fresh blueprint skips the zero-point paused item in the Nov 27 catalog and opens the Q11 task with 648 confirmed rows',()=>{
 assert.equal(suggestedBlueprint([empty,stored]),stored);
 assert.equal(selectedBlueprintWorkflow([empty,stored],null,'','',''),stored);
});
test('live acquisition wins when the user has not selected a task; the current node must be in a real acquiring phase',()=>{
 const running=stub('live','running');assert.equal(suggestedBlueprint([empty,stored,running]),running);
 for(const change of [{...running,mode:'replay' as const},{...running,nodes:[{...running.nodes[0],engineState:'deciding'}]}])
 assert.equal(suggestedBlueprint([empty,stored,change]),stored);
});
test('deep link, explicit current selection, project memory and frozen fallback in priority order',()=>{
 const live=stub('live','running'),rows=[empty,stored,live];
 assert.equal(selectedBlueprintWorkflow(rows,empty.id,stored.id,live.id,''),empty);
 assert.equal(selectedBlueprintWorkflow(rows,null,empty.id,stored.id,''),empty);
 assert.equal(selectedBlueprintWorkflow(rows,null,'',empty.id,stored.id),empty);
 assert.equal(selectedBlueprintWorkflow(rows,null,'','',stored.id),stored);
 assert.equal(selectedBlueprintWorkflow(rows,'unknown',stored.id,stored.id,''),undefined);
 assert.equal(selectedBlueprintWorkflow(rows,null,'old','deleted','expired'),live);
 assert.notEqual(blueprintStorageKey('a:D:/one'),blueprintStorageKey('a:D:/two'));
});
test('a previous attempt, replayed result, malformed counts and fit-only curves cannot make an empty task a measured alternative',()=>{
 const n=stored.nodes[0],t=n.telemetry!;
 for(const telemetry of [{...t,controllerAttemptId:'previous'},{...t,controllerOperationId:'other/measure'},{...t,completedRows:0},{...t,totalRows:1},{...t,completedRows:NaN}]){
 assert.equal(nodeHasAcquiredPoints({...n,telemetry}),false);}
 const result={dataKind:'real',sourceRunId:n.latestAttemptId+'/measure',series:[{name:'capture',x:[1],y:[2]}]} as ExperimentNode['result'];
 assert.equal(nodeHasAcquiredPoints({...n,telemetry:undefined,result}),true);
 for(const delta of [{sourceRunId:'previous/verify'},{dataKind:'historical'},{series:[{name:'fit',fit:true,x:[1],y:[2]}]},{series:[{name:'incomplete',x:[1],y:[]}]}])
 assert.equal(nodeHasAcquiredPoints({...n,telemetry:undefined,result:{...result,...delta} as ExperimentNode['result']}),false);
 assert.equal(blueprintRecordedNode({...stored,mode:'replay'}),undefined);
});
test('empty task links to explicit recorded workflow/node, preferring a recorded node on the task already open',()=>{
 assert.deepEqual(alternativeBlueprintRecording([empty,stored],empty,empty.nodes[0]),{workflow:stored,node:stored.nodes[0]});
 assert.equal(alternativeBlueprintRecording([empty],empty,empty.nodes[0]),undefined);
 const own={...empty,nodes:[empty.nodes[0],{...stored.nodes[0],id:'power'}]};
 assert.deepEqual(alternativeBlueprintRecording([stored,own],own,own.nodes[0]),{workflow:own,node:own.nodes[1]});
 assert.equal(alternativeBlueprintRecording([stored],stored,stored.nodes[0]),undefined);
});
test('blueprint links round-trip exact authorized ID, clear when leaving, and preserve unrelated query and old science hash',()=>{
 const from='http://127.0.0.1:8765/?theme=dark&workflow=older#science';
 const link=blueprintRouteUrl(from,'blueprint','#blueprint',stored.id),u=new URL(link,from);
 assert.equal(blueprintLinkedId('blueprint',u.search),stored.id);
 assert.equal(blueprintLinkedId('science',u.search),null);assert.equal(blueprintLinkedId('manual',u.search),null);
 const sc=blueprintRouteUrl(u.href,'science','#science?workflow=x&node=y&attempt=z');assert.equal(sc,'/?theme=dark#science?workflow=x&node=y&attempt=z');
 assert.equal(blueprintRouteUrl(u.href,'blueprint','#blueprint',empty.id),'/?theme=dark&workflow='+empty.id+'#blueprint');
 assert.equal(blueprintLinkedId('blueprint','?workflow='),'');
});
test('leaving the schematic or opening a node drops panel parameters and keeps unrelated query values',()=>{
 const url='http://station/?scienceTab=schematic&theme=dark#science';
 assert.equal(blueprintRouteUrl(url,'manual','#manual'),'/?theme=dark#manual');
 const source='#science?workflow=w&node=n&attempt=a';
 assert.equal(blueprintRouteUrl(url,'science',source),'/?theme=dark'+source);
});
