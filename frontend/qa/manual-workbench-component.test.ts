import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { buildSync } from 'esbuild';
import * as React from 'react';
import type { CreateWorkflowInput, Workflow } from '../src/types.ts';

// Render the real workspace's pure tree and handlers with in-memory hook state.
// No DOM, network, browser, effects, or hardware is involved.
const componentBundle = (name: string) => buildSync({ entryPoints: [fileURLToPath(new URL(`../src/components/${name}.tsx`, import.meta.url))], bundle: true, platform: 'node', format: 'cjs', write: false, external: ['react', 'react/jsx-runtime'], loader: { '.css': 'empty' } }).outputFiles[0].text;
const realRequire = createRequire(import.meta.url);
const bundle = componentBundle('ManualExperimentWorkspace');
function harness(runEffects=false, source=bundle, exportName='default') {
  const slots: any[] = []; let cursor = 0;
  const effects:(()=>void)[]=[];
  const hooks = { ...React,
    useState(initial: any) { const index = cursor++; if (!(index in slots)) slots[index] = typeof initial === 'function' ? initial() : initial; return [slots[index], (value: any) => { slots[index] = typeof value === 'function' ? value(slots[index]) : value; }]; },
    useRef(initial: any) { const index = cursor++; return slots[index] ??= { current: initial }; },
    useMemo(factory: () => any) { const index = cursor++; return slots[index] ??= factory(); },
    useCallback(callback: any) { return callback; },
    useId() { return 'test-control-' + cursor++; },
    useEffect(fn:any,deps:any[]) {if(!runEffects)return;const index=cursor++;if(!slots[index]||deps.some((value:any,n:number)=>value!==slots[index].deps[n])){slots[index]?.cleanup?.();slots[index]={deps};effects.push(()=>slots[index].cleanup=fn());}},
  };
  const module = { exports: {} as Record<string, any> };
  new Function('require', 'module', 'exports', source)((id: string) => id === 'react' ? hooks : realRequire(id), module, module.exports);
  return (props: any) => { cursor = 0;const tree=module.exports[exportName](props);while(effects.length)effects.shift()!();return tree; };
}
function elements(tree: any): any[] {
  if (!tree || typeof tree !== 'object' || !tree.props) return [];
  return [tree, ...[tree.props.children].flat(Infinity).flatMap(elements)];
}
function text(tree: any): string {
  if (typeof tree === 'string' || typeof tree === 'number') return String(tree);
  return tree?.props ? [tree.props.children].flat(Infinity).map(text).join('') : '';
}
const button = (tree: any, label: string) => elements(tree).find(item => item.type === 'button' && text(item) === label)?.props;
const picker = (tree: any) => elements(tree).find(node => typeof node.props.onChoose === 'function' && 'includeProfiles' in node.props)?.props;
const workflow = (id: string): Workflow => ({ id, name: id, machine: '八号机', target: 'Q11', qubits: 1, type: 'adaptive', policy: 'strict', scenario: 'normal', mode: 'real', experiment: 'single', status: 'running', engineState: 'acquiring', owner: '', createdAt: '', progress: 0, elapsed: 0, iterations: 0, events: [], approved: false, currentNodeId: 'n1', nodes: [{ id: 'n1', name: 'S21', label: '找腔', qubits: 'Q11', detail: '', status: 'running', engineState: 'acquiring', progress: 0, attempt: 1, dependsOn: [], capability: 'available' }] });

test('workspace stop requests stay task scoped while another task receipt is pending', async () => {
  const render = harness(); const a = workflow('A'), b = workflow('B');
  const sent: unknown[][] = []; const finish: Array<() => void> = [];
  const base = { gateway: {}, workflows: [a, b], busy: false, onBusy() {}, onCreate() {}, onSelectWorkflow() {}, onSelectNode() {}, onBlueprint() {}, onParameterDirty() {} };
  const props = (value: Workflow) => ({ ...base, workflow: value, node: value.nodes[0], onAction: (...args: unknown[]) => { sent.push([value.id, ...args]); return new Promise<void>(resolve => finish.push(resolve)); } });
  button(render(props(a)), '终止').onClick();
  assert.equal(button(render(props(a)), '正在请求终止…').disabled, true);
  let tree = render(props(b));
  assert.equal(button(tree, '暂停').disabled, false);
  assert.equal(button(tree, '终止').disabled, false);
  button(tree, '暂停').onClick();
  tree = render(props(b));
  assert.equal(button(tree, '正在请求暂停…').disabled, true);
  button(tree, '终止').onClick();
  button(render(props(b)), '正在请求终止…').onClick();
  assert.deepEqual(sent, [['A', 'abort', undefined], ['B', 'pause', undefined], ['B', 'abort', undefined]]);
  finish[0](); finish[1](); await Promise.resolve(); await Promise.resolve();
  assert.equal(button(render(props(b)), '正在请求终止…').disabled, true);
  finish[2](); await Promise.resolve(); await Promise.resolve();
  assert.equal(button(render(props(b)), '终止').disabled, false);
});

