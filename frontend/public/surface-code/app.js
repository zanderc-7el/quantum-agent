import { surfaceFetch } from "./api.js";
import { captureGateSource, showGateResultSource, clearGateSource } from "./gate-import.js";
import { renderOverview, renderAnalysis } from "./analysis.js";

import { initHardware } from "./hardware.js";
import { initLayout } from "./layout.js";
import { initCircuit } from "./circuit.js";

const $ = (selector) => document.querySelector(selector);
const form = $("#config-form");
const field = (name) => form.elements.namedItem(name);
const numeric = (name) => field(name).valueAsNumber;
const gateInputs = [
  {probability: "p_1q", fidelity: "one_qubit", factor: 1.5},
  {probability: "p_2q", fidelity: "two_qubit", factor: 1.25},
];
const gateKeys = gateInputs.map(gate => gate.probability);
const enteredFidelities = new Set();
const idleKeys = ["p_idle", "p_measure_idle"];
const noiseKeys = [...gateKeys, ...idleKeys, "p_measure", "p_reset"];
const timingKeys = ["t1_us", "t2_us", "one_qubit_ns", "two_qubit_ns", "measurement_ns"];
const timingDefaults = [60, 50, 25, 50, 500];
const noiseLimits = {p_1q: 75, p_2q: 93.75, p_idle: 75, p_measure_idle: 75, p_measure: 100, p_reset: 100};
const baseline = {
  basis: "Z", distance: 3, rounds: 3, shots: 20000, seed: 20261028,
  noise: {p_1q: .001, p_2q: .01, p_idle: .001, p_measure_idle: .02, p_measure: .05, p_reset: .005},
};
const storeKey = "qcal.surface-code:last-results:v1";
const viewNames = { workbench: "仿真工作台", analysis: "数据分析", replay: "错误回放" };
let current = null;
let previous = null;
let activeView = "workbench";
let busy = false;
let errorMessage = "";
let source = "";
let manualIdle = [.1, 2];
let replayController;
let replayImport;
let analysisRenderedFor = null;

function compact(value) {
  return Number.isFinite(value) ? String(Number(value.toPrecision(13))) : "";
}

// Both fields describe the same baseline channel. Track direct fidelity input per gate
// so converting H never changes the CZ probability or its recorded calibration.
function syncGateInput(gate, fromFidelity) {
  if (fromFidelity) {
    field(gate.probability).value = compact((100 - numeric(gate.fidelity)) * gate.factor);
  } else {
    field(gate.fidelity).value = compact(100 - numeric(gate.probability) / gate.factor);
  }
}

function timingPreview() {
  if (!field("useTiming").checked) return;
  const alpha = (1 / numeric("t1_us") + 2 / numeric("t2_us")) / 3000;
  const percentages = ["one_qubit_ns","measurement_ns"].map(k => {
    const ns=numeric(k);
    if(field("timing_model").value!=="pauli_twirl") return -75*Math.expm1(-alpha*ns);
    // (3 - exp(-t/T1) - 2 exp(-t/T2)) / 4; avoid cancellation at short times.
    return -25*(Math.expm1(-ns/1000/numeric("t1_us"))+2*Math.expm1(-ns/1000/numeric("t2_us")));
  });
  idleKeys.forEach((key, i) => { field(key).value = compact(percentages[i]); });
}

function syncTiming() {
  const enabled = field("useTiming").checked;
  $("#timing-fields").hidden = !enabled;
  for (const key of timingKeys) field(key).disabled = !enabled;
  for (const key of idleKeys) field(key).disabled = enabled;
  timingPreview();
}

function validateValues() {
  for (const key of noiseKeys) {
    const input = field(key);
    input.setCustomValidity(!input.disabled && numeric(key) >= noiseLimits[key] ? "本模型要求该概率小于 " + noiseLimits[key] + "%。" : "");
  }
  for (const [key, limit] of [["one_qubit", 50], ["two_qubit", 25]]) {
    field(key).setCustomValidity(!field(key).disabled && enteredFidelities.has(key) && numeric(key) <= limit ? "本模型要求该平均门保真度大于 " + limit + "%。" : "");
  }
  field("t2_us").setCustomValidity(!field("t2_us").disabled && numeric("t2_us") > 2 * numeric("t1_us") ? "T₂ 须小于或等于 2 × T₁。" : "");
}

