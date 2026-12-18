import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {buildSync} from 'esbuild';
import * as React from 'react';

function harness(component:string,exportName='default'){
 const compiled=buildSync({entryPoints:[fileURLToPath(new URL(`../src/components/${component}.tsx`,import.meta.url))],bundle:true,write:false,platform:'node',format:'cjs',packages:'external',loader:{'.css':'empty'}}).outputFiles[0].text;
 const slots:any[]=[];let cursor=0;const effects:(()=>void)[]=[];
 const hooks={...React,useState(initial:any){const n=cursor++;slots[n]??={value:typeof initial==='function'?initial():initial};return [slots[n].value,(value:any)=>{slots[n].value=typeof value==='function'?value(slots[n].value):value;}];},useRef(value:any){return slots[cursor++]??={current:value};},useCallback(fn:any){return fn;},useMemo(fn:any,deps:any[]){const n=cursor++;if(!slots[n]||deps.some((d,i)=>d!==slots[n].deps[i]))slots[n]={value:fn(),deps};return slots[n].value;},useEffect(fn:any,deps:any[]){const n=cursor++;if(!slots[n]||deps.some((d,i)=>d!==slots[n].deps[i])){slots[n]?.cleanup?.();slots[n]={deps};effects.push(()=>{slots[n].cleanup=fn();});}}};
 const module={exports:{} as any};const require=createRequire(import.meta.url);new Function('require','module','exports',compiled)((id:string)=>id==='react'?hooks:require(id),module,module.exports);
 return {render(props:any){cursor=0;const tree=module.exports[exportName](props);while(effects.length)effects.shift()!();return tree;},close(){for(const slot of slots)slot?.cleanup?.();}};
}
function all(tree:any):any[]{return tree&&typeof tree==='object'&&tree.props?[tree,...[tree.props.children].flat(Infinity).flatMap(all)]:[];}
function text(tree:any):string{return typeof tree==='string'||typeof tree==='number'?String(tree):tree?.props?[tree.props.children].flat(Infinity).map(text).join(''):'';}
function field(tree:any,label:string){const value=all(tree).find(x=>['input','select'].includes(x.type)&&x.props['aria-label']===label);assert.ok(value,'missing field '+label);return value.props;}
function diagram(tree:any){const value=all(tree).find(x=>x.props.topology&&typeof x.props.onSelect==='function');assert.ok(value,'missing selectable topology');return value.props;}
const q=(id:string,identityStatus='confirmed')=>({id,label:id,physicalId:'physical-'+id,identityStatus,parameters:{}});
const topology={nodes:[{resourceId:'Q1',designId:'alias',x:0,y:0},{resourceId:'Q2',x:1,y:0},{resourceId:'draft',x:2,y:0},{resourceId:'ghost',x:3,y:0}],edges:[]};
const chips=[{id:'chip',name:'机台一芯片',versions:[{id:'c1',topology,qubits:[q('Q1'),q('Q2'),q('no-coordinate'),q('draft','unresolved')]}]},{id:'other',name:'机台二芯片',versions:[{id:'c2',topology:{nodes:[{resourceId:'Q1',x:8,y:8}],edges:[]},qubits:[q('Q1')]}]}];
const deployments=[{id:'wiring',name:'草稿名称不可替代版本',versions:[{id:'d1',name:'冻结接线',machine:'测试机台二'}]}];
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const api={get:async(path:string)=>path==='/chips'?chips:path==='/deployments'?deployments:[],write:async()=>{throw new Error('no write authorized by this test');}};

