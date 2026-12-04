import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { appliesToConfig, parseGateRecord } from "../public/surface-code/gate-data.js";

const example = JSON.parse(readFileSync(new URL("../public/surface-code/h-gate.example.json", import.meta.url), "utf8"));
const measurement = {...example, sourceKind: "measurement", source: "H 门交付记录 17"};

test("the downloadable example and fraction input map to the same total Pauli probability", () => {
  const result = parseGateRecord(example);
  assert.equal(result.sourceKind, "example");
  assert.equal(result.kind, "h-average");
  assert.ok(Math.abs(result.p_1q - .003) < 1e-15);
  assert.equal(parseGateRecord({...measurement, value:.998, unit:"fraction"}).p_1q, result.p_1q);
  assert.equal(parseGateRecord({...measurement, value:100}).p_1q, 0);
  assert.equal(parseGateRecord(measurement).source, measurement.source);
});

test("ambiguous gates, units, quality measures, identities and out-of-model probabilities are rejected", () => {
  for (const change of [
    {gate:"X/2"}, {gate:"CZ"}, {gate:undefined}, {metric:"readout_fidelity"}, {metric:"clifford_fidelity"},
    {metric:"gate_fidelity"}, {unit:undefined}, {unit:"dB"}, {source:" "}, {qubit:""}, {sourceKind:"unknown"},
    {value:"99.9"}, {value:null}, {value:NaN}, {value:Infinity}, {value:50}, {value:101}, {schema:"ignored"},
  ]) {
    assert.throws(() => parseGateRecord({...measurement, ...change}));
  }
});

test("simulation evidence follows the sampled global H noise, including zero; H Pauli overrides take precedence", () => {
  const record = parseGateRecord(example);
  const otherParams = {p_1q: .003, p_2q: .02, p_measure:.056};
  assert.equal(appliesToConfig(record, {noise:otherParams, channels:{p_2q:{ZZ:.001}}}), true);
  assert.equal(appliesToConfig(record, {noise:otherParams, channels:{p_1q:{X:.003}}}), false);
  assert.equal(appliesToConfig(record, {noise:{...otherParams, p_1q:.01}}), false);
  assert.equal(appliesToConfig(parseGateRecord({...measurement, value:100}), {noise:{p_1q:0}}), true);
  assert.equal(appliesToConfig(null, {noise:otherParams}), false);
});

test("a paired X/2 measurement from the reader export is reference-only and retains its operation IDs", () => {
  const shared = {sourceWorkflowId:"child", attemptId:"attempt-2", interval95:[.97, .999]};
  const fidelity = [
    {...shared, role:"首测", operationId:"select", value:.98},
    {...shared, role:"独立复测", operationId:"repeat", value:.99},
  ];
  const base = {schema:"qcal-reader-report/1", title:"Q11 测量报告", workflowId:"wf", smartGate:{verified:true, fidelity}};
  const record = parseGateRecord(base);
  assert.equal(record.kind, "reference");
  assert.equal(record.qubit, "Q11");
  assert.equal(record.operationId, "repeat");
  assert.equal(record.initialFidelity,.98);
  assert.equal(record.fidelity,.99);
  assert.equal(appliesToConfig(record, {noise:{p_1q:.015}}), false);
  assert.throws(() => parseGateRecord({...base, smartGate:{verified:false, fidelity}}));
  assert.throws(() => parseGateRecord({...base, smartGate:{verified:true, fidelity:[fidelity[0], {...fidelity[1], operationId:"select"}]}}));
  assert.throws(() => parseGateRecord({...base, smartGate:{verified:true, fidelity:[fidelity[0], {...fidelity[1], attemptId:"stale"}]}}));
});