function basicConfig() {
  const cfg = {
    basis: field("basis").value, distance: Number(field("distance").value), rounds: numeric("rounds"), shots: numeric("shots"), seed: numeric("seed"),
    noise: Object.fromEntries(noiseKeys.map(key => [key, numeric(key) / 100])),
  };
  if (enteredFidelities.size) {
    cfg.fidelities = {};
    for (const gate of gateInputs) {
      if (!enteredFidelities.has(gate.fidelity)) continue;
      const fidelity = numeric(gate.fidelity) / 100;
      cfg.fidelities[gate.fidelity] = fidelity;
      cfg.noise[gate.probability] = gate.factor * (1 - fidelity);
    }
  }
  if (field("useTiming").checked) cfg.timing = Object.fromEntries(timingKeys.map(key => [key, numeric(key)]));
  if (cfg.timing && field("timing_model").value === "pauli_twirl") cfg.timing.model = "pauli_twirl";
  return cfg;
}

const hardware = initHardware($("#noise-editor"), basicConfig, () => {
  errorMessage = "";
  updateStatus();
  schedulePreview();
});
const layoutView = initLayout($("#layout-content"));
const circuitView = initCircuit($("#circuit-content"));
$("#circuit-content").addEventListener("edit-noise-position", e => hardware.editSite(e.detail));
function readConfig() { return {...basicConfig(), ...hardware.read()}; }
function schedulePreview() {
  if (activeView !== "workbench") return;
  const config = readConfig();
  $("#draft-distance").textContent = "d = " + config.distance;
  if (field("rounds").validity.valid) layoutView.update({distance:config.distance, basis:config.basis, rounds:config.rounds});
  const notice = $("#preview-state");
  const noiseError = hardware.error();
  if (!form.checkValidity() || noiseError) {
    circuitView.suspend();
    notice.textContent = noiseError || "输入未完成，图中保留最近一次有效配置。";
    return;
  }
  notice.textContent = "";
  // Sampling settings do not alter the physical circuit.
  const {shots, seed, ...physical} = config;
  circuitView.update(physical);
}

function fillForm(config) {
  clearGateSource();
  field("distance").value = config.distance ?? 3;
  field("timing_model").value = config.timing?.model || "isotropic";
  for (const key of ["basis", "rounds", "shots", "seed"]) field(key).value = config[key];
  noiseKeys.forEach(key => { field(key).value = compact(100 * config.noise[key]); });
  manualIdle = idleKeys.map(key => field(key).value);
  enteredFidelities.clear();
  for (const gate of gateInputs) {
    if (config.fidelities && Object.hasOwn(config.fidelities, gate.fidelity)) {
      field(gate.fidelity).value = compact(config.fidelities[gate.fidelity] * 100);
      enteredFidelities.add(gate.fidelity);
    } else syncGateInput(gate, false);
  }
  field("useTiming").checked = Boolean(config.timing);
  timingKeys.forEach((key, i) => { field(key).value = config.timing?.[key] ?? timingDefaults[i]; });
  syncTiming();
  hardware.fill(config);
  validateValues();
}

function stable(value) {
  if (Array.isArray(value)) return value.map(stable);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort().map(k=>[k, stable(value[k])]));
  return typeof value === "number" ? Number(value.toPrecision(12)) : value;
}
function pauliTerms(table) {
  // Older saved tables may explicitly include identity or omit zero-probability outcomes.
  return Object.fromEntries(Object.entries(table).filter(([word,p]) => word !== "I" && word !== "II" && p !== 0));
}

function comparable(cfg) {
  const channels = Object.fromEntries(Object.entries(cfg.channels || {}).map(([key,table]) => [key,pauliTerms(table)]));
  const overrides = (cfg.overrides || []).map(rule => rule.probabilities
    ? {...rule, probabilities:pauliTerms(rule.probabilities)} : rule);
  // Input fields show percentages with display rounding; compare identical units and precision.
  const rounded = (n) => Number.isFinite(n) ? Math.round(n * 1e11) / 1e11 : null;
  return JSON.stringify([cfg.distance ?? 3,cfg.basis,cfg.rounds,cfg.shots,cfg.seed,...noiseKeys.map(k => rounded(cfg.noise[k])),
    stable(cfg.fidelities || {}),
    cfg.timing ? [...timingKeys.map(k => rounded(cfg.timing[k])),cfg.timing.model||"isotropic"] : null,
    stable(channels), stable(overrides)]);
}

function resultsMatchForm() {
  return current && comparable(current.config) === comparable(readConfig()) && form.checkValidity() && !hardware.error();
}