test('manual creation synchronizes topology and select, rejects draft aliases, and clears same-named resources on version change',async()=>{
 const requests:any[]=[];const view=harness('ManualExperimentWorkspace');const props={gateway:{},workspaceApi:api,catalog:{manualMethods:[{procedureId:'ro_resonator_survey',label:'找腔',capability:'available'}]},workflows:[],busy:false,onBusy(){},async onCreate(input:any){requests.push(input);return {id:'draft-only',nodes:[]};},onSelectWorkflow(){},onSelectNode(){},onBlueprint(){},onParameterDirty(){}};
 let tree=view.render(props);await tick();tree=view.render(props);
 tree=view.render(props);field(tree,'手动实验芯片版本').onChange({target:{value:'c1'}});tree=view.render(props);
 field(tree,'实验对象').onChange({target:{value:'Q1'}});tree=view.render(props);assert.equal(diagram(tree).selectedResourceId,'Q1');
 diagram(tree).onSelect('Q2');tree=view.render(props);assert.equal(field(tree,'实验对象').value,'');assert.deepEqual(diagram(tree).multiple.targets.qubits,['Q1','Q2']);assert.equal(diagram(tree).selectedResourceId,'Q2');
 for(const id of ['draft','ghost','alias']){diagram(tree).onSelect(id);tree=view.render(props);assert.equal(field(tree,'实验对象').value,'');assert.deepEqual(diagram(tree).multiple.targets.qubits,['Q1','Q2']);assert.match(all(tree).find(n=>n.props.onClear).props.issue,/仅供浏览/);}
 const draftOption=all(tree).find(x=>x.type==='option'&&x.props.value==='draft');assert.equal(draftOption.props.disabled,true);
 field(tree,'实验对象').onChange({target:{value:'draft'}});tree=view.render(props);assert.equal(field(tree,'实验对象').value,'');assert.deepEqual(diagram(tree).multiple.targets.qubits,['Q1','Q2']);
 field(tree,'实验对象').onChange({target:{value:'no-coordinate'}});tree=view.render(props);assert.equal(field(tree,'实验对象').value,'no-coordinate');
 field(tree,'手动实验芯片版本').onChange({target:{value:'c2'}});tree=view.render(props);assert.equal(field(tree,'实验对象').value,'');assert.equal(diagram(tree).selectedResourceId,'');assert.equal(diagram(tree).scope,'c2');
 field(tree,'手动实验接线版本').onChange({target:{value:'d1'}});tree=view.render(props);diagram(tree).onSelect('Q1');tree=view.render(props);
 all(tree).find(n=>n.type==='button'&&text(n)==='下一步 · 选择实验').props.onClick();
 all(view.render(props)).find(n=>n.props.onChoose && 'includeProfiles' in n.props).props.onChoose({kind:'method',id:'ro_resonator_survey',label:'找腔'});
 tree=view.render(props);field(tree,'实验名称').onChange({target:{value:'只创建草稿'}});tree=view.render(props);const next=all(tree).find(x=>x.type==='button'&&text(x)==='创建草稿');assert.equal(next.props.disabled,false);next.props.onClick();await tick();assert.equal(requests.length,1);assert.deepEqual(requests[0].resourceIds,['Q1']);assert.equal(requests[0].chipVersionId,'c2');assert.equal(requests[0].deploymentVersionId,'d1');assert.equal(requests[0].machine,'测试机台二');
 view.close();
});

test('published science setup binds graph selection to this version and never fetches a draft target catalog',async()=>{
 const calls:string[]=[];const view=harness('ScienceExecutionSetup');const props={chips,deployments,name:'科学测试',disabled:false,onNameChange(){},onDraftChange(){},api:{get:async(path:string)=>{calls.push(path);if(path.startsWith('/science'))return {records:[]};const url=new URL(path,'https://fixture.invalid');return {manualMethods:[],configurationBinding:{chipVersionId:url.searchParams.get('chipVersionId'),deploymentVersionId:'d1',resourceId:url.searchParams.get('resourceId')}};}}};
 let tree=view.render(props);field(tree,'科学实验芯片版本').onChange({target:{value:'c1'}});tree=view.render(props);field(tree,'科学实验接线版本').onChange({target:{value:'d1'}});tree=view.render(props);
 diagram(tree).onSelect('draft');tree=view.render(props);await tick();assert.deepEqual(calls,[]);assert.equal(field(tree,'科学实验目标比特').value,'');
 diagram(tree).onSelect('Q2');view.render(props);await tick();tree=view.render(props);assert.equal(field(tree,'科学实验目标比特').value,'Q2');assert.equal(diagram(tree).selectedResourceId,'Q2');assert.match(calls[0],/resourceId=Q2/);
 field(tree,'科学实验目标比特').onChange({target:{value:'Q1'}});view.render(props);await tick();tree=view.render(props);assert.equal(diagram(tree).selectedResourceId,'Q1');
 field(tree,'科学实验芯片版本').onChange({target:{value:'c2'}});tree=view.render(props);assert.equal(diagram(tree).selectedResourceId,'');assert.equal(field(tree,'科学实验目标比特').value,'');
 view.close();
});

