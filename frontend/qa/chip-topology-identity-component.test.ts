import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {buildSync} from 'esbuild';
import * as React from 'react';
import {examplePairs, topologyExample} from '../src/lib/topologyExamples.ts';
import type {ManualPair} from '../src/lib/manualTargetSession.ts';

// Exercise the actual component and click/keyboard handlers without an app,
// database, browser, or instrument connection.
const compiled=buildSync({entryPoints:[fileURLToPath(new URL('../src/components/ChipTopology.tsx',import.meta.url))],bundle:true,write:false,platform:'node',format:'cjs',external:['react','react/jsx-runtime'],loader:{'.css':'empty'}}).outputFiles[0].text;
const realRequire=createRequire(import.meta.url);
function harness(){
 const slots:any[]=[];let cursor=0;
 const hooks={...React,useState(initial:any){const index=cursor++;if(!(index in slots))slots[index]=initial;return [slots[index],(value:any)=>{slots[index]=typeof value==='function'?value(slots[index]):value;}];}};
 const module={exports:{} as {default:(props:any)=>any}};
 new Function('require','module','exports',compiled)((id:string)=>id==='react'?hooks:realRequire(id),module,module.exports);
 return (props:any)=>{cursor=0;return module.exports.default(props);};
}
function elements(tree:any):any[]{return tree&&typeof tree==='object'&&tree.props?[tree,...[tree.props.children].flat(Infinity).flatMap(elements)]:[];}
function text(tree:any):string{return typeof tree==='string'||typeof tree==='number'?String(tree):tree?.props?[tree.props.children].flat(Infinity).map(text).join(''):'';}
const node=(tree:any,id:string)=>elements(tree).find(e=>e.props['aria-label']===`选择比特 ${id}`);
const detail=(tree:any)=>elements(tree).find(e=>e.props.className==='cd-details');
const title=(tree:any,id:string)=>text(elements(node(tree,id)).find(e=>e.type==='title'));
const topology={nodes:[{resourceId:'Q1',designId:'D1',x:1,y:1},{resourceId:'Q2',designId:'D2',x:2,y:1}],edges:[]};
const qubit=(id:string,status?:string,physicalId?:string)=>({id,label:id,identityStatus:status,physicalId,parameters:{}});

test('imported unresolved design stays a draft identity in hover and selected details',()=>{
 const render=harness(),props={scope:'design-import',topology,qubits:[qubit('Q1','unresolved','unverified-P1')]};
 let tree=render(props);
 assert.match(title(tree,'Q1'),/设计 D1/);assert.match(title(tree,'Q1'),/草稿编号 Q1.*实测身份待核实/);assert.doesNotMatch(title(tree,'Q1'),/实测资源/);
 node(tree,'Q1').props.onClick();tree=render(props);
 assert.match(text(detail(tree)),/草稿编号 Q1.*实测身份待核实/);
 assert.match(text(detail(tree)),/物理编号（待核实）：unverified-P1/);
 assert.match(text(detail(tree)),/邻接资料待核实/);assert.doesNotMatch(text(detail(tree)),/无耦合/);
});

test('explicit confirmed physical identities retain measured resource and coupled-neighbor display',()=>{
 const render=harness(),props={scope:'confirmed',topology:{...topology,edges:[{id:'c12',from:'Q1',to:'Q2',kind:'coupling',confirmation:'confirmed',source:'verified layout'}]},qubits:[qubit('Q1','confirmed','P1'),qubit('Q2','confirmed','P2')]};
 let tree=render(props);assert.equal(title(tree,'Q1'),'设计 D1 → 实测资源 Q1');
 node(tree,'Q1').props.onClick();tree=render(props);
 assert.match(text(detail(tree)),/目标 Q1/);assert.match(text(detail(tree)),/物理编号：P1/);
 assert.match(text(detail(tree)),/已确认直接耦合比特：Q2/);assert.doesNotMatch(text(detail(tree)),/实测身份待核实/);
});