function updateStatus() {
  const channelConfig = hardware.read().channels || {};
  for (const key of noiseKeys) {
    const input = field(key);
    const custom = Object.hasOwn(channelConfig, key);
    // If an inherited input is incomplete, let the user finish it before locking it.
    const validBaseline = numeric(key) >= 0 && numeric(key) < noiseLimits[key];
    input.disabled = (custom && validBaseline) || (idleKeys.includes(key) && field("useTiming").checked);
    const label = input.closest("label");
    label.classList.toggle("channel-replaced", custom);
    label.title = custom ? "此处保留基础值。当前使用本卡内的自定义 Pauli 概率。" : "";
  }
  for (const gate of gateInputs) field(gate.fidelity).disabled = field(gate.probability).disabled;
  const summary = $("#draft-summary");
  if (summary) {
    summary.querySelector('[data-field="basis"]').textContent = field("distance").value ? `${field("basis").value} · d = ${field("distance").value}` : field("basis").value;
    summary.querySelector('[data-field="rounds"]').textContent = field("rounds").value || "—";
    summary.querySelector('[data-field="shots"]').textContent = Number.isFinite(numeric("shots")) ? numeric("shots").toLocaleString("zh-CN") : "—";
  }
  const button = $("#run-button");
  button.disabled = busy;
  button.dataset.loading = String(busy);
  button.querySelector("span").textContent = busy ? "计算中" : "运行仿真";
  const mobileButton = $("#run-from-form");
  mobileButton.disabled = busy;
  mobileButton.dataset.loading = String(busy);
  mobileButton.querySelector("span").textContent = busy ? "计算中" : "运行并查看结果";
  const status = $("#result-state");
  let tone = "ready";
  let label = source === "archive" ? "上次运行结果" : "当前配置已完成";
  if (busy) [tone, label] = ["working", current ? "正在计算，暂示上次结果" : "正在计算"];
  else if (errorMessage) [tone, label] = ["error", current ? "计算未完成，保留上次结果" : "尚无仿真结果"];
  else if (!resultsMatchForm()) [tone, label] = ["dirty", current ? "参数已修改，待重跑" : "等待运行"];
  status.dataset.tone = tone;
  status.textContent = label;
  const info = $("#form-message");
  info.hidden = !(errorMessage || hardware.error());
  info.textContent = errorMessage || hardware.error();
}

function showEmpty(container, title, message, link = false) {
  const box = document.createElement("div");
  box.className = "app-empty";
  const heading = document.createElement("strong");
  heading.textContent = title;
  const copy = document.createElement("p");
  copy.textContent = message;
  box.append(heading, copy);
  if (link) {
    const anchor = document.createElement("a");
    anchor.className = "text-action";
    anchor.href = "#workbench";
    anchor.textContent = "前往仿真工作台";
    box.append(anchor);
  }
  container.replaceChildren(box);
}

function renderActiveAnalysis() {
  if (activeView !== "analysis") return;
  $("#analysis-scope").textContent=current&&!resultsMatchForm()?"工作台有尚未运行的修改。此页显示最近一次成功采样的配置与结果。":"";
  if (!current) {
    showEmpty($("#analysis-content"), "等待仿真结果", busy ? "正在计算当前配置。" : "先在工作台运行一组参数。", true);
    return;
  }
  if (analysisRenderedFor !== current) {
    renderAnalysis($("#analysis-content"), current, previous);
    analysisRenderedFor = current;
  }
}

function validResult(result) {
  return result && result.config?.noise && ["Z","X"].includes(result.config.basis) &&
    [...field("distance").options].some(option => Number(option.value) === (result.config.distance ?? 3)) &&
    noiseKeys.every(k => Number.isFinite(result.config.noise[k])) && Number.isFinite(result.rate?.rate) &&
    Number.isInteger(result.rate.shots) && Array.isArray(result.budgets) && result.budgets.length === 6;
}

function cacheResults() {
  try { localStorage.setItem(storeKey, JSON.stringify({current, previous})); }
  catch { /* The live session stays usable when browser storage is unavailable. */ }
}

function present(result, origin) {
  if (current && comparable(current.config) !== comparable(result.config)) previous = current;
  current = result;
  source = origin;
  renderOverview($("#overview-content"), current);
  showGateResultSource(result, origin === "archive");
  renderActiveAnalysis();
}