test('campaign topology adds only confirmed targets while preserving independent multi-selection',async(t)=>{
 const view=harness('WorkspaceControl','Campaigns');t.after(()=>view.close());const props={api,onOpenWorkflow(){}};
 let tree=view.render(props);await tick();tree=view.render(props);field(tree,'芯片版本').onChange({target:{value:'c1'}});tree=view.render(props);
 const checks=(t:any)=>all(t).filter(x=>x.type==='label'&&x.props.className==='wc-check');
 diagram(tree).onSelect('Q1');tree=view.render(props);diagram(tree).onSelect('Q2');tree=view.render(props);
 assert.equal(diagram(tree).selectedResourceId,undefined,'multiple targets must not masquerade as one selected resource');
 for(const id of ['Q1','Q2'])assert.equal(all(checks(tree).find(x=>text(x)===id)).find(x=>x.type==='input').props.checked,true);
 diagram(tree).onSelect('draft');tree=view.render(props);const draft=all(checks(tree).find(x=>text(x).startsWith('draft'))).find(x=>x.type==='input');assert.equal(draft.props.checked,false);assert.equal(draft.props.disabled,true);
 field(tree,'芯片版本').onChange({target:{value:'c2'}});tree=view.render(props);assert.equal(all(checks(tree)[0]).find(x=>x.type==='input').props.checked,false);
 view.close();
});

test('a persistent group projects to independent Rabi and T1 drafts with separate inputs and receipt-safe retries', async t => {
  const view = harness('ManualExperimentWorkspace');
  t.after(() => view.close());
  const pair = {id:'E12',from:'Q1',to:'Q2',kind:'coupling',source:'drawing',confirmation:'confirmed',couplerId:'C12'};
  const chip = {...chips[0], versions:[{...chips[0].versions[0],topology:{...topology,edges:[pair]}}]};
  const bounds = {amp_start:{min:0,max:1},amp_stop:{min:0,max:1},drive_length_s:{min:1e-9,max:1e-6},shots:{min:1,max:2000},points:{min:2,max:161}};
  const methods = ['sq_rabi_amplitude','sq_t1'].map(id => ({procedureId:id,label:id,capability:'available',parameterBounds:bounds}));
  const requests:any[] = [], selected:string[] = [], locks:boolean[] = [];
  const props = {
    workspaceApi:{get:async(path:string)=>path==='/chips'?[chip]:deployments},catalog:{manualMethods:methods},workflows:[],busy:false,
    onCreate:async(input:any)=>{
      requests.push(input);
      if(requests.length===2){input.manualParameters.shots=1;throw Error('lost Q2 receipt');}
      return {id:'draft-'+input.target,nodes:[]};
    },
    onCreationLock:(v:boolean)=>locks.push(v),onSelectWorkflow:(id:string)=>selected.push(id),
    onAction(){assert.fail('creating a batch must not run any step');},onParameterDirty(){},
  };
  const render = () => view.render(props);
  const click = (label:string) => all(render()).find(e=>e.type==='button' && text(e)===label).props.onClick();
  const choose = (choice:object) => all(render()).find(e=>e.props.onChoose).props.onChoose(choice);
  const change = (label:string,value:string) => field(render(),label).onChange({target:{value}});
  const form = () => all(render()).find(e=>e.props.procedureId && e.props.values).props;
  render(); await tick();
  change('手动实验芯片版本','c1');change('手动实验接线版本','d1');
  const multi = diagram(render()).multiple;
  multi.onPair(multi.available[0]);
  click('下一步 · 选择实验');choose({kind:'method',id:'sq_rabi_amplitude',label:'Rabi'});
  change('实验名称','Rabi');
  form().onChange({amp_start:'0.1',amp_stop:'0.9',scan_step:'0.2',drive_length_s:'80',shots:'100'});
  click('更换实验');choose({kind:'method',id:'sq_t1',label:'T1'});
  assert.deepEqual(form().values,{});
  change('实验名称','T1');form().onChange({shots:'200'});
  click('更换实验');choose({kind:'reference',name:'ReadoutFreqCouplerBias'});
  const reference=all(render()).find(e=>e.props.templateName==='ReadoutFreqCouplerBias').props;
  assert.deepEqual(reference.targets.qubits,['Q1','Q2']);
  assert.equal(reference.targets.pairs[0].coupler,'C12');
  click('更换实验');choose({kind:'method',id:'sq_rabi_amplitude',label:'Rabi'});
  assert.equal(field(render(),'实验名称').value,'Rabi');assert.equal(form().values.shots,'100');
  click('创建草稿');await tick();
  assert.deepEqual(requests.map(r=>r.resourceIds),[['Q1'],['Q2']]);
  assert.notEqual(requests[0].operationId,requests[1].operationId);
  assert.equal(all(render()).find(e=>e.props.onClear).props.disabled,true);
  assert.equal(all(render()).find(e=>e.type==='button'&&text(e)==='更换实验').props.disabled,true);
  assert.equal(locks.at(-1),true);
  click('核查创建结果');await tick();
  assert.deepEqual(requests[2],{...requests[1],manualParameters:requests[0].manualParameters});
  assert.deepEqual(selected,['draft-Q2']);
  assert.ok(requests.every(r=>r.qubits===1 && r.experiment==='single' && r.mode==='real' && r.policy==='strict'));
  assert.equal(all(render()).find(e=>e.props.onClear).props.targets.pairs[0].coupler,'C12');
  assert.equal(locks.at(-1),false);
  click('继续下一项');choose({kind:'method',id:'sq_t1',label:'T1'});
  assert.equal(form().values.shots,'200');
  assert.equal(field(render(),'实验名称').value,'T1');
});

