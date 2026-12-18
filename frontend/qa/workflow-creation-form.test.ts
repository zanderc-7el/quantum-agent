import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { buildSync } from 'esbuild';
import * as React from 'react';

const realRequire = createRequire(import.meta.url);
const code = buildSync({
  entryPoints: [fileURLToPath(new URL('../src/components/WorkflowCreationForm.tsx', import.meta.url))],
  bundle: true, platform: 'node', format: 'cjs', write: false, external: ['react', 'react/jsx-runtime'], loader: { '.css': 'empty' },
}).outputFiles[0].text;

function elements(tree: any): any[] { return tree?.props ? [tree, ...[tree.props.children].flat(Infinity).flatMap(elements)] : []; }
function text(tree: any): string { return typeof tree === 'string' || typeof tree === 'number' ? String(tree) : tree?.props ? [tree.props.children].flat(Infinity).map(text).join('') : ''; }
const tick = () => new Promise<void>(resolve => setImmediate(resolve));
const published = { chipVersionId: 'chip-v1', deploymentVersionId: 'wire-v1' };
const two = { experiment: 'two', resourceIds: ['Q18', 'Q11'], qubits: 2 };

function setup(changes = {}) {
  const slots: any[] = [];
  let cursor = 0;
  const hooks = { ...React,
    useState(initial: any) {
      const index = cursor++;
      if (!(index in slots)) slots[index] = initial;
      return [slots[index], (value: any) => { slots[index] = value; }];
    },
    useRef(initial: any) { return slots[cursor++] ??= { current: initial }; },
  };
  const module = { exports: {} as any };
  new Function('require', 'module', 'exports', code)((id: string) => id === 'react' ? hooks : realRequire(id), module, module.exports);
  const created: any[] = [], started: any[] = [];
  const version = { publishedAt: '2026-11-26', digest: 'a'.repeat(64) };
  const props: any = {
    chips: [{ id: 'chip', name: '草稿芯片', versions: [
      { ...version, id: 'chip-v1', entityId: 'chip', name: '芯片 A',
        qubits: [{ id: 'Q11', label: '已发布 Q11', physicalId: 'P55', identityStatus: 'confirmed', ready: true }] },
    ] }],
    deployments: [{ id: 'wire', name: '草稿接线', versions: [
      { ...version, id: 'wire-v1', entityId: 'wire', name: '接线 B', machine: '八号机', wiringConfirmed: true, routes: { Q11: {} } },
    ] }],
    catalog: { adapter: { id: 'arclight-private-f8-q11-v3', name: '固定执行器' },
      resources: [{ id: 'Q11', label: 'Q11' }, { id: 'Q18', label: 'Q18' }], capabilities: { resources: ['Q11','Q18'] },
      workingPointCoverage: { available: true, resourceIds: ['Q11'] } },
    form: { name: '', mode: 'real', experiment: 'single', resourceIds: ['Q11'], machine: '八号机', target: '', qubits: 1,
      type: 'adaptive', policy: 'autopilot', scenario: 'normal', coverage: 'full', ...changes },
    busy: false,
    onChange(next: any) { props.form = next; },
    async onCreate(input: any) { created.push(input); },
    async onSmartStart(input: any) { started.push(input); },
  };
  const render = () => { cursor = 0; return module.exports.default(props); };
  const field = (label: string) => elements(render()).find(node => node.props['aria-label'] === label)?.props;
  const button = () => elements(render()).find(node => node.type === 'button');
  const coverage = () => elements(render()).find(node => node.type?.name === 'WorkflowCoverageSelect')?.props;
  const change = (label: string, value: string) => field(label).onChange({ target: { value } });
  const submit = () => render().props.onSubmit({ preventDefault() {} });
  return { props, render, field, button, coverage, change, submit, created, started };
}

test('the real plan reviews the shared binding once, uses immutable versions and submits a draft once', async () => {
  const plan = setup(published);
  const tree = plan.render();
  assert.match(text(tree), /确认计划.*真实测量.*已发布 Q11.*八号机.*芯片 A · 发布 1.*接线 B · 发布 1/);
  assert.doesNotMatch(text(tree), /草稿芯片|草稿接线|固定执行器/);
  assert.ok(!elements(tree).some(node => node.type?.name === 'ChipTopology'));
  for (const label of ['运行方式', '实验流程', '配置来源', '目标资源', '第二个资源', '芯片版本', '接线版本']) {
    assert.equal(plan.field(label), undefined);
  }
  assert.equal(plan.coverage().catalog.workingPointCoverage.available, false);
  assert.equal(text(plan.button()), '创建工作流');
  plan.change('任务名称', ' 计划 A ');
  plan.submit(); plan.submit();
  assert.equal(plan.button().props.disabled, true);
  await tick();
  assert.equal(plan.created.length, 1);
  assert.deepEqual(plan.created[0], { ...plan.props.form, target: '已发布 Q11', name: '计划 A' });
  assert.equal(plan.started.length, 0);
});

