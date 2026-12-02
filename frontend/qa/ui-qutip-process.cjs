// Run against the local workbench. Only the selected publication calculations may write.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.env.QCAL_BROWSER_QUTIP_URL ?? "http://127.0.0.1:8765";
  const output = process.argv[2] && path.resolve(process.argv[2]);
  if (output) fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.QCAL_CHROME ?? "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1500, height: 1050 }, locale: "zh-CN" });
    const errors = [], unexpectedWrites = [], receipts = [];
    const gunyho = "gunyho-bolometer-characterization-timetrace-74-0", arnold = "arnold-converted-ramsey-mean";
    const singh = "singh-20240921-021711-742-85c5bd-y0";
    const publications = "/api/science/qutip/publications/";
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/**", route => {
      const request = route.request();
      const pathname = new URL(request.url()).pathname;
      if (request.method() === "GET" || (request.method() === "POST" &&
          (pathname === "/api/science/qutip/jobs" ||
          [gunyho, arnold].some(id => pathname === publications + "curves/" + id + "/calculations"))))
        return route.continue();
      unexpectedWrites.push(pathname);
      return route.abort();
    });
    async function get(relative) {
      const res = await page.request.get(origin + relative);
      assert.ok(res.ok(), `${res.status()} ${relative}`);
      return res.json();
    }
    const region = page.getByRole("region", { name: "QuTiP 运算过程", exact: true });
    async function open(id) {
      await page.goto(origin + "/?qutipPublications=" + id + "#science");
      await region.waitFor();
      assert.equal(await page.getByLabel("实验曲线", { exact: true }).inputValue(), id);
      await page.locator('.pub-chart svg [data-series="measured"]').waitFor();
      assert.equal(await page.locator('.pub-chart [data-series="qutip"],.pub-chart [data-series="author"]').count(), 0);
      assert.equal(await page.locator('.pub-evidence').getByText(/RMSE/).count(), 0);
      assert.equal(await region.getAttribute("data-run-id"), "");
    }
    async function calculate(id, count, expectedScored) {
      const endpoint = publications + "curves/" + id + "/calculations";
      const created = page.waitForResponse(r =>
        r.request().method() === "POST" && new URL(r.url()).pathname === endpoint);
      await region.getByRole("button", { name: /^(模拟|重新模拟)$/ }).click();
      const response = await created;
      assert.ok(response.ok(), `${response.status()} ${endpoint}`);
      const started = await response.json();
      assert.equal(started.curveId, id);
      await page.waitForFunction(runId => {
        const panel = document.querySelector('[data-run-id="' + runId + '"]');
        return ["completed", "failed"].includes(panel?.getAttribute("data-run-status"));
      }, started.id, { timeout: 45000 });
      const run = await get(publications + "calculations/" + started.id);
      assert.equal(run.status, "completed", run.error);
      assert.equal(await region.getAttribute("data-run-id"), run.id);
      assert.ok(run.steps.length >= 4);
      assert.ok(run.steps.every(s => s.status === "completed" && s.startedAt && s.finishedAt && s.elapsedMs >= 0));
      assert.ok(run.startedAt && run.finishedAt && run.elapsedMs >= 0);
      assert.match(JSON.stringify(run.steps), /mesolve/i);
      assert.equal(run.result.x.length, count);
      const comparison = run.result.comparison;
      assert.equal(comparison.engine, "QuTiP");
      assert.equal(comparison.simulation.length, count);
      assert.equal(comparison.metrics.count, expectedScored);
      assert.ok(Number.isFinite(comparison.metrics.rmse));
      const stepElements = region.locator("li[data-step]");
      assert.equal(await stepElements.count(), run.steps.length);
      assert.deepEqual(await stepElements.evaluateAll(rows => rows.map(li => li.dataset.step)), run.steps.map(s => s.key));
      const solver = stepElements.filter({ has: page.locator('summary', { hasText: /积分|求解/ }) }).first();
      await solver.locator("summary").click();
      assert.match(await solver.innerText(), /mesolve/i);
      await page.locator('.pub-chart svg [data-series="qutip"]').waitFor();
      await page.locator('.pub-chart svg [data-series="measured"]').waitFor();
      receipts.push({ id: run.id, curveId: id, steps: run.steps, elapsedMs: run.elapsedMs,
        observedPoints: count, scored: comparison.metrics.count, rmse: comparison.metrics.rmse });
      return run;
    }
    await open(gunyho);
    const voltage = await calculate(gunyho, 100, 25);
    assert.equal(voltage.result.y_unit, "V");
    if (output) await region.screenshot({ path: path.join(output, "gunyho-process.png") });
    await page.reload();
    await region.getByRole("button", { name: "模拟", exact: true }).waitFor();
    assert.equal(await region.getAttribute("data-run-id"), "");
    assert.equal(await page.locator('.pub-chart [data-series="qutip"]').count(), 0);
    await open(arnold);
    const first = await calculate(arnold, 85, 21);
    await page.locator('.pub-chart svg [data-series="author"]').waitFor();
    const repeat = await calculate(arnold, 85, 21);
    assert.notEqual(repeat.id, first.id);
    assert.deepEqual(repeat.result.comparison.simulation, first.result.comparison.simulation);
    if (output) await region.screenshot({ path: path.join(output, "ramsey-process.png") });
    const histogram = "gunyho-shots-i-0";
    await open(histogram);
    assert.equal(await region.getAttribute("data-run-status"), "unavailable");
    assert.equal(await region.getByRole("button", { name: /^(模拟|重新模拟)$/ }).count(), 0);
    await region.getByRole("button", { name: /打开.*示例/ }).click();
    await region.getByRole("button", { name: "模拟", exact: true }).waitFor();
    await open(singh);
    assert.equal(await region.getAttribute("data-run-status"), "unavailable");
    assert.match(await region.innerText(), /TMON6/);
    async function nativeRun(button) {
      const route = "/api/science/qutip/jobs";
      const created = page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === route);
      await button.click();
      const response = await created;
      assert.ok(response.ok(), String(response.status()));
      const request = response.request().postDataJSON();
      assert.equal(request.calibrationId, "q11-rabi-amplitude-measure");
      assert.equal(request.targetId, "q11-rabi-amplitude-verify");
      const { id } = await response.json();
      await page.locator(".qutip-run").getByRole("status").filter({ hasText: "已完成" }).waitFor({ timeout: 45000 });
      assert.equal(await region.getAttribute("data-run-id"), id);
      return id;
    }
    const nativeId = await nativeRun(region.getByRole("button", { name: "用八号机 Q11 模拟", exact: true }));
    assert.equal(new URL(page.url()).searchParams.get("qutipJob"), null);
    const reportUrl = await page.getByRole("link", { name: "打开本次报告" }).getAttribute("href");
    assert.ok(reportUrl.includes(nativeId));
    // Hold only the transport to inspect the in-flight visual state, then let
    // the original request reach the real local QuTiP worker.
    let release;
    const rerunGate = new Promise(resolve => { release = resolve; });
    let intercepted;
    const arrived = new Promise(resolve => { intercepted = resolve; });
    const route = "**/api/science/qutip/jobs";
    const holdSubmit = async request => {
      if (request.request().method() !== "POST") return request.fallback();
      intercepted();
      await rerunGate;
      return request.fallback();
    };
    await page.route(route, holdSubmit);
    const rerun = nativeRun(page.getByRole("button", { name: "重新模拟", exact: true }));
    try {
      await Promise.race([arrived, rerun]);
      assert.equal(await page.locator(".qutip-result,.qutip-native-process").count(), 0);
    } finally {
      release();
      await rerun;
      await page.unroute(route, holdSubmit);
    }
    const recalculated = await rerun;
    assert.notEqual(recalculated, nativeId);
    await page.reload();
    const simulate = page.getByRole("button", { name: "模拟", exact: true });
    await simulate.waitFor();
    await page.waitForFunction(() => document.querySelector('select[aria-label="校准记录"]')?.value === "q11-rabi-amplitude-measure");
    assert.equal(await page.getByLabel("QuTiP 实验").inputValue(),"sq_rabi_amplitude");
    const groups = await page.getByLabel("QuTiP 实验").locator("optgroup").evaluateAll(groups =>
      groups.map(group => [group.label, [...group.querySelectorAll("option")].map(option => option.value)]));
    assert.equal(groups[0][0], "八号机 · 有实测归档");
    for (const method of ["sq_rabi_amplitude","ro_resonator_survey","sq_spectroscopy","sq_rabi_time","sq_t1","sq_ramsey","sq_echo"])
      assert.ok(groups[0][1].includes(method), method);
    assert.ok(!groups[0][1].includes("pair_cz") || (await get("/api/science/qutip/sources")).sources.some(s => s.procedureId === "pair_cz"));
    assert.equal(groups[1][0], "其他实验 · 仅仿真或文献参考");
    assert.equal(await region.count(),0);
    assert.equal(await page.locator(".qutip-result").count(),0);
    const repeatNativeId = await nativeRun(simulate);
    assert.notEqual(repeatNativeId, nativeId);
    await page.goto(new URL(reportUrl, origin).href);
    await region.waitFor();
    assert.equal(await region.getAttribute("data-run-id"), nativeId);
    assert.deepEqual(await region.locator("li[data-step]").evaluateAll(rows => rows.map(li => li.dataset.step)),
      ["plan", "model", "predict", "validate"]);
    const nativeText = await region.innerText();
    for (const term of ["首测拟合周期", "驱动增益", "mesolve", "预测已于", "独立复测评分", "复测周期 − 预测周期"])
      assert.ok(nativeText.includes(term), term);
    if (output) await region.screenshot({ path: path.join(output, "q11-process.png") });
    assert.deepEqual(errors, []);
    assert.deepEqual(unexpectedWrites, []);
    const evidence = { origin, calculations: receipts, histogram, singh, nativeId, recalculated, repeatNativeId, errors, unexpectedWrites };
    if (output) fs.writeFileSync(path.join(output, "process-check.json"), JSON.stringify(evidence, null, 2));
    console.log(JSON.stringify({ origin, runs: receipts.map(r => [r.curveId, r.id, r.scored]), nativeId, repeatNativeId }));
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
