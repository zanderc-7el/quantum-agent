import test from 'node:test';import assert from 'node:assert/strict';import {createRequire} from 'node:module';import {fileURLToPath} from 'node:url';import {buildSync} from 'esbuild';import * as React from 'react';
import {BLOCH_BRIDGE_SCHEMA,snapshotStorageKey} from '../src/lib/blochLabBridge.ts';
const bundle=buildSync({entryPoints:[fileURLToPath(new URL('../src/components/BlochLabWorkspace.tsx',import.meta.url))],bundle:true,write:false,platform:'node',format:'cjs',packages:'external',loader:{'.css':'empty'}}).outputFiles[0].text;
function all(tree:any):any[]{return tree&&typeof tree==='object'&&tree.props?[tree,...[tree.props.children].flat(Infinity).flatMap(all)]:[];}
const text=(tree:any):string=>typeof tree==='string'?tree:tree?.props?[tree.props.children].flat(Infinity).map(text).join(''):'';
function harness(){
 const slots:any[]=[],effects:(()=>void)[]=[],events=new Set<any>(),messages:any[]=[],data=new Map<string,string>();let cursor=0;
 const globals=['window','location','localStorage'].map(k=>[k,Object.getOwnPropertyDescriptor(globalThis,k)] as const);
 Object.defineProperty(globalThis,'window',{configurable:true,value:{addEventListener:(name:string,fn:any)=>events.add(fn),removeEventListener:(name:string,fn:any)=>events.delete(fn)}});
 Object.defineProperty(globalThis,'location',{configurable:true,value:{origin:'http://127.0.0.1:TEST_ONLY'}});
 Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:(key:string)=>data.get(key)??null,setItem:(key:string,value:string)=>data.set(key,value)}});
 const hooks={...React,useState(initial:any){const n=cursor++;slots[n]??={value:typeof initial==='function'?initial():initial};return [slots[n].value,(v:any)=>{slots[n].value=typeof v==='function'?v(slots[n].value):v;}];},useRef(initial:any){return slots[cursor++]??={current:initial};},useMemo(fn:any,deps:any[]){const n=cursor++;if(!slots[n]||deps.some((v,i)=>v!==slots[n].deps[i]))slots[n]={value:fn(),deps};return slots[n].value;},useEffect(fn:any,deps:any[]){const n=cursor++;if(!slots[n]||deps.some((v,i)=>v!==slots[n].deps[i])){slots[n]?.cleanup?.();slots[n]={deps};effects.push(()=>slots[n].cleanup=fn());}}};
 const module={exports:{} as any},require=createRequire(import.meta.url);new Function('require','module','exports',bundle)((id:string)=>id==='react'?hooks:require(id),module,module.exports);
 const frame={postMessage:(message:any,origin:string)=>{assert.equal(origin,'http://127.0.0.1:TEST_ONLY');messages.push(message);}};
 return {messages,data,frame,render(props:any){cursor=0;const tree=module.exports.default(props);const iframe=all(tree).find(e=>e.type==='iframe');if(iframe)iframe.props.ref.current={contentWindow:frame};while(effects.length)effects.shift()!();return tree;},send(message:any,source:any=frame,origin='http://127.0.0.1:TEST_ONLY'){for(const listener of events)listener({source,origin,data:{schema:BLOCH_BRIDGE_SCHEMA,...message}});},close(){for(const s of slots)s?.cleanup?.();for(const [k,descriptor] of globals)if(descriptor)Object.defineProperty(globalThis,k,descriptor);else delete (globalThis as any)[k];}};
}
const scope={workflowId:'TEST_ONLY-wf',resourceIds:['Q11']};
const record={id:'TEST_ONLY-model',kind:'bloch',scope:{workflowId:scope.workflowId,resourceId:'Q11'},createdAt:'2026-11-27T00:00:00Z',input:{sequence:'echo',durationNs:20000},result:{kind:'bloch',source:'model',modelVersion:'old-model',trajectory:[],series:[]}};
const props={scope,records:[record],legacy:React.createElement('div',{'data-legacy':true},'原有模型回放')};
const button=(tree:any,label:string)=>all(tree).find(e=>e.type==='button'&&text(e)===label);
test('real host handshakes, loads old model by source and retains original platform entry',()=>{
 const h=harness();try{let tree=h.render(props);assert.equal(h.messages.length,0);assert.equal(button(tree,'载入记录').props.disabled,true);
  h.send({type:'ready'});tree=h.render(props);const init=h.messages[0];assert.equal(init.type,'init');assert.deepEqual(init.scope,scope);
  all(tree).find(e=>e.props['aria-label']==='载入布洛赫平台记录').props.onChange({target:{value:record.id}});tree=h.render(props);button(tree,'载入记录').props.onClick();
  const load=h.messages.at(-1);assert.equal(load.type,'load');assert.equal(load.source.type,'saved_model');assert.deepEqual(load.modelInput,record.input);
  h.send({type:'ack',sessionId:init.sessionId,requestId:load.requestId});tree=h.render(props);assert.match(text(tree),/已载入所选平台记录/);
  button(tree,'平台数值回放').props.onClick();tree=h.render(props);assert.ok(all(tree).some(e=>e.props['data-legacy']));assert.ok(!all(tree).some(e=>e.type==='iframe'));
 }finally{h.close();}
});
test('iframe onLoad retries a missed ready with hello; repeated ready never reloads or restores twice',()=>{
 const h=harness();try{let tree=h.render(props);all(tree).find(e=>e.type==='iframe').props.onLoad();assert.equal(h.messages[0].type,'hello');
  h.send({type:'ready'});tree=h.render(props);assert.equal(h.messages.filter(m=>m.type==='init').length,1);
  all(tree).find(e=>e.props['aria-label']==='载入布洛赫平台记录').props.onChange({target:{value:record.id}});tree=h.render(props);button(tree,'载入记录').props.onClick();
  const count=h.messages.length;h.send({type:'ready'});assert.equal(h.messages.length,count);assert.equal(h.messages.filter(m=>m.type==='load').length,1);
 }finally{h.close();}
});
test('unsolicited, foreign and stale snapshot messages never persist; valid response writes model-only once',()=>{
 const h=harness();try{let tree=h.render(props);h.send({type:'ready'});tree=h.render(props);const sessionId=h.messages[0].sessionId;
  const state={page:'lab',scene:'cpmg',parameters:{nPi:2},cursor:0};h.send({type:'snapshot-result',sessionId,requestId:'unsolicited',state});assert.equal(h.data.size,0);
  button(tree,'保存本地快照').props.onClick();tree=h.render(props);const request=h.messages.at(-1);assert.equal(request.type,'snapshot');
  for(const [source,origin,id] of [[{},'http://127.0.0.1:TEST_ONLY',sessionId],[h.frame,'https://foreign.invalid',sessionId],[h.frame,'http://127.0.0.1:TEST_ONLY','old']])h.send({type:'snapshot-result',sessionId:id,requestId:request.requestId,state},source,origin as string);
  assert.equal(h.data.size,0);h.send({type:'snapshot-result',sessionId,requestId:request.requestId,state});tree=h.render(props);
  const stored=JSON.parse(h.data.get(snapshotStorageKey(scope))!);assert.equal(stored.length,1);assert.equal(stored[0].modelOnly,true);assert.deepEqual(stored[0].state,state);
  h.send({type:'snapshot-result',sessionId,requestId:request.requestId,state});assert.equal(JSON.parse(h.data.get(snapshotStorageKey(scope))!).length,1);
  button(tree,'恢复快照').props.onClick();assert.equal(h.messages.at(-1).type,'restore');
 }finally{h.close();}
});
test('page changes require a new session; late old snapshot cannot contaminate the new page',()=>{
 const h=harness();try{let tree=h.render(props);h.send({type:'ready'});tree=h.render(props);const old=h.messages[0].sessionId;button(tree,'保存本地快照').props.onClick();const pending=h.messages.at(-1);
  button(tree,'电路积木').props.onClick();tree=h.render(props);assert.equal(all(tree).find(e=>e.type==='iframe').props.src,'/bloch-lab/circuit.html');h.send({type:'ready'});tree=h.render(props);assert.notEqual(h.messages.at(-1).sessionId,old);
  h.send({type:'snapshot-result',sessionId:old,requestId:pending.requestId,state:{page:'lab',scene:'x',parameters:{}}});assert.equal(h.data.size,0);
 }finally{h.close();}
});
test('viewing a platform record never labels an independent local model snapshot as derived from it',()=>{
 for(const response of ['ack','error']){const h=harness();try{let tree=h.render(props);h.send({type:'ready'});tree=h.render(props);const sessionId=h.messages[0].sessionId;
  all(tree).find(e=>e.props['aria-label']==='载入布洛赫平台记录').props.onChange({target:{value:record.id}});tree=h.render(props);button(tree,'载入记录').props.onClick();const load=h.messages.at(-1);
  h.send({type:response,sessionId,requestId:load.requestId,message:'TEST_ONLY failed load'});tree=h.render(props);assert.equal(h.data.size,0);button(tree,'保存本地快照').props.onClick();const request=h.messages.at(-1);
  h.send({type:'snapshot-result',sessionId,requestId:request.requestId,state:{page:'lab',scene:'x',parameters:{}}});h.render(props);
  const stored=JSON.parse(h.data.get(snapshotStorageKey(scope))!);assert.equal(stored[0].state.scene,'x');assert.equal(Object.hasOwn(stored[0],'sourceRecordId'),false);assert.equal(stored[0].modelOnly,true);
 }finally{h.close();}}
});
