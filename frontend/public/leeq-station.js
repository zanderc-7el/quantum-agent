"use strict";

const el = (id) => document.getElementById(id);
const shapes = { square: "矩形", gaussian: "高斯", blackman: "Blackman" };
const settings = {
  xyFields: [
    ["xyScale", "幅度倍率"],
    ["xyWidthNs", "脉宽 (ns)"],
    ["xyShape", "包络"],
    ["xyPhaseDeg", "相位 (°)"],
    ["driveDetuningMHz", "驱动失谐 (MHz)"],
  ],
  readFields: [
    ["readAmp", "幅度 (a.u.)"],
    ["readWidthNs", "脉宽 (ns)"],
    ["readShape", "包络"],
    ["readPhaseDeg", "相位 (°)"],
    ["readDetuningMHz", "探测频偏 (MHz)"],
  ],
  gateFields: [
    ["gateStartNs", "起点 (ns)"],
    ["gateWidthNs", "窗宽 (ns)"],
  ],
};
let catalog,
  token,
  current,
  currentDetail,
  archiveOperation,
  selection = 0,
  scanRequest = 0,
  runRequest = 0,
  edits = 0;

function notice(message, error = false) {
  el("status").textContent = message;
  el("status").classList.toggle("error", error);
}

async function api(path, body) {
  const options =
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Qcal-Token": token },
          body: JSON.stringify(body),
        };
  const response = await fetch(path, options);
  if (!(response.headers.get("content-type") || "").includes("application/json")) {
    throw new Error("请用已启动的 Quantum Agent 后端或项目开发服务器打开此页。");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || "后端请求失败 " + response.status);
  return data;
}

