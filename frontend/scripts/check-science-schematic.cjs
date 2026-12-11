// Run against an isolated full platform with a complete console archive and QuTiP installed.
// For the residual check, provide a completed comparable job or matched pair_exchange archives
// (the synthetic pair fixture in tests/test_qutip_pair_sources.py also works in an isolated root).
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function get(page, url) {
  const response = await page.request.get(url);
  assert.equal(response.status(), 200, url + " returned " + response.status());
  return response.json();
}
const button = (scope, name) => scope.getByRole("button", { name, exact: true });

async function checkDrawing(page, origin, output) {
  const journeys = await get(page, origin + "/api/science/console/journeys");
  const entry = journeys.find(item => item.count === 8);
  assert.ok(entry, "The acceptance archive needs a completed eight-step journey");
  const journey = await get(page, origin + "/api/science/console/journeys/" + entry.id);
  await page.goto(origin + "/#manual");
  await button(page.locator(".main-nav"), "实验分析").click();
  const nav = page.getByRole("navigation", { name: "科学工具" });
  const tabs = await nav.getByRole("button").allTextContents();
  assert.deepEqual(tabs.slice(0, 5), ["脉冲时序", "信号与预补偿", "布洛赫演化", "信号原理图", "表面码"]);
  assert.deepEqual(tabs.slice(-2), ["制冷机温度", "实测对照分析"]);
  await button(nav, "信号原理图").click();
  const drawing = page.locator(".science-content .drawing-panel");
  const layer = level => page.locator('.science-content .drawing-panel[data-zoom="' + level + '"]').waitFor();
  const stepAt = i => page.locator('.journey-panel[data-step="' + i + '"][data-run="' + journey.steps[i].runId + '"]').waitFor();
  await layer(1);
  await stepAt(0);
  assert.equal(await drawing.locator("[data-device]").count(), 4);
  assert.equal(await drawing.locator(".sd-traces").count(), 0);
  assert.equal(await page.locator(".scene-panel").count(), 0);
  const box = await drawing.locator(".sd-paper").boundingBox();
  assert.ok(box && box.y < page.viewportSize().height && box.width > 300, "drawing should be on the first screen");
  await page.screenshot({ path: path.join(output, "science-schematic-1x.png") });
  await button(drawing, "放大图纸").click();
  await layer(2);
  assert.ok((await drawing.innerText()).includes("网分 P2"));
  const flow = page.locator(".journey-panel");
  const checked = [];
  for (const [i, step] of journey.steps.entries()) {
    if (i > 0) await button(flow, "下一步").click();
    await stepAt(i);
    assert.equal(await drawing.getAttribute("data-run"), step.runId);
    const handoff = await flow.locator(".journey-handoff").innerText();
    assert.ok(handoff.includes(step.rule) && handoff.includes(step.handoff), step.label);
    assert.match(await flow.locator(".journey-evidence").innerText(), /当前点 Reading/);
    if (step.inputs.length) {
      const upstream = flow.locator("details.journey-inputs");
      await upstream.locator("summary").click();
      for (const value of step.inputs) assert.ok((await upstream.innerText()).includes(value.setting));
      await upstream.locator("summary").click();
    }
    if (i === 2) {
      const traces = drawing.locator(".sd-traces");
      assert.match(await traces.innerText(), /Read in/i);
      assert.match(await traces.innerText(), /Read out/i);
      assert.equal(await traces.getByRole("img").count(), 2);
      await button(drawing, "查看 XY 控制波形").click();
      await drawing.getByRole("img", { name: /归档 XY 控制包络/ }).waitFor();
      await drawing.screenshot({ path: path.join(output, "science-schematic-2x.png") });
      await button(drawing, "放大图纸").click();
      await layer(4);
      await drawing.locator("[data-bloch-z]").waitFor();
      assert.ok((await drawing.locator(".sd-paper").textContent()).includes("芯片等效电路"));
      await drawing.screenshot({ path: path.join(output, "science-schematic-4x.png") });
      await button(drawing, "缩小图纸").click();
      await layer(2);
    }
    checked.push({ method: step.method, runId: step.runId, downstream: step.handoff });
  }
  // Reopen the deep link in a fresh document, including when it is already the current URL.
  await page.goto("about:blank");
  await page.goto(origin + "/?scienceTab=schematic#science");
  await layer(1);
  await stepAt(0);
  await flow.getByLabel("每个信号阶段停留时间").selectOption("1200");
  await button(flow, "连续回放").click();
  await stepAt(1);
  await button(flow, "暂停流程").click();
  assert.equal(await button(flow, "连续回放").getAttribute("aria-pressed"), "false");
  return { tabs, journey: entry.id, steps: checked };
}