test('missing or incomplete identities do not become confirmed from a design ID or physical ID alone',()=>{
 for(const q of [undefined,qubit('Q1',undefined,'P1'),qubit('Q1','observed_resource','P1'),qubit('Q1','confirmed','   ')]){
  const render=harness(),props={scope:'draft',topology,qubits:q?[q]:[]};
  let tree=render(props);assert.match(title(tree,'Q1'),/草稿编号 Q1.*实测身份待核实/);assert.doesNotMatch(title(tree,'Q1'),/实测资源/);
  node(tree,'Q1').props.onClick();tree=render(props);assert.match(text(detail(tree)),/实测身份待核实/);
 }
});

test('design coupling remains design adjacency until both endpoint identities are confirmed',()=>{
 const render=harness(),props={scope:'layout',topology:{...topology,edges:[{id:'c12',from:'Q1',to:'Q2',kind:'coupling',confirmation:'confirmed',source:'delivery design figure 1'}]},qubits:[qubit('Q1','confirmed','P1'),qubit('Q2','unresolved')]};
 let tree=render(props);node(tree,'Q1').props.onClick();tree=render(props);
 assert.match(text(detail(tree)),/设计图已记录直接耦合编号：D2/);
 assert.doesNotMatch(text(detail(tree)),/已确认直接耦合比特：Q2/);
});

test('pending or absent coupling evidence remains unknown instead of claiming no coupling',()=>{
 for(const edges of [[],[{id:'c12',from:'Q1',to:'Q2',kind:'coupling',confirmation:'pending',source:'delivery design'}],[{id:'c12',from:'Q1',to:'Q2',kind:'coupling',confirmation:'confirmed',source:''}]]){
  const render=harness(),props={scope:'unknown-coupling',topology:{...topology,edges},qubits:[qubit('Q1','confirmed','P1'),qubit('Q2','confirmed','P2')]};
  let tree=render(props);node(tree,'Q1').props.onClick();tree=render(props);
  assert.match(text(detail(tree)),/邻接资料待核实/);assert.doesNotMatch(text(detail(tree)),/无耦合|已确认直接耦合比特：Q2/);
 }
});

test('identity labels do not change selection callbacks keyboard behavior disabled state or scope reset',()=>{
 const render=harness(),calls:string[]=[],props={scope:'draft',topology,qubits:[qubit('Q1','unresolved')],onSelect:(id:string)=>calls.push(id)};
 let tree=render(props);assert.equal(node(tree,'Q1').props['aria-disabled'],false);assert.equal(node(tree,'Q1').props.tabIndex,0);
 let prevented=false;node(tree,'Q1').props.onKeyDown({key:'Enter',preventDefault(){prevented=true;}});
 tree=render(props);assert.equal(prevented,true);assert.deepEqual(calls,['Q1']);assert.equal(node(tree,'Q1').props['aria-pressed'],true);
 tree=render({...props,disabled:true});assert.equal(node(tree,'Q2').props['aria-disabled'],true);assert.equal(node(tree,'Q2').props.tabIndex,-1);
 node(tree,'Q2').props.onClick();node(tree,'Q2').props.onKeyDown({key:' ',preventDefault(){}});assert.deepEqual(calls,['Q1']);
 tree=render({...props,scope:'another-chip'});assert.equal(detail(tree),undefined);
});

test('controlled topology follows external selection and clear without changing until the parent accepts a click',()=>{
 const render=harness(),calls:string[]=[],props={scope:'v1',topology:{...topology,edges:[{id:'c12',from:'Q1',to:'Q2',kind:'coupling',confirmation:'confirmed',source:'layout'}]},qubits:[qubit('Q1','confirmed','P1'),qubit('Q2','confirmed','P2')],selectedResourceId:'Q2',onSelect:(id:string)=>calls.push(id)};
 let tree=render(props);assert.equal(node(tree,'Q2').props['aria-pressed'],true);assert.match(node(tree,'Q1').props.className,/neighbor/);
 node(tree,'Q1').props.onClick();tree=render(props);assert.deepEqual(calls,['Q1']);assert.equal(node(tree,'Q2').props['aria-pressed'],true);
 tree=render({...props,selectedResourceId:'Q1'});assert.equal(node(tree,'Q1').props['aria-pressed'],true);assert.match(node(tree,'Q2').props.className,/neighbor/);
 tree=render({...props,selectedResourceId:''});assert.equal(detail(tree),undefined);assert.equal(node(tree,'Q1').props['aria-pressed'],false);assert.equal(node(tree,'Q2').props['aria-pressed'],false);
});