function fillSelect(select, items) {
  select.replaceChildren(...items.map(([value, text]) => new Option(text, value)));
}
function fillQubits() {
  const qubits = catalog.chips.find((c) => c.id === el("chip").value).qubits;
  const previous = el("qubit").value;
  fillSelect(
    el("qubit"),
    qubits.map((q) => [q, q]),
  );
  if (qubits.includes(previous)) el("qubit").value = previous;
}
function buildFields() {
  for (const [group, fields] of Object.entries(settings)) {
    for (const [key, caption] of fields) {
      const label = document.createElement("label");
      label.textContent = caption;
      const isShape = key.endsWith("Shape");
      const field = document.createElement(isShape ? "select" : "input");
      field.id = key;
      if (isShape)
        fillSelect(
          field,
          catalog.shapes.map((v) => [v, shapes[v]]),
        );
      else {
        field.type = "number";
        [field.min, field.max] = catalog.limits[key];
        field.step = key.endsWith("Ns") ? "1" : "any";
        field.required = true;
      }
      label.append(field);
      el(group).append(label);
    }
  }
}
function restore() {
  for (const [field, value] of Object.entries(catalog.defaults[el("experiment").value])) el(field).value = value;
}
function draft() {
  const experiment = el("experiment").value;
  const controls = {};
  for (const key of Object.keys(catalog.defaults[experiment])) {
    controls[key] = key.endsWith("Shape") ? el(key).value : el(key).valueAsNumber;
  }
  return { chip: el("chip").value, qubit: el("qubit").value, experiment, controls };
}
function pending() {
  edits++;
  notice("参数待计算。下方继续显示上一次运行的曲线与扫描点。");
}
function fmt(value, digits = 4) {
  if (Math.abs(value) < 1e-12) return "0";
  if (Math.abs(value) < 0.001) return value.toExponential(2);
  return Number(value.toFixed(digits)).toString();
}
const svgNS = "http://www.w3.org/2000/svg";
function svgNode(tag, attrs, content) {
  const node = document.createElementNS(svgNS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (content !== undefined) node.textContent = content;
  return node;
}

// All coordinates, including real-data markers, use the same linear transforms.
function graph(target, { x, lines, measured = [], yLabel, xLabel, selected, gate, choose }) {
  const width = Math.max(250, target.clientWidth),
    height = choose ? 194 : 148;
  const left = 64,
    right = width - 14,
    top = 22,
    bottom = height - 33;
  const x0 = x[0],
    x1 = x.at(-1);
  const all = lines.flatMap((line) => line.y).concat(measured.map((p) => p.y));
  let low = Math.min(...all),
    high = Math.max(...all);
  const pad = (high - low) * 0.09 || Math.max(Math.abs(low) * 0.05, 0.01);
  low -= pad;
  high += pad;
  const X = (v) => left + ((v - x0) / (x1 - x0 || 1)) * (right - left);
  const Y = (v) => bottom - ((v - low) / (high - low)) * (bottom - top);
  const svg = svgNode("svg", {
    viewBox: "0 0 " + width + " " + height,
    role: "img",
    "aria-label": yLabel + " · " + xLabel,
  });
  const add = (tag, attrs, content) => svg.append(svgNode(tag, attrs, content));
  if (gate)
    add("rect", { x: X(gate[0]), y: top, width: X(gate[1]) - X(gate[0]), height: bottom - top, fill: "#dcece0" });
  for (let i = 0; i <= 2; i++) {
    const value = low + ((high - low) * i) / 2,
      py = Y(value);
    add("line", { x1: left, x2: right, y1: py, y2: py, stroke: "#dbe2dc" });
    add("text", { x: left - 6, y: py + 3, "text-anchor": "end" }, fmt(value, 4));
  }
  for (let i = 0; i <= 4; i++) {
    const value = x0 + ((x1 - x0) * i) / 4;
    add(
      "text",
      { x: X(value), y: bottom + 15, "text-anchor": i === 4 ? "end" : i === 0 ? "start" : "middle" },
      fmt(value, 2),
    );
  }
  add("text", { x: 5, y: 12 }, yLabel);
  add("text", { x: right, y: height - 1, "text-anchor": "end" }, xLabel);
  for (const line of lines) {
    add("polyline", {
      points: line.y.map((v, i) => X(x[i]).toFixed(2) + "," + Y(v).toFixed(2)).join(" "),
      fill: "none",
      stroke: line.color,
      "stroke-width": 2,
      "stroke-linejoin": "round",
    });
  }
  for (const p of measured) {
    if (p.role === "holdout") {
      const cx = X(p.x),
        cy = Y(p.y);
      add("path", { d: "M" + cx + " " + (cy - 3.6) + "l3.6 3.6 -3.6 3.6 -3.6 -3.6z", fill: "#815296" });
    } else add("circle", { cx: X(p.x), cy: Y(p.y), r: 2.6, stroke: "#443c5b", fill: "#fffefa" });
  }
  if (selected !== undefined) {
    const cx = X(x[selected]),
      cy = Y(lines[0].y[selected]);
    add("line", { x1: cx, x2: cx, y1: top, y2: bottom, stroke: "#0c7669", "stroke-dasharray": "3 3" });
    add("circle", { cx, cy, r: 4.5, fill: "#096f66", stroke: "white", "stroke-width": 1.5 });
  }
  if (choose)
    svg.addEventListener("click", (event) => {
      const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
      const coord = x0 + ((point.x - left) / (right - left)) * (x1 - x0);
      const nearest = x.reduce((best, v, i) => (Math.abs(v - coord) < Math.abs(x[best] - coord) ? i : best), 0);
      choose(nearest);
    });
  target.replaceChildren(svg);
}

function renderCurve() {
  const { points, unit, axis } = current;
  const key = el("channel").value,
    sourceKey = { i: "observedI", q: "observedQ" }[key];
  const measured = sourceKey
    ? points
        .filter((p) => typeof p[sourceKey] === "number")
        .map((p) => ({
          x: p.x,
          y: p[sourceKey],
          role: p.role,
        }))
    : [];
  el("trainingKey").hidden = el("holdoutKey").hidden = !measured.length;
  graph(el("curvePlot"), {
    x: points.map((p) => p.x),
    lines: [{ y: points.map((p) => p[key]), color: "#096f66" }],
    measured,
    xLabel: axis,
    yLabel: key === "p1" ? "P(1)" : key.toUpperCase() + " (" + unit + ")",
    selected: selection,
    choose: selectPoint,
  });
}

function wave(id, values, origin, unit, gate) {
  const x = values.i.map((_, i) => origin + i);
  // Show the idle sample immediately before each pulse, and the end of the XY pulse.
  x.unshift(origin - 1);
  const i = [0, ...values.i],
    q = [0, ...values.q];
  if (id === "xyPlot") {
    x.push(origin + values.i.length);
    i.push(0);
    q.push(0);
  }
  graph(el(id), {
    x,
    lines: [
      { y: i, color: "#096f66" },
      { y: q, color: "#a84c27" },
    ],
    xLabel: "序列时间 (ns)",
    yLabel: unit,
    gate,
  });
}
function scopeTrace(target, peakLabel, samples, unit, start, gate, color) {
  const magnitude = samples.i.map((i, k) => Math.hypot(i, samples.q[k]));
  const peak = Math.max(...magnitude);
  const toX = (t) => 2 + ((t + 1) * 316) / magnitude.length;
  const toY = (v) => 27 - (24 * v) / (peak || 1);
  const points = ["2,27", ...magnitude.map((v, k) => toX(k).toFixed(2) + "," + toY(v).toFixed(2))];
  const left = toX(gate[0] - start);
  el(target).replaceChildren(
    svgNode("rect", { x: left, width: toX(gate[1] - start) - left, y: 0, height: 30, fill: "#dcece0" }),
    svgNode("line", { x1: 2, x2: 318, y1: 27, y2: 27, stroke: "#bfcec3" }),
    svgNode("polyline", { points: points.join(" "), fill: "none", stroke: color, "stroke-width": 1.6 }),
  );
  el(peakLabel).textContent = "峰值 " + fmt(peak, 4) + " " + unit;
}

function renderPoint(p, idx) {
  currentDetail = p;
  selection = idx;
  el("output").dataset.index = idx;
  el("scan").value = idx;
  el("position").textContent = idx + 1 + " / " + current.points.length;
  renderCurve();
  const c = current.recipe.controls;
  scopeTrace("inScope", "inPeak", p.readIn, "a.u.", p.readStartNs, p.gateNs, "#096f66");
  scopeTrace("outScope", "outPeak", p.readOut, current.unit, p.readStartNs, p.gateNs, "#a84c27");
  el("scopeTime").textContent =
    "共用时轴 " +
    (p.readStartNs - 1) +
    "–" +
    (p.readStartNs + p.readIn.i.length - 1) +
    " ns · 各轨独立幅标 · 浅绿为采集窗";
  el("meanI").textContent = fmt(p.i, 6) + " " + current.unit;
  el("meanQ").textContent = fmt(p.q, 6) + " " + current.unit;
  el("gateLabel").textContent = "积分窗 [" + p.gateNs.join(", ") + ") ns · " + c.gateWidthNs + " 个复数采样取均值";
  el("driveLabel").textContent =
    shapes[c.xyShape] +
    " · " +
    fmt(p.driveMHz) +
    " MHz · " +
    fmt(p.driveAmplitude) +
    " a.u. · " +
    c.xyPhaseDeg +
    "°";
  el("readLabel").textContent =
    shapes[c.readShape] + " · " + fmt(p.readMHz) + " MHz · " + c.readWidthNs + " ns · " + c.readPhaseDeg + "°";
  el("stateLabel").textContent = "t = " + p.readStartNs + " ns · LeeQ 两能级旋转坐标系";
  el("pop").textContent = fmt(p.p1 * 100, 2) + "%";
  el("matrix").replaceChildren();
  for (let row = 0; row < 2; row++)
    for (let col = 0; col < 2; col++) {
      const span = document.createElement("span");
      const re = p.rho.real[row][col],
        im = p.rho.imag[row][col];
      span.textContent =
        fmt(re, 3) + (Math.abs(im) < 0.0005 ? "" : (im < 0 ? " − " : " + ") + fmt(Math.abs(im), 3) + "i");
      el("matrix").append(span);
    }
  wave("xyPlot", p.xy, 0, "a.u.");
  wave("inPlot", p.readIn, p.readStartNs, "a.u.", p.gateNs);
  wave("outPlot", p.readOut, p.readStartNs, current.unit, p.gateNs);
}

function renderEvidence() {
  const { record, score, unit } = current;
  const src = el("source");
  src.replaceChildren();
  if (!record) {
    el("score").textContent = "工程示例参数，此芯片、比特和实验组合尚无对应实测曲线。";
    return;
  }
  const text = score
    ? score.train +
      " 个标定点 · " +
      score.count +
      " 个留出点。留出 RMSE　I " +
      fmt(score.rmseI, 5) +
      " " +
      unit +
      (score.rmseQ === null ? "" : "　Q " + fmt(score.rmseQ, 5) + " " + unit) +
      "。"
    : "参数已改变。实测标记保留作参考，本次预测不计算同条件误差。";
  el("score").textContent = text;
  const link = document.createElement("a");
  link.href = record.url;
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent =
    (current.recipe.experiment === "rabi" ? "Kono 等 · 幅度 Rabi" : "Sett 等 · 裸腔 S21") + "原始记录 ↗";
  const note =
    current.recipe.experiment === "rabi"
      ? "该记录仅标定接收 I，Q 为模型预测。"
      : "裸腔记录仅标定基态腔谱与接收链。";
  src.append(link, "　" + record.quantity + "。" + note + "逐时刻波形与量子态均为模型重建。");
}

async function selectPoint(idx) {
  if (!current) return;
  const version = ++scanRequest,
    run = current;
  try {
    const data = await api("/api/science/leeq/point", { ...run.recipe, runId: run.runId, index: idx });
    if (version === scanRequest && current === run && data.runId === run.runId)
      renderPoint(data.point, data.index);
  } catch (e) {
    if (version === scanRequest && current === run) {
      el("scan").value = selection;
      notice(e.message, true);
    }
  }
}

async function simulate(event) {
  event?.preventDefault();
  const request = ++runRequest,
    originalEdits = edits;
  const recipe = draft();
  el("compute").disabled = true;
  notice("后端正在编译脉冲并计算扫描点…");
  try {
    const data = await api("/api/science/leeq/simulate", recipe);
    if (request !== runRequest) return;
    scanRequest++;
    current = data;
    archiveOperation = crypto.randomUUID();
    const { station, engine, runId } = data;
    const chip = catalog.chips.find((c) => c.id === recipe.chip);
    el("output").hidden = false;
    el("output").dataset.runId = runId;
    el("engine").textContent = engine.name + " · " + engine.version;
    el("curveTitle").textContent = catalog.experiments[recipe.experiment];
    el("runLabel").textContent = chip.label + " / " + recipe.qubit + " · " + runId.slice(0, 10);
    el("equipment").textContent = station.label + " · " + station.sampleRateMSps + " MS/s";
    el("routeQubit").textContent = recipe.qubit;
    for (const [id, port] of [
      ["xyPort", "XY"],
      ["inPort", "Read in"],
      ["outPort", "Read out"],
    ]) {
      el(id).textContent = "板 / 通道 " + station.ports[port].join(" / ");
    }
    el("pole").textContent =
      "模型腔频 |0〉 " +
      fmt(data.cavity.groundMHz, 3) +
      " MHz · |1〉 " +
      fmt(data.cavity.excitedMHz, 3) +
      " MHz · 加载线宽 " +
      fmt(data.cavity.linewidthMHz, 3) +
      " MHz";
    el("purpose").textContent =
      recipe.experiment === "rabi"
        ? "逐档改变 XY 幅度，比较同一读出脉冲经过耦合腔后的响应。曲线的每一点均来自该档的采集窗。"
        : "逐点改变 Read in 的频率，接收端同时记录幅度与相位。选择共振附近的点可观察腔场的建立与衰减。";
    el("scan").max = data.points.length - 1;
    renderPoint(data.point, data.index);
    renderEvidence();
    if (edits === originalEdits)
      notice("计算完成 · " + data.points.length + " 个扫描点。点击曲线或拖动滑块查看对应信号。");
    else notice("运行已完成，输入栏另有尚未计算的改动。");
  } catch (e) {
    if (request === runRequest) notice(e.message, true);
  } finally {
    if (request === runRequest) el("compute").disabled = false;
  }
}

async function openArchivedScope() {
  const run = current, index = selection, button = el("archiveScope");
  if (!run) return;
  button.disabled = true;
  try {
    const archived = await api("/api/science/console/runs", {...run.recipe, operationId: archiveOperation});
    if (archived.modelId !== run.runId) throw new Error("当前模型版本和归档不一致，请重新计算后再打开。");
    const url = new URL("experiment-console.html", document.baseURI);
    url.search = new URLSearchParams({run: archived.id, point: String(index), view: "bench", stage: "output"});
    location.assign(url);
  } catch (e) {
    notice(e.message, true);
  } finally {
    button.disabled = false;
  }
}

async function start() {
  try {
    const [meta, session] = await Promise.all([api("/api/science/leeq/catalog"), api("/api/session")]);
    catalog = meta;
    token = session.token;
    fillSelect(
      el("chip"),
      catalog.chips.map((c) => [c.id, c.label]),
    );
    fillQubits();
    fillSelect(el("experiment"), Object.entries(catalog.experiments));
    buildFields();
    restore();
    el("chip").addEventListener("change", fillQubits);
    el("experiment").addEventListener("change", restore);
    el("settings").addEventListener("input", pending);
    el("settings").addEventListener("submit", simulate);
    el("reset").addEventListener("click", () => {
      restore();
      pending();
    });
    el("archiveScope").addEventListener("click", openArchivedScope);
    el("channel").addEventListener("change", renderCurve);
    el("scan").addEventListener("input", (event) => selectPoint(Number(event.target.value)));
    let lastWidth;
    new ResizeObserver((entries) => {
      const width = Math.round(entries[0].contentRect.width);
      if (width !== lastWidth && currentDetail) renderPoint(currentDetail, selection);
      lastWidth = width;
    }).observe(el("curvePlot"));
    await simulate();
  } catch (e) {
    notice(e.message, true);
  }
}
start();