test('stale, incomplete and cross-station plans fail closed even on programmatic submit', () => {
  for (const patch of [
    { chipVersionId: 'missing' }, { chipVersionId: undefined }, { deploymentVersionId: undefined }, { machine: '九号机' },
    { mode: 'replay' }, { coverage: 'working_point' }, { resourceIds: ['Q18'] }, two,
  ]) {
    const plan = setup({ ...published, ...patch });
    assert.equal(plan.button().props.disabled, true);
    assert.ok(elements(plan.render()).some(node => node.props.role === 'alert'));
    plan.submit();
    assert.deepEqual([...plan.created, ...plan.started], []);
  }
  const plan = setup(published);
  plan.props.deployments[0].versions[0].wiringConfirmed = false;
  assert.match(text(plan.render()), /接线版本尚未确认/);
  assert.equal(plan.button().props.disabled, true);
});

test('only explicit station confirmation starts Q11, with single flight and local error recovery', async () => {
  const plan = setup();
  plan.change('任务名称', '已核对的任务');
  const button = plan.button();
  assert.equal(button.props.type, 'button');
  assert.equal(text(button), '确认接线并开始 Q11 实测');
  plan.submit(); // Submitting from the name field must never confirm hardware.
  assert.deepEqual([...plan.created, ...plan.started], []);
  button.props.onClick(); button.props.onClick();
  await tick();
  assert.equal(plan.started.length, 1);
  assert.equal(plan.started[0].name, '已核对的任务');
  plan.props.onSmartStart = async () => { throw new Error('启动回执待确认'); };
  plan.button().props.onClick(); await tick();
  assert.match(text(plan.render()), /启动回执待确认/);
  assert.equal(plan.button().props.disabled, false);
  assert.equal(plan.created.length, 0);
});

test('policy and coverage control immediate start without converting the blueprint to a manual method', async () => {
  const plan = setup({ manualProcedureId: 'sq_t1', manualParameters: { shots: 500 }, operationId: 'old', sourceWorkflowId: 'other' });
  plan.change('执行策略', 'strict');
  assert.match(text(plan.render()), /整套蓝图.*单项测量/);
  assert.equal(text(plan.button()), '创建工作流');
  plan.submit(); await tick();
  assert.equal(plan.created[0].policy, 'strict');
  for (const key of ['manualProcedureId', 'manualParameters', 'operationId', 'sourceWorkflowId']) assert.equal(plan.created[0][key], undefined);
  plan.change('执行策略', 'threshold');
  plan.submit(); await tick();
  assert.equal(plan.created[1].policy, 'threshold');
  plan.change('执行策略', 'autopilot');
  plan.coverage().onChange('working_point');
  plan.submit(); await tick();
  assert.equal(plan.created[2].coverage, 'working_point');
  assert.equal(plan.started.length, 0);
});

test('replay only reads history and the two-resource plan keeps its original order', async () => {
  const plan = setup({ ...two, mode: 'replay', policy: 'threshold', coverage: 'main' });
  plan.props.catalog.capabilities.resources = ['Q11'];
  assert.match(text(plan.render()), /历史回放.*Q18 \/ Q11.*历史测量记录.*不连接设备/);
  assert.equal(plan.coverage(), undefined);
  assert.equal(plan.field('执行策略'), undefined);
  plan.submit(); await tick();
  assert.equal(plan.created[0].mode, 'replay');
  assert.deepEqual(plan.created[0].resourceIds, ['Q18', 'Q11']);
  assert.equal(plan.started.length, 0);
  const real = setup(two);
  assert.match(text(real.render()), /双比特真机测项尚未接入/);
  real.submit(); await tick();
  assert.match(real.created[0].name, /双比特校准/);
  assert.equal(real.started.length, 0);
  assert.equal(setup({ ...two, resourceIds: ['Q11', 'Q11'] }).button().props.disabled, true);
});

test('busy prevents submissions and creation errors stay on the plan', async () => {
  const plan = setup({ coverage: 'main' });
  plan.props.busy = true;
  plan.submit();
  assert.equal(plan.created.length, 0);
  assert.equal(plan.button().props.disabled, true);
  plan.props.busy = false;
  plan.props.onCreate = async () => { throw new Error('发布版本已失效'); };
  plan.submit(); await tick();
  assert.match(text(plan.render()), /发布版本已失效/);
  plan.change('任务名称', '修订');
  assert.doesNotMatch(text(plan.render()), /发布版本已失效/);
});