async function run(config) {
  if (busy) return;
  const importedGate = captureGateSource(config);
  busy = true;
  errorMessage = "";
  updateStatus();
  renderActiveAnalysis();
  try {
    const response = await surfaceFetch("simulate", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(config),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "本地计算服务暂不可用。");
    if (!validResult(data)) throw new Error("本地服务返回的结果不完整，请重新运行。");
    if (importedGate) data.gateImport = importedGate;
    present(data, "run");
    cacheResults();
    if (activeView === "replay") replayController?.refresh?.();
  } catch (error) {
    errorMessage = error instanceof TypeError ? "无法连接本地仿真服务，请检查启动窗口后重试。" : error.message;
    if (!current) showEmpty($("#overview-content"), "未能取得仿真结果", errorMessage);
  } finally {
    busy = false;
    updateStatus();
    renderActiveAnalysis();
  }
}

function replayConfig(){
  return form.checkValidity()&&!hardware.error()?readConfig():(current?.config||baseline);
}
async function openReplay() {
  $("#replay-scope").textContent=form.checkValidity()&&!hardware.error()?"回放采用工作台当前设置的噪声通道和解码图。":"工作台输入尚未完成，回放采用上次有效配置。";
  try {
    if (replayController) {
      replayController.refresh();
      return;
    }
    replayImport ??= import("./replay.js");
    const {initReplay} = await replayImport;
    if (activeView === "replay" && !replayController) {
      replayController = initReplay($("#replay-content"), replayConfig);
    }
  } catch (error) {
    replayImport = null;
    showEmpty($("#replay-content"), "回放模块未能载入", error.message);
  }
}

function navigate() {
  const hash = location.hash.slice(1);
  activeView = Object.hasOwn(viewNames, hash) ? hash : "workbench";
  for (const [key, name] of Object.entries(viewNames)) {
    const visible = activeView === key;
    document.getElementById("view-" + key).hidden = !visible;
    const link = document.querySelector('[data-nav="' + key + '"]');
    if (visible) {
      link.setAttribute("aria-current", "page");
      document.title = name + " · 表面码实验台";
    } else link.removeAttribute("aria-current");
  }
  if (activeView === "workbench") schedulePreview();
  if (activeView === "analysis") renderActiveAnalysis();
  if (activeView === "replay") openReplay();
  else replayController?.pause?.();
}

form.addEventListener("input", (event) => {
  errorMessage = "";
  const name = event.target.name;
  if (!name) return;
  if (["distance","basis","rounds"].includes(name)) hardware.geometryChanged();
  const gate = gateInputs.find(g => name === g.probability || name === g.fidelity);
  if (gate) {
    const fromFidelity = name === gate.fidelity;
    if (fromFidelity) enteredFidelities.add(name);
    else enteredFidelities.delete(gate.fidelity);
    syncGateInput(gate, fromFidelity);
  }
  if (name === "useTiming") {
    if (field("useTiming").checked) manualIdle = idleKeys.map(key => field(key).value);
    else idleKeys.forEach((key, i) => { field(key).value = manualIdle[i]; });
    syncTiming();
  }
  if (timingKeys.includes(name) || name === "timing_model") timingPreview();
  hardware.refresh();
  validateValues();
  updateStatus();
  schedulePreview();
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  validateValues();
  if (!form.reportValidity()) return;
  if (hardware.error()) { hardware.focusError(); updateStatus(); return; }
  const scrollToResult = event.submitter?.id === "run-from-form";
  await run(readConfig());
  if (scrollToResult && !errorMessage && activeView === "workbench") {
    $(".result-header").scrollIntoView({block: "start"});
  }
});
$("#reset-button").addEventListener("click", () => {
  errorMessage = "";
  fillForm(baseline);
  updateStatus();
  schedulePreview();
});
$("#jump-config").addEventListener("click", () => {
  $("#hardware-region").scrollIntoView({block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth"});
});
$("#jump-circuit").onclick=()=>$("#circuit-content").scrollIntoView({block:"start"});
window.addEventListener("hashchange", () => { navigate(); window.scrollTo(0, 0); });

fillForm(baseline);
navigate();
updateStatus();

// Browsing a prior result is explicit; entering the workbench never samples.
try {
  const saved = JSON.parse(localStorage.getItem(storeKey) || "null");
  if (validResult(saved?.current)) {
    const restore = $("#restore-result");
    restore.hidden = false;
    restore.onclick = () => {
      if (busy) return;
      previous = validResult(saved.previous) ? saved.previous : null;
      fillForm(saved.current.config);
      present(saved.current, "archive");
      updateStatus();
      schedulePreview();
    };
  }
} catch { /* A fresh workbench also works with browser storage disabled. */ }