async function checkReports(page, origin, output) {
  const nav = page.getByRole("navigation", { name: "科学工具" });
  await button(nav, "实测对照分析").click();
  const card = page.locator(".qutip-comparison");
  await card.waitFor();
  const curve = "kono24-t1-1", overlay = "kono24-t1-2";
  const api = origin + "/api/science/qutip";
  const original = await get(page, api + "/publications/curves/" + curve);
  assert.ok(original.x.length > 1 && original.x.length === original.y.length);
  await page.goto(origin + "/?qutipPublications=" + curve + "#science");
  const receipt = card.locator(".publication-calculation");
  await receipt.waitFor();
  assert.equal(await button(nav, "实测对照分析").getAttribute("aria-pressed"), "true");
  assert.equal(await card.getByLabel("实验曲线", { exact: true }).inputValue(), curve);
  await card.getByLabel("叠加实测").selectOption(overlay);
  await card.locator('svg g[data-series="overlay-0"] path').first().waitFor();
  await card.screenshot({ path: path.join(output, "science-publication-overlay.png") });

  const history = await get(page, api + "/jobs");
  let job;
  for (const entry of history.jobs.filter(j => j.status === "completed" && j.mode === "comparison")) {
    const report = await get(page, api + "/jobs/" + entry.id);
    if (report.comparison.metrics.comparableCount > 0 && report.plan.axes.length === 1) {
      job = report;
      break;
    }
  }
  const reused = Boolean(job);
  if (!job) {
    await page.goto(origin + "/?qutipSetup=1#science");
    await button(nav, "实测对照分析").click();
    await card.getByLabel("QuTiP 实验").selectOption("pair_exchange");
    await card.getByLabel("数据集", { exact: true }).selectOption("setup");
    const first = card.getByLabel("校准记录"), second = card.getByLabel("验证记录");
    assert.ok(await first.count() && await second.count(), "Provide matched pair_exchange archives in the isolated service");
    assert.ok(await first.inputValue() && await second.inputValue());
    await button(card, "模拟").click();
    await card.locator(".qutip-run").getByRole("status").filter({ hasText: "已完成" }).waitFor({ timeout: 90000 });
    const id = await card.locator(".qutip-native-process").getAttribute("data-run-id");
    job = await get(page, api + "/jobs/" + id);
  }
  await page.goto(origin + "/?qutipJob=" + job.id + "#science");
  await card.locator('.qutip-native-process[data-run-id="' + job.id + '"]').waitFor();
  assert.equal(await button(nav, "实测对照分析").getAttribute("aria-pressed"), "true");
  const link = card.getByRole("link", { name: "打开本次报告" });
  const url = new URL(await link.getAttribute("href"), page.url());
  assert.equal(url.searchParams.get("qutipJob"), job.id);
  const pairedPoints = job.comparison.rows.filter(row => Number.isFinite(row.residual));
  assert.ok(pairedPoints.length > 0);
  assert.equal(job.comparison.metrics.comparableCount, pairedPoints.length);
  for (const row of pairedPoints) assert.ok(Math.abs(row.residual - (row.measured - row.predicted)) < 1e-9);
  await card.getByRole("img", { name: "残差 · 实测 − 预测" }).waitFor();
  await card.locator(".qutip-result").screenshot({ path: path.join(output, "science-measured-residual.png") });
  return { publication: curve, overlay, publicationModelAvailable: original.calculation.available,
    residualPoints: pairedPoints.length, job: job.id, reportMode: job.mode, reusedJob: reused,
    sourceChip: job.targetSource.chipId, source: job.targetSource.id, calibration: job.calibrationSource.id };
}
async function main() {
  if (!process.argv[2] || !process.argv[3]) throw new Error("Usage: node check-science-schematic.cjs <isolated-service-url> <output-dir>");
  const origin = new URL(process.argv[2]).origin;
  const output = path.resolve(process.argv[3]);
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.QCAL_CHROME, headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const drawing = await checkDrawing(page, origin, output);
    const reports = await checkReports(page, origin, output);
    assert.deepEqual(errors, []);
    const result = { origin, drawing, reports };
    await fs.writeFile(path.join(output, "science-schematic.json"), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