test('one shared setup retains published targets when switching modes, and separates replay and the Agent', async () => {
 const view=harness('ManualExperimentWorkspace');
 const reads:string[]=[]; let asked=0;
 const stamp=(entityId:string)=>({entityId, publishedAt:'2026-12-17',digest:'b'.repeat(64)});
 const cv={...chips[0].versions[0],...stamp('chip')};
 const dv={...deployments[0].versions[0],...stamp('wiring'),wiringConfirmed:true,routes:{Q1:{},Q2:{}}};
 const workspaceApi={get:async(path:string)=>{
   reads.push(path);
   return path==='/chips'?[{...chips[0],versions:[cv]}]:[{...deployments[0],versions:[dv]}];
 }};
 const fail=()=>assert.fail('choosing an object or switching modes must not submit a workflow');
 const props={gateway:{},workspaceApi,workflowOpenToken:0,workflows:[],busy:false,
   catalog:{resources:[q('Q1'),q('Q2')],capabilities:{resources:['Q1']}},
   launch:{onCreate:fail,onSmartStart:fail,onAgent(){asked++},onBack(){}},onAction:fail,onCreate:fail};
 const render=()=>view.render(props);
 const change=(name:string,value:string)=>field(render(),name).onChange({target:{value}});
 const button=(name:string)=>all(render()).find(n=>n.type==='button'&&text(n)===name)!.props;
 const plan=()=>all(render()).find(n=>n.type?.name==='WorkflowCreationForm')?.props;
 const bar=()=>all(render()).find(n=>n.type?.name==='ManualTargetBar').props;
 const forward='下一步 · 确认计划';
 render();await tick();
 button('智能实验').onClick();
 button('直接向总 Agent 描述目标').onClick();
 assert.equal(asked,1);
 assert.deepEqual(bar().targets.qubits,['Q1']);
 button('手动实验').onClick();
 change('实验对象','Q11');
 button('智能实验').onClick();
 assert.equal(button(forward).disabled,true);
 assert.match(bar().issue,/示例/);
 button('手动实验').onClick();
 change('手动实验芯片版本','c1');
 diagram(render()).onSelect('Q2');
 button('智能实验').onClick();
 assert.equal(button(forward).disabled,true);
 change('接线版本','d1');
 button(forward).onClick();
 assert.deepEqual(plan().form.resourceIds,['Q2']);
 assert.equal(plan().form.deploymentVersionId,'d1');
 assert.equal(plan().form.machine,dv.machine);
 assert.ok(!all(render()).some(n=>n.type?.name==='ChipTopology'));
 plan().onChange({...plan().form,coverage:'main',policy:'strict'});
 bar().onEdit();
 change('运行方式','replay');
 assert.deepEqual(bar().targets.qubits,[]);
 change('实验对象','Q1');
 button(forward).onClick();
 assert.equal(plan().form.chipVersionId,undefined);
 plan().onChange({...plan().form,name:'回放'});
 bar().onEdit();change('运行方式','real');
 button(forward).onClick();
 assert.equal(plan().form.policy,'strict');
 assert.equal(plan().form.coverage,'main');
 bar().onEdit();button('手动实验').onClick();
 assert.equal(field(render(),'手动实验芯片版本').value,'c1');
 assert.equal(field(render(),'手动实验接线版本').value,'d1');
 assert.equal(field(render(),'实验对象').value,'Q2');
 assert.deepEqual(reads,['/chips','/deployments']);
 view.close();
});
