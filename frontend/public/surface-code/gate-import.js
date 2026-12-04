import { appliesToConfig, parseGateRecord } from "./gate-data.js";

let applied = null;
let clearPanel = () => {};
let updatePanel = () => {};
const percent = value => new Intl.NumberFormat("zh-CN", {maximumSignificantDigits: 8}).format(value * 100) + "%";

function recordLabel(record) {
  return [record.sourceKind === "example" ? "示例" : "导入文件", record.qubit,
    "H 平均门保真度 " + percent(record.fidelity), record.source, record.fileName].join(" · ");
}

// Bind provenance at submit time, before the asynchronous simulation starts.
export function captureGateSource(config) {
  return appliesToConfig(applied, config) ? {...applied} : null;
}

export function clearGateSource() {
  applied = null;
  clearPanel();
}

export function showGateResultSource(result, restore = false) {
  const target = document.getElementById("single-gate-result-source");
  if (!target) return;
  const record = result?.gateImport;
  const visible = appliesToConfig(record, result?.config);
  if (restore) {
    applied = visible ? {...record} : null;
    updatePanel();
  }
  target.textContent = visible ? "本次仿真 H 门参数来源 · " + recordLabel(record) : "";
  target.hidden = !visible;
}

function mountGateImport(root) {
  const form = root.closest("form");
  const input = form.elements.namedItem("one_qubit");
  root.innerHTML = '<details class="scl-gate-import"><summary>导入单比特门数据</summary>' +
    '<div class="scl-gate-files"><label>选择 JSON<input type="file" accept=".json,application/json"></label>' +
    '<a href="./h-gate.example.json" download>下载示例</a></div>' +
    '<p class="scl-gate-preview" aria-live="polite"></p>' +
    '<button type="button" class="scl-gate-apply" hidden>应用到 H 门基础模型</button></details>' +
    '<p class="scl-gate-active" aria-live="polite" hidden></p>';
  const chooser = root.querySelector('input[type="file"]');
  const preview = root.querySelector(".scl-gate-preview");
  const confirm = root.querySelector("button");
  const status = root.querySelector(".scl-gate-active");
  const custom = form.querySelector('[data-channel-editor="p_1q"] [data-mode="custom"]');
  let pending = null;
  let epoch = 0;
  function customPauli() { return custom?.getAttribute("aria-pressed") === "true"; }
  function update() {
    confirm.hidden = pending?.kind !== "h-average";
    confirm.disabled = customPauli();
    let text = "";
    if (pending?.kind === "reference") {
      text = pending.qubit + " · X/2 条件交错 RB · 首测 " + percent(pending.initialFidelity)
        + " · 独立复测 " + percent(pending.fidelity) + "。仅供对照。工作流 " + pending.source;
    } else if (pending) {
      text = recordLabel(pending) + "。全局 H 门后 X/Y/Z 总概率 " + percent(pending.p_1q) + "，位置覆盖规则优先。";
      if (customPauli()) text += " 切换至 H 门基础模型后可应用。";
    }
    if (text) preview.textContent = text;
    status.hidden = !applied;
    status.textContent = applied ? (customPauli() ? "H 基础值已导入，当前使用自定义分量 · " : "当前 H 基础值 · ") + recordLabel(applied) : "";
  }
  updatePanel = update;
  clearPanel = () => {
    epoch++;
    pending = null;
    chooser.value = "";
    preview.textContent = "";
    update();
  };
  // Called from the app on form resets, including archive/baseline restore.
  if (custom) new MutationObserver(update).observe(custom, {attributes: true, attributeFilter: ["aria-pressed"]});
  // The native form recalculates both H fields on input. Other fields do not invalidate the import.
  form.addEventListener("input", event => {
    if (!["one_qubit", "p_1q"].includes(event.target.name)) return;
    applied = null;
    update();
  });
  chooser.addEventListener("input", event => event.stopPropagation());
  chooser.addEventListener("change", async () => {
    const selection = ++epoch;
    const file = chooser.files[0];
    pending = null;
    preview.textContent = "";
    update();
    if (!file) return;
    try {
      if (file.size > 32 * 1024 * 1024) throw new Error("单门参数文件须小于或等于 32 MB。");
      const raw = await file.text();
      if (selection !== epoch) return;
      pending = {...parseGateRecord(JSON.parse(raw.replace(/^\uFEFF/, ""))), fileName: file.name};
      update();
    } catch (error) {
      if (selection !== epoch) return;
      preview.textContent = error instanceof SyntaxError ? "JSON 格式有误，请检查文件。" : error.message;
    }
  });
  confirm.addEventListener("click", () => {
    if (pending?.kind !== "h-average" || customPauli()) return;
    const source = pending;
    input.value = String(source.fidelity * 100);
    input.dispatchEvent(new Event("input", {bubbles:true}));
    applied = {...source, appliedAt: new Date().toISOString()};
    pending = null;
    preview.textContent = "";
    chooser.value = "";
    update();
  });
}

// app.js also imports the functions above. The editor is constructed by
// app.js after module evaluation, so bind once the DOM and native controls exist.
function initialize() {
  const root = document.getElementById("single-gate-import");
  if (root) mountGateImport(root);
}
if (document.readyState === "complete") initialize();
else window.addEventListener("DOMContentLoaded", initialize, {once:true});
