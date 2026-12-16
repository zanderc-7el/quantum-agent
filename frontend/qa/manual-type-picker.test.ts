import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { buildSync } from 'esbuild';
import * as React from 'react';
import { findReferenceExperiment } from '../src/lib/manualReferenceCatalog.ts';
import { newReferenceDraft } from '../src/lib/manualReferenceDraft.ts';
import type { ManualTypeChoice } from '../src/components/ManualTypePicker.tsx';

const source = buildSync({
  entryPoints: [fileURLToPath(new URL('../src/components/ManualTypePicker.tsx', import.meta.url))],
  bundle: true, write: false, format: 'cjs', platform: 'node',
  external: ['react', 'react/jsx-runtime'], loader: { '.css': 'empty' },
}).outputFiles[0].text;
const catalog = {
  blueprint: { nodes: [
    { source_function: 'ReadoutFreqDip', main_procedure_id: 'ro_resonator_survey' },
    { source_function: 'ReadoutFreqMulti', main_procedure_id: 'multi' },
  ] },
  manualMethods: [
    { procedureId: 'ro_resonator_survey', label: '查找读出腔', capability: 'available' },
    { procedureId: 'multi', label: '多腔测量', capability: 'unavailable' },
    { procedureId: 'extra', label: '其他测量', capability: 'available' },
  ],
};
function picker(overrides = {}) {
  const state: unknown[] = [];
  let cursor = 0;
  const hooks = { ...React, useId: () => 'picker', useEffect() {}, useRef: () => ({ current: null }),
    useState(initial: any) {
      const i = cursor++;
      if (!(i in state)) state[i] = typeof initial === 'function' ? initial() : initial;
      return [state[i], (value: unknown) => { state[i] = value; }];
    },
  };
  const require = createRequire(import.meta.url), module = { exports: {} as any };
  new Function('require', 'module', 'exports', source)((id: string) => id === 'react' ? hooks : require(id), module, module.exports);
  const chosen: ManualTypeChoice[] = [];
  function elements(node: any): any[] {
    return node?.props ? [node, ...React.Children.toArray(node.props.children).flatMap(elements)] : [];
  }
  function render() {
    cursor = 0;
    return elements(module.exports.default({ catalog: { ...catalog, ...overrides }, includeProfiles: true, onChoose: (type: ManualTypeChoice) => chosen.push(type) }));
  }
  return {
    chosen, rows: () => render().filter(el => el.type === 'button' && el.props.title).map(el => el.props),
    change: (label: string, value: string) => render().find(el => el.props['aria-label'] === label).props.onChange({ target: { value } }),
  };
}

test('platform category retains the original method list and search deduplicates mapped methods by ID', () => {
  const p = picker();
  assert.deepEqual(p.rows().map(row => row.title), ['查找读出腔', '多腔测量', '其他测量']);
  assert.equal(p.rows()[1].disabled, true);
  p.rows()[0].onClick();
  assert.deepEqual(p.chosen.pop(), { kind: 'method', id: 'ro_resonator_survey', label: '查找读出腔', templateName: 'ReadoutFreqDip' });
  for (const term of ['ReadoutFreqDip', '查找读出腔', 'ro_resonator_survey']) {
    p.change('搜索实验类型', term);
    assert.equal(p.rows().length, 1);
    p.rows()[0].onClick();
    assert.equal(p.chosen.pop()?.kind, 'method');
  }
});

test('offline picker keeps the four original profiles on entry and exposes simulations through the purpose filter', () => {
  const p = picker({localSimulation: true, simulationChip: {}, simulationWiring: {}});
  const profiles = ['形状 / DRAG / SHELVE 实测', 'X/2 DRAG / 独立 IRB', '五脉冲形状标定与门验证', '偏置扫描 / 工作点核查'];
  assert.deepEqual(p.rows().map(row => row.title), profiles);
  p.rows()[0].onClick();
  assert.equal(p.chosen.pop()?.kind, 'profile');
  p.change('实验类型用途', 'simulation');
  assert.deepEqual(p.rows().map(row => row.title), ['查找读出腔', '多腔测量', '其他测量']);
  assert.equal(p.rows()[1].disabled, true);
  p.rows()[0].onClick();
  assert.equal(p.chosen.pop()?.kind, 'method');
  p.change('实验类型用途', 'all');
  assert.deepEqual(p.rows().map(row => row.title), profiles);
});

test('manual pair tests are searchable only in the wired simulator and never start a full workflow', () => {
  for (const props of [{}, {localSimulation: true}, {simulationChip: {}, simulationWiring: {}}]) {
    const p = picker(props);
    p.change('搜索实验类型', 'tq_xeb');
    assert.equal(p.rows().length, 0);
  }
  const p = picker({localSimulation: true, simulationChip: {}, simulationWiring: {}});
  p.change('搜索实验类型', '拓扑 tq_');
  assert.deepEqual(p.rows().map(row => row.title), ['双比特 XEB', 'CZ Chevron', '耦合器闲置点扫描']);
  p.rows()[2].onClick();
  assert.deepEqual(p.chosen.pop(), {kind: 'pair', id: 'tq_exchange_off', label: '耦合器闲置点扫描'});
  p.change('实验类型用途', 'local');
  assert.equal(p.rows().length, 0);
});

test('local templates include available native methods before any local draft is saved', () => {
  const p = picker();
  p.change('实验类型用途', 'local');
  p.change('搜索实验类型', 'ReadoutFreqDip');
  assert.equal(p.rows().length, 1);
  p.rows()[0].onClick();
  assert.deepEqual(p.chosen.pop(), { kind: 'reference', name: 'ReadoutFreqDip' });
  p.change('搜索实验类型', '其他测量');
  assert.equal(p.rows().length, 0);
});

test('saved-draft selection opens the existing local template even for a matched platform method', t => {
  const item = findReferenceExperiment('ReadoutFreqDip')!;
  const old = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (key: string) => key === 'qcal.manualReference.v1::' + item.id ? JSON.stringify(newReferenceDraft(item)) : null,
  } });
  t.after(() => { if (old) Object.defineProperty(globalThis, 'localStorage', old); else Reflect.deleteProperty(globalThis, 'localStorage'); });
  const p = picker();
  p.change('实验类型用途', 'saved');
  assert.deepEqual(p.rows().map(row => row.title), ['ReadoutFreqDip']);
  p.rows()[0].onClick();
  assert.deepEqual(p.chosen.pop(), { kind: 'reference', name: 'ReadoutFreqDip' });
});
