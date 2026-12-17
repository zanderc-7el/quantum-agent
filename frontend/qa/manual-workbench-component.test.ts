import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { buildSync } from 'esbuild';
import * as React from 'react';
import type { CreateWorkflowInput, Workflow } from '../src/types.ts';

// Render the real workspace's pure tree and handlers with in-memory hook state.
// No DOM, network, browser, or hardware is involved.
const componentBundle = (name: string) => buildSync({ entryPoints: [fileURLToPath(new URL(`../src/components/${name}.tsx`, import.meta.url))], bundle: true, platform: 'node', format: 'cjs', write: false, external: ['react', 'react/jsx-runtime'], loader: { '.css': 'empty' } }).outputFiles[0].text;
const realRequire = createRequire(import.meta.url);
const bundle = componentBundle('ManualExperimentWorkspace');
const pickerBundle = componentBundle('ManualTypePicker');
function harness(runEffects=false, source=bundle, exportName='default') {
  const slots: any[] = []; let cursor = 0;
  const effects:(()=>void)[]=[];
  const hooks = { ...React,
    useState(initial: any) { const index = cursor++; if (!(index in slots)) slots[index] = typeof initial === 'function' ? initial() : initial; return [slots[index], (value: any) => { slots[index] = typeof value === 'function' ? value(slots[index]) : value; }]; },
    useRef(initial: any) { const index = cursor++; return slots[index] ??= { current: initial }; },
    useMemo(factory: () => any, deps: unknown[]) {
      const index = cursor++;
      if (!slots[index] || deps.some((value, i) => value !== slots[index].deps[i])) slots[index] = {value: factory(), deps};
      return slots[index].value;
    },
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
const configuration = (tree: any) => elements(tree).find(n => n.type?.name === 'ManualConfiguration')?.props;
const targetBar = (tree: any) => elements(tree).find(n => n.type?.name === 'ManualTargetBar')?.props;
function field(tree: any, label: string) {
  const control = elements(tree).find(n => (n.type === 'input' || n.type === 'select') && n.props['aria-label'] === label);
  assert.ok(control, 'missing control ' + label);
  return control.props;
}
const change = (value: string) => ({ target: { value } });
const forward = '下一步 · 选择实验';
function expectStep(tree: any, current: number) {
  const progress = elements(tree).find(n => n.props['aria-label'] === '手动实验流程');
  const steps = elements(progress).filter(n => n.type === 'li');
  assert.deepEqual(steps.map(n => text(n).replace(/^\d+/, '')), ['选择对象', '选择实验', '配置参数']);
  assert.deepEqual(steps.filter(n => n.props['aria-current'] === 'step'), [steps[current - 1]]);
}
function enterMethods(render: () => any) {
  const next = button(render(), forward);
  assert.ok(next, 'the object step should lead directly to the experiment catalog');
  assert.equal(next.disabled, false);
  next.onClick();
  const step = render();
  expectStep(step, 2);
  const methods = picker(step);
  assert.ok(methods);
  return methods;
}
function chooseTemplate(workspace: () => any, name: string, expectedStatus: string) {
  const pickerProps = picker(workspace());
  assert.ok(pickerProps);
  const render = harness(false, pickerBundle);
  const controls = () => elements(render(pickerProps));
  assert.equal(controls().some(n => n.type === 'dialog'), false, 'method selection is an inline step');
  controls().find(n => n.props['aria-label'] === '搜索实验类型').props.onChange(change(name));
  const match = controls().find(n => n.type === 'button' && n.props.title === name && text(n).includes(expectedStatus));
  assert.ok(match, name + ' should offer ' + expectedStatus);
  match.props.onClick();
}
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

test('deferred targets keep local templates and measured bias setup accessible without creating a task', () => {
  const render = harness();
  const props = { gateway: {}, workspaceApi: { get: async () => [] }, workflows: [], busy: false,
    catalog: {
      blueprint: { nodes: [{ source_function: 'ReadoutFreqDip', main_procedure_id: 'ro_resonator_survey' }] },
      manualMethods: [{ procedureId: 'ro_resonator_survey', label: '找腔', capability: 'available' }],
    },
    onCreate() { assert.fail('browsing cannot create'); }, onAction() { assert.fail('browsing cannot dispatch'); },
    onSelectWorkflow() {}, onSelectNode() {}, onBlueprint() {}, onParameterDirty() {} };
  const current = () => render(props);
  assert.equal(button(current(), forward).disabled, true);
  field(elements(current()).find(n => n.props.defer).props.defer, '稍后指定对象').onChange({ target: { checked: true } });
  const methods = enterMethods(current);
  assert.equal(methods.includeProfiles, true);
  chooseTemplate(current, 'JPAPhase', '本地草稿');
  const jpa = elements(current()).find(item => item.props.templateName === 'JPAPhase');
  assert.ok(jpa);
  assert.deepEqual(jpa.props.targets.qubits, []);
  assert.equal(button(current(), '创建草稿'), undefined);
  button(current(), '更换实验').onClick();
  picker(current()).onChoose({ kind: 'profile', id: 'science-flux', label: '偏置扫描 / 工作点核查' });
  const setup = elements(current()).find(item => item.props.executionProfile === 'science-flux');
  assert.ok(setup);
  assert.equal(setup.props.disabled, false);
  assert.equal(button(current(), '创建草稿').disabled, true);
  button(current(), '更换实验').onClick();
  chooseTemplate(current, 'ReadoutFreqDip', '本地草稿');
  assert.equal(button(current(), '创建草稿'), undefined, 'deferring targets cannot enable a platform request');
});

test('continuing after a task without a session target asks for objects and can return to the same task', () => {
  const render = harness(true), wf = workflow('in-progress');
  const selected: string[] = [];
  const props = { gateway: {}, workflows: [wf], workflow: wf, node: wf.nodes[0], busy: false,
    onBusy() {}, onCreate() { assert.fail('navigation cannot create'); }, onSelectWorkflow(id: string) { selected.push(id); },
    onAction() { assert.fail('navigation cannot dispatch'); }, onSelectNode() {}, onBlueprint() {}, onParameterDirty() {} };
  const current = () => render(props);
  assert.equal(configuration(current()).node.id, 'n1');
  assert.equal(button(current(), '新建实验'), undefined);
  configuration(current()).onDirty(true);
  assert.equal(button(current(), '继续下一项').disabled, true);
  configuration(current()).onDirty(false);
  button(current(), '继续下一项').onClick();
  assert.equal(picker(current()), undefined);
  assert.equal(configuration(current()), undefined);
  assert.equal(button(current(), forward).disabled, true, 'the previous task target must not become a session selection');
  assert.deepEqual(selected, []);
  field(current(), '手动实验任务').onChange(change(wf.id));
  assert.deepEqual(selected, [wf.id]);
  assert.equal(configuration(current()).workflow.id, wf.id);
  assert.equal(configuration(current()).node.id, 'n1');
});

test('a default task cannot hijack object selection, and explicitly reopening it preserves the next targets', () => {
  const render = harness(true), wf = workflow('same');
  const props = { gateway: {}, workflows: [wf], workflow: wf, node: wf.nodes[0], busy: false, workflowOpenToken: 0,
    catalog: { resources: [{ id: 'Q3', label: 'Q3' }], capabilities: { resources: ['Q3'] },
      manualMethods: [{ procedureId: 'ro_resonator_survey', label: '找腔', capability: 'available' }] },
    onBusy() {}, onCreate() { assert.fail('navigation cannot create'); }, onSelectWorkflow() { assert.fail('implicit task switch'); },
    onAction() { assert.fail('navigation cannot dispatch'); }, onSelectNode() {}, onBlueprint() {}, onParameterDirty() {} };
  const current = () => render(props);
  const select = elements(current()).find(n => n.type === 'select' && n.props['aria-label'] === '手动实验任务');
  assert.deepEqual(elements(select).filter(n => n.type === 'option' && !n.props.disabled).map(n => n.props.value), [wf.id]);
  assert.equal(configuration(current()), undefined);
  assert.equal(picker(current()), undefined);
  field(current(), '手动实验芯片版本').onChange(change(''));
  field(current(), '实验对象').onChange(change('Q3'));
  const methods = enterMethods(current);
  assert.deepEqual(methods.targets.qubits, ['Q3']);
  methods.onChoose({ kind: 'method', id: 'ro_resonator_survey', label: '找腔' });
  assert.equal(field(current(), '实验名称').value, '');
  assert.equal(configuration(current()), undefined);
  props.workflowOpenToken = 1;
  current();
  assert.equal(configuration(current()).workflow.id, wf.id);
  assert.equal(configuration(current()).node.qubits, 'Q11');
  button(current(), '继续下一项').onClick();
  assert.deepEqual(picker(current()).targets.qubits, ['Q3'], 'continuation should reuse the existing selection');
  targetBar(current()).onEdit();
  assert.equal(field(current(), '实验对象').value, 'Q3');
  assert.equal(configuration(current()), undefined);
});

test('a point recheck enters its own configuration and clearing it returns to the previous selection', () => {
  const render = harness(true);
  const point = { executionProfile: 'science-flux', recordId: 'r03', resourceId: 'Q3', readoutFrequencyHz: 7.01e9 };
  let workingPoint: typeof point | undefined;
  const workspaceApi = { get: async () => [] };
  const current = () => render({
    gateway: {}, workspaceApi, workflows: [], busy: false, workingPoint,
    catalog: { resources: [{ id: 'Q11', label: 'Q11' }], capabilities: { resources: ['Q11'] } },
    onClearWorkingPoint() { workingPoint = undefined; },
    onCreate() { assert.fail('navigation cannot create'); }, onAction() { assert.fail('navigation cannot dispatch'); },
  });
  field(current(), '手动实验芯片版本').onChange(change(''));
  field(current(), '实验对象').onChange(change('Q11'));
  workingPoint = point;
  current();
  const recheck = current();
  expectStep(recheck, 3);
  const setup = elements(recheck).find(n => n.props.executionProfile === 'science-flux');
  assert.equal(setup.props.initialWorkingPoint, point);
  assert.equal(setup.props.manualSession, undefined);
  button(recheck, '清除点位，返回普通手动实验').onClick();
  expectStep(current(), 1);
  assert.equal(field(current(), '实验对象').value, 'Q11');
});

test('point introduction shows useful units and keeps source identifiers in technical details',()=>{
 const render=harness();const point={recordId:'science-point',sourceRecordId:'science-original',purpose:'idle',resourceId:'Q11',fluxChannel:'Z_Q11',bias:.02,biasUnit:'V',readoutFrequencyHz:7010100000};
 const tree=render({gateway:{},workflows:[],busy:false,workingPoint:point,onBusy(){},onCreate(){},onSelectWorkflow(){},onSelectNode(){},onBlueprint(){},onParameterDirty(){}});
 const panel=elements(tree).find(n=>n.props['aria-label']==='带入的闲置点或工作点');
 assert.ok(!elements(panel).filter(n=>n.type==='h3'||n.type==='p').some(n=>text(n).includes('science-')));
 assert.ok(text(panel).includes('7.0101 GHz'));assert.ok(text(panel).includes('点位来源技术详情'));
});

test('the object step leads to inline experiment selection, configuration and explicit creation only', async () => {
  const renderWorkspace = harness(true);
  const editorBundle = componentBundle('ManualReferenceEditor');
  const renderDraftForm = harness(false, editorBundle, 'ManualReferenceDraftForm');
  const renderEditor = harness(false, editorBundle);
  const created: CreateWorkflowInput[] = [];
  const opened: string[] = [];
  const draft = workflow('created');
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
    onCreate: async (input: CreateWorkflowInput) => { created.push(input); return draft; },
    onAction: async (action: string) => { actions.push(action); },
    onSelectWorkflow(id: string) { opened.push(id); }, onSelectNode() {}, onBlueprint() {}, onBusy() {}, onParameterDirty() {},
  };
  const workspace = () => renderWorkspace(opened.length ? { ...props, workflows: [draft], workflow: draft, node: draft.nodes[0] } : props);
  const landing = workspace();
  expectStep(landing, 1);
  assert.equal(button(landing, '新建实验'), undefined);
  assert.equal(button(landing, '创建草稿'), undefined);
  assert.equal(picker(landing), undefined);
  assert.equal(button(landing, forward).disabled, true);
  assert.equal(button(landing, '实验模板'), undefined);
  assert.equal(elements(landing).some(n => n.props['aria-label'] === '新建实验类型'), false);

  field(landing, '手动实验芯片版本').onChange(change(''));
  field(workspace(), '实验对象').onChange(change('Q11'));
  assert.deepEqual(enterMethods(workspace).targets.qubits, ['Q11']);
  chooseTemplate(workspace, 'ReadoutFreqMulti', '本地草稿');
  const draftForm = elements(workspace()).find(n => n.props.templateName === 'ReadoutFreqMulti' && n.props.onDirtyChange);
  assert.ok(draftForm, 'a same-named, unmapped available method cannot hijack the reference draft');
  expectStep(workspace(), 3);
  assert.deepEqual(draftForm.props.targets.qubits, ['Q11']);
  assert.equal(button(workspace(), '创建草稿'), undefined);
  const editor = () => renderEditor(renderDraftForm(draftForm.props).props);
  assert.ok(elements(editor()).some(n => n.type === 'input' && n.props.value === 'ReadoutFreqMulti'));
  assert.doesNotMatch(text(editor()), /配置平台任务/);
  const referenceFields = elements(editor()).find(node => Array.isArray(node.props.fields));
  const count = referenceFields.props.fields.find((field: { key: string }) => field.key === 'record_count');
  referenceFields.props.update(count.id, '888');
  button(workspace(), '更换实验').onClick();
  chooseTemplate(workspace, 'ReadoutFreqDip', '平台实测');

  const control = (label: string) => field(workspace(), label);
  expectStep(workspace(), 3);
  assert.ok(button(workspace(), '更换实验'));
  assert.equal(elements(workspace()).some(n => n.type === 'select' && n.props['aria-label'] === '新建实验类型'), false);
  assert.deepEqual(targetBar(workspace()).targets.qubits, ['Q11']);
  assert.equal(configuration(workspace()), undefined);
  assert.equal(control('实验名称').value, '');
  assert.equal(button(workspace(), '创建草稿').disabled, true);
  assert.deepEqual(created, []);
  assert.deepEqual(actions, []);
  assert.deepEqual(requests, []);

  function parameter(key: string) {
    const form = elements(workspace()).find(node => node.props.procedureId === 'ro_resonator_survey');
    const field = elements(form.type(form.props)).find(node => node.props.field?.key === key);
    return elements(field.type(field.props)).find(node => node.props['aria-label'] === '新建参数 ' + key).props;
  }
  for (const key of Object.keys(bounds)) assert.equal(parameter(key).value, '');
  control('实验名称').onChange(change('readout_draft'));
  parameter('readout_hz').onChange(change('7.125'));
  parameter('span_hz').onChange(change('5.5'));
  parameter('points').onChange(change('51'));
  parameter('shots').onChange(change('1200'));
  parameter('shots').onChange(change(''));
  assert.deepEqual(created, []);
  assert.equal(button(workspace(), '创建草稿').disabled, false);
  button(workspace(), '创建草稿').onClick();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(opened, [draft.id]);
  assert.equal(elements(workspace()).some(n => n.props['aria-label'] === '手动实验流程'), false);
  assert.equal(configuration(workspace()).workflow.id, draft.id);
  assert.equal(configuration(workspace()).node.id, 'n1');
  assert.equal(created.length, 1);
  assert.deepEqual(created[0].resourceIds, ['Q11']);
  assert.equal(created[0].manualProcedureId, 'ro_resonator_survey');
  assert.deepEqual(created[0].manualParameters, { readout_hz: 7.125e9, span_hz: 5.5e6, points: 51 });
  assert.deepEqual(actions, []);
  assert.deepEqual(requests, []);
});

test('a fresh session opens the full grid and cannot bind a preview Q11 to the identically named executor resource', () => {
  const render = harness();
  const props = { gateway: {}, workspaceApi: { get: async () => [] }, workflows: [], busy: false,
    catalog: { resources: [{id:'Q11', label:'Q11'}], capabilities: {resources:['Q11']},
      manualMethods: [{procedureId:'ro_resonator_survey',label:'找腔',capability:'available'}],
      blueprint: {nodes:[{source_function:'ReadoutFreqDip', main_procedure_id:'ro_resonator_survey'}]} },
    onCreate() { assert.fail('preview cannot create a workflow'); },
    onAction() { assert.fail('preview cannot run hardware'); } };
  const current = () => render(props);
  const diagram = () => elements(current()).find(n => n.props.multiple && n.props.onSelect).props;
  assert.equal(field(current(), '手动实验芯片版本').value, 'example:grid36');
  assert.equal(diagram().example.topology.nodes.length, 36);
  assert.equal(diagram().multiple.available.length, 60);
  diagram().onSelect('Q11');
  const grid = enterMethods(current);
  assert.deepEqual(grid.targets.qubits, ['Q11']);
  assert.equal(grid.includeProfiles, false);
  assert.equal(grid.catalog, undefined);
  grid.onChoose({kind:'method',id:'ro_resonator_survey',label:'找腔'});
  grid.onChoose({kind:'profile',id:'science-flux',label:'偏置'});
  expectStep(current(), 2);
  chooseTemplate(current, 'ReadoutFreqDip', '本地草稿');
  const form = elements(current()).find(n => n.props.templateName === 'ReadoutFreqDip');
  assert.ok(grid.projectId);
  assert.equal(form.props.projectId, grid.projectId);
  assert.equal(button(current(), '创建草稿'), undefined);
  targetBar(current()).onEdit();
  field(current(), '手动实验芯片版本').onChange(change('example:readout13'));
  assert.deepEqual(diagram().multiple.targets.qubits, []);
  assert.equal(diagram().multiple.available.length, 0);
  assert.equal(diagram().example.topology.nodes.length, 13);
  diagram().onSelect('R1');
  assert.equal(button(current(), forward).disabled, true);
  diagram().onSelect('Q11');
  assert.notEqual(enterMethods(current).projectId, grid.projectId);
  targetBar(current()).onEdit();
  field(current(), '手动实验芯片版本').onChange(change(''));
  assert.equal(button(current(), forward).disabled, true);
  field(current(), '实验对象').onChange(change('Q11'));
  const live = enterMethods(current);
  assert.equal(live.projectId, undefined);
  assert.equal(live.catalog, props.catalog);
  assert.equal(live.includeProfiles, true);
  chooseTemplate(current, 'ReadoutFreqDip', '平台实测');
  assert.ok(button(current(), '创建草稿'));
});
