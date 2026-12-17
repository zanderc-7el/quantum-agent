import assert from 'node:assert/strict';
import test from 'node:test';
import {
  emptySelection, expandSelection, manualBindingIssue, readSelection, rememberSelection,
  selectablePairs, selectionIssue, togglePair, toggleQubit,
} from '../src/lib/manualTargetSession.ts';

const qubits = ['Q2','Q3','Q4'].map(id => ({ id, label:id, physicalId:'physical-' + id, parameters:{}, identityStatus:'confirmed' }));
const nodes = qubits.map((q,x) => ({ resourceId:q.id, x, y:0 }));
const linked = { from:'Q2', to:'Q3', id:'edge23', kind:'coupling', source:'drawing', confirmation:'confirmed' };
const c23 = { ...linked, couplerId:'C23' };
const legacy = { ...linked, id:'C34', from:'Q3', to:'Q4' };
const edges = [c23, legacy];
const [group, pair] = selectablePairs({nodes, edges}, qubits);

test('only sourced coupling edges with two confirmed unique endpoints are selectable', () => {
  assert.equal(group.coupler, 'C23');
  assert.equal(pair.edgeId, 'C34');
  assert.equal(pair.coupler, undefined);
  for (const changes of [{source:' '},{confirmation:'pending'},{kind:'readout'},{to:'Q2'},{from:'unknown'}]) {
    assert.deepEqual(selectablePairs({nodes,edges:[{...c23,...changes}]},qubits),[]);
  }
  assert.deepEqual(selectablePairs({nodes:[...nodes,nodes[0]],edges:[c23]},qubits),[]);
  assert.deepEqual(selectablePairs({nodes,edges:[c23]},[{...qubits[0],identityStatus:'unresolved'},qubits[1]]),[]);
  const duplicated = selectablePairs({nodes,edges:[c23,{...legacy,couplerId:'C23'}]},qubits);
  assert.ok(duplicated.every(item => !item.coupler));
  assert.ok(selectionIssue(expandSelection(togglePair(emptySelection(),group)), () => true, duplicated));
});

test('separate qubits never imply a pair, and overlapping groups deduplicate only the execution list', () => {
  const singles = toggleQubit(toggleQubit(emptySelection(),'Q2'),'Q3');
  assert.deepEqual(expandSelection(singles),{qubits:['Q2','Q3'],pairs:[]});
  const both = togglePair(togglePair(emptySelection(),group),pair);
  assert.deepEqual(expandSelection(both),{qubits:['Q2','Q3','Q4'],pairs:[group,pair]});
  assert.deepEqual(expandSelection(togglePair(both,group)),{qubits:['Q3','Q4'],pairs:[pair]});
  assert.deepEqual(expandSelection(toggleQubit(both,'Q3')),{qubits:['Q2','Q4'],pairs:[]});
  assert.deepEqual(togglePair(togglePair(singles,group),group),singles);
});

test('selection is tab and project scoped, is validated against the current version and survives a method switch', t => {
  const memory = new Map<string,string>();
  const old = Object.getOwnPropertyDescriptor(globalThis,'sessionStorage');
  Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:{
    getItem:(k:string) => memory.get(k), setItem:(k:string,v:string) => memory.set(k,v),
  }});
  t.after(() => { if(old) Object.defineProperty(globalThis,'sessionStorage',old); else Reflect.deleteProperty(globalThis,'sessionStorage'); });
  const chosen = togglePair({...emptySelection(),chipVersionId:'v1',deploymentVersionId:'d1'},group);
  rememberSelection('A',chosen);
  assert.deepEqual(readSelection('A'),chosen);
  assert.deepEqual(readSelection('B'),emptySelection());
  assert.match(selectionIssue(expandSelection(readSelection('A')),id=>id==='Q2',[group])!,/Q3/);
  const remapped = {...group, from:'Q4'};
  assert.match(selectionIssue(expandSelection(chosen),()=>true,[remapped])!,/映射已失效/);
  rememberSelection('A',emptySelection());
  assert.deepEqual(readSelection('A'),emptySelection());
  for (const key of memory.keys()) memory.set(key,'{"pairs":[null]}');
  assert.deepEqual(readSelection('A'),emptySelection());
});

test('preflight checks every endpoint before starting a batch and permits legacy version metadata', () => {
  const chip = {id:'v1',qubits};
  const ids = ['Q2','Q3'];
  assert.match(manualBindingIssue(ids,chip,{id:'d',wiringConfirmed:false})!,/尚未确认/);
  assert.match(manualBindingIssue(ids,chip,{id:'d',routes:{Q2:{}}})!,/Q3/);
  assert.match(manualBindingIssue(ids,{...chip,qubits:[qubits[0],{...qubits[1],ready:false}]},{id:'d'})!,/Q3/);
  assert.equal(manualBindingIssue(ids,chip,{id:'d'}),undefined);
  assert.equal(manualBindingIssue(ids,chip,{id:'d',routes:{Q2:{},Q3:{}}}),undefined);
});