test('new manual experiments expose a separate measured bias profile without opening a device',()=>{
 const render=harness();const base={gateway:{},workspaceApi:{get:async()=>[]},workflows:[],busy:false,onBusy(){},onCreate(){throw new Error('no create');},onSelectWorkflow(){},onSelectNode(){},onBlueprint(){},onParameterDirty(){}};
 button(render(base),'新建实验').onClick();
 const choose=picker(render(base));assert.equal(choose.includeProfiles,true);
 choose.onChoose({kind:'profile',id:'science-flux',label:'偏置扫描 / 工作点核查'});const tree=render(base);
 const setup=elements(tree).find(item=>item.props.executionProfile==='science-flux');assert.ok(setup);
 assert.equal(setup.props.disabled,false);
});

test('canceling the type picker keeps the current workflow and its selected configuration', () => {
  const render = harness(true), wf = workflow('in-progress');
  const props = { gateway: {}, workflows: [wf], workflow: wf, node: wf.nodes[0], busy: false,
    onBusy() {}, onCreate() { assert.fail('cancel cannot create'); }, onSelectWorkflow() { assert.fail('cancel cannot switch workflow'); },
    onSelectNode() {}, onBlueprint() {}, onParameterDirty() {} };
  const current = () => render(props);
  button(current(), '下一步').onClick();
  const configuration = (tree: any) => elements(tree).find(n => n.type?.name === 'ManualConfiguration');
  assert.equal(configuration(current()).props.node.id, 'n1');
  button(current(), '新建实验').onClick();
  picker(current()).onClose();
  assert.equal(picker(current()), undefined);
  assert.equal(configuration(current()).props.workflow.id, wf.id);
  assert.equal(configuration(current()).props.node.id, 'n1');
});

test('explicitly reopening the same workflow exits creation without relying on changed workflow identity', () => {
  const render = harness(true), wf = workflow('same');
  const props = { gateway: {}, workflows: [wf], workflow: wf, node: wf.nodes[0], busy: false, workflowOpenToken: 0,
    catalog: { manualMethods: [{ procedureId: 'ro_resonator_survey', label: '找腔', capability: 'available' }] },
    onBusy() {}, onCreate() {}, onSelectWorkflow() {}, onSelectNode() {}, onBlueprint() {}, onParameterDirty() {} };
  const select = elements(render(props)).find(n => n.type === 'select' && n.props['aria-label'] === '手动实验任务');
  assert.deepEqual(elements(select).filter(n => n.type === 'option' && !n.props.disabled).map(n => n.props.value), [wf.id]);
  button(render(props), '新建实验').onClick();
  picker(render(props)).onChoose({ kind: 'method', id: 'ro_resonator_survey', label: '找腔' });
  const name = (tree: any) => elements(tree).find(n => n.type === 'input' && n.props['aria-label'] === '实验名称').props;
  assert.equal(name(render(props)).value, '');
  render({ ...props, workflowOpenToken: 1 });
  assert.equal(name(render({ ...props, workflowOpenToken: 1 })).value, wf.name);
});

test('point introduction shows useful units and keeps source identifiers in technical details',()=>{
 const render=harness();const point={recordId:'science-point',sourceRecordId:'science-original',purpose:'idle',resourceId:'Q11',fluxChannel:'Z_Q11',bias:.02,biasUnit:'V',readoutFrequencyHz:7010100000};
 const tree=render({gateway:{},workflows:[],busy:false,workingPoint:point,onBusy(){},onCreate(){},onSelectWorkflow(){},onSelectNode(){},onBlueprint(){},onParameterDirty(){}});
 const panel=elements(tree).find(n=>n.props['aria-label']==='带入的闲置点或工作点');
 assert.ok(!elements(panel).filter(n=>n.type==='h3'||n.type==='p').some(n=>text(n).includes('science-')));
 assert.ok(text(panel).includes('7.0101 GHz'));assert.ok(text(panel).includes('点位来源技术详情'));
});