test('controlled selection never highlights an absent or unpositioned node from another version',()=>{
 const render=harness(),props={scope:'v1',topology:{...topology,nodes:[...topology.nodes,{resourceId:'Q3',x:NaN,y:2}]},qubits:[qubit('Q1','confirmed','P1')],selectedResourceId:'Q3'};
 let tree=render(props);assert.equal(detail(tree),undefined);assert.equal(node(tree,'Q3'),undefined);
 tree=render({...props,selectedResourceId:'from-old-version'});assert.equal(detail(tree),undefined);
 tree=render({...props,scope:'v2',topology:{nodes:[{resourceId:'Q8',x:1,y:1}],edges:[]},selectedResourceId:''});assert.equal(detail(tree),undefined);assert.equal(node(tree,'Q8').props['aria-pressed'],false);
});

test('historical access is an overlay, preserving buttons, selections and endpoint identity', () => {
 const render=harness(), calls:ManualPair[]=[];
 const grid=topologyExample('example:grid36')!, available=examplePairs(grid);
 const multiple={available,targets:{qubits:['Q00','Q01'],pairs:[available[0]]},onPair:(p:ManualPair)=>calls.push(p)};
 const props={scope:grid.id,example:grid,multiple};
 const tree=()=>render(props);
 const toggle=()=>elements(tree()).find(n=>n.props.role==='switch');
 assert.equal(toggle().props['aria-checked'],false);
 const controls=()=>elements(tree()).filter(n=>n.props.role==='button').map(n=>[n.props['aria-label'],n.props['aria-pressed']]);
 const initial=controls();
 assert.equal(initial.length,36+60+60);
 assert.equal(initial.filter(([,pressed])=>pressed).length,3);
 assert.ok(!elements(tree()).some(n=>n.props['data-access']));
 toggle().props.onClick();
 assert.equal(toggle().props['aria-checked'],true);
 assert.equal(elements(tree()).filter(n=>n.props['data-access']&&n.props.className?.includes('cd-node')).length,20);
 assert.equal(elements(tree()).filter(n=>n.props.className==='cd-access-edge').length,19);
 assert.deepEqual(controls(),initial);
 assert.deepEqual(calls,[]);
 const action=(name:string)=>elements(tree()).find(n=>n.props['aria-label']===name).props;
 action('选择比特对 Q00、Q01').onClick();
 action('选择耦合器 C，连接 Q00、Q01').onKeyDown({key:'Enter',preventDefault(){}});
 assert.deepEqual(calls,[{from:'Q00',to:'Q01',edgeId:available[0].edgeId},available[0]]);
 const bus=topologyExample('example:readout13')!;
 const other=elements(render({scope:bus.id,example:bus,multiple:{...multiple,available:[],targets:{qubits:[],pairs:[]}}}));
 assert.equal(other.filter(n=>n.props.role==='button').length,13);
 assert.equal(other.filter(n=>n.props.className==='cd-resonator').length,6);
 assert.ok(!other.some(n=>n.props.role==='switch'||n.props['data-access']));
 const published=elements(render({scope:'live',topology:grid.topology,qubits:[]}));
 assert.ok(!published.some(n=>n.props.role==='switch'||n.props['data-access']||n.props.className==='mw-coupler'));
});

test('other topology consumers display a verified physical coupler without enabling a group action', () => {
 const render=harness();
 const props={scope:'live',qubits:[qubit('Q1','confirmed','P1'),qubit('Q2','confirmed','P2')],
   topology:{...topology,edges:[{id:'e',from:'Q1',to:'Q2',kind:'coupling',source:'layout',confirmation:'confirmed',couplerId:'C12'}]}};
 const group=elements(render(props)).find(n=>n.props.className==='mw-coupler');
 assert.equal(group.props['aria-label'],'耦合器 C12，连接 Q1、Q2');
 assert.equal(group.props.onClick,undefined);
 assert.equal(group.props.role,undefined);
});