test('the single create entry routes a reference draft and an exact platform match to their own forms', () => {
  const renderWorkspace = harness(true);
  const editorBundle = componentBundle('ManualReferenceEditor');
  const renderDraftForm = harness(false, editorBundle, 'ManualReferenceDraftForm');
  const renderEditor = harness(false, editorBundle);
  const pickerBundle = componentBundle('ManualTypePicker');
  const created: CreateWorkflowInput[] = [];
  const actions: string[] = [];
  const requests: string[] = [];
  const bounds = {
    readout_hz: { min: 6.5e9, max: 7.6e9 }, span_hz: { min: 1e5, max: 1e8 },
    points: { min: 9, max: 161, integer: true }, shots: { min: 100, max: 2047, integer: true },
  };
  const props = {
    gateway: new Proxy({}, { get: (_, key) => () => { requests.push(String(key)); } }),
    workflows: [], busy: false,
    catalog: {
      resources: [{ id: 'Q11', label: 'Q11' }], capabilities: { resources: ['Q11'] },
      blueprint: { nodes: [
        { source_function: 'ReadoutFreqDip', main_procedure_id: 'ro_resonator_survey' },
        { source_function: 'ReadoutFreqMulti', main_procedure_id: 'ro_multi' },
      ] },
      manualMethods: [
        { procedureId: 'ro_resonator_survey', label: '找腔', capability: 'available', parameterBounds: bounds },
        { procedureId: 'ro_multi', label: '读出多腔', capability: 'unsupported' },
        { procedureId: 'not_a_match', label: 'ReadoutFreqMulti', capability: 'available' },
      ],
    },
    onCreate: async (input: CreateWorkflowInput) => { created.push(input); return workflow('created'); },
    onAction: async (action: string) => { actions.push(action); },
    onSelectWorkflow() {}, onSelectNode() {}, onBlueprint() {}, onBusy() {}, onParameterDirty() {},
  };
  const workspace = () => renderWorkspace(props);
  const landing = workspace();
  assert.equal(elements(landing).filter(n => n.type === 'button' && text(n) === '新建实验').length, 1);
  assert.equal(button(landing, '实验模板'), undefined);
  assert.equal(elements(landing).some(n => n.props['aria-label'] === '新建实验类型'), false);

  function chooseTemplate(name: string, expectedStatus: string) {
    const pickerProps = picker(workspace());
    assert.ok(pickerProps);
    const render = harness(false, pickerBundle);
    const controls = () => elements(render(pickerProps));
    controls().find(n => n.props['aria-label'] === '搜索实验类型').props.onChange({ target: { value: name } });
    const match = controls().find(n => n.type === 'button' && n.props.title === name && text(n).includes(expectedStatus));
    assert.ok(match, name + ' should offer ' + expectedStatus);
    match.props.onClick();
  }
  button(landing, '新建实验').onClick();
  chooseTemplate('ReadoutFreqMulti', '本地草稿');
  const draftForm = elements(workspace()).find(n => n.props.templateName === 'ReadoutFreqMulti' && n.props.onDirtyChange);
  assert.ok(draftForm, 'a same-named, unmapped available method cannot hijack the reference draft');
  const editor = () => renderEditor(renderDraftForm(draftForm.props).props);
  assert.ok(elements(editor()).some(n => n.type === 'input' && n.props.value === 'ReadoutFreqMulti'));
  assert.doesNotMatch(text(editor()), /配置平台任务/);
  const referenceFields = elements(editor()).find(node => Array.isArray(node.props.fields));
  const count = referenceFields.props.fields.find((field: { key: string }) => field.key === 'record_count');
  referenceFields.props.update(count.id, '888');
  button(workspace(), '更换实验类型').onClick();
  chooseTemplate('ReadoutFreqDip', '平台实测');

  const control = (label: string) => elements(workspace()).find(node =>
    (node.type === 'input' || node.type === 'select') && node.props['aria-label'] === label).props;
  assert.ok(button(workspace(), '更换实验类型'));
  assert.equal(elements(workspace()).some(n => n.type === 'select' && n.props['aria-label'] === '新建实验类型'), false);
  assert.equal(control('实验对象').value, '');
  assert.equal(control('实验名称').value, '');
  assert.equal(button(workspace(), '下一步').disabled, true);
  assert.deepEqual(created, []);
  assert.deepEqual(actions, []);
  assert.deepEqual(requests, []);

  function parameter(key: string) {
    const form = elements(workspace()).find(node => node.props.procedureId === 'ro_resonator_survey');
    const field = elements(form.type(form.props)).find(node => node.props.field?.key === key);
    return elements(field.type(field.props)).find(node => node.props['aria-label'] === '新建参数 ' + key).props;
  }
  const change = (value: string) => ({ target: { value } });
  for (const key of Object.keys(bounds)) assert.equal(parameter(key).value, '');
  control('实验名称').onChange(change('readout_draft'));
  control('实验对象').onChange(change('Q11'));
  parameter('readout_hz').onChange(change('7.125'));
  parameter('span_hz').onChange(change('5.5'));
  parameter('points').onChange(change('51'));
  parameter('shots').onChange(change('1200'));
  parameter('shots').onChange(change(''));
  assert.deepEqual(created, []);
  assert.equal(button(workspace(), '下一步').disabled, false);
  button(workspace(), '下一步').onClick();
  assert.equal(created.length, 1);
  assert.equal(created[0].manualProcedureId, 'ro_resonator_survey');
  assert.deepEqual(created[0].manualParameters, { readout_hz: 7.125e9, span_hz: 5.5e6, points: 51 });
  assert.deepEqual(actions, []);
  assert.deepEqual(requests, []);
});
