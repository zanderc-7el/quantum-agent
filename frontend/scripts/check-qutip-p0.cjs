const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.env.QCAL_BROWSER_QUTIP_URL ?? "http://127.0.0.1:18766";
  const output = path.resolve(process.argv[2] ?? "qutip-acceptance");
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.QCAL_CHROME ?? "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1540, height: 1050 }, locale: "zh-CN", acceptDownloads: true });
    const errors = [], writes = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/**", route => {
      if (route.request().method() === "GET") return route.continue();
      const url = new URL(route.request().url());
      writes.push(url.pathname);
      return url.pathname.startsWith("/api/science/qutip/jobs") ? route.continue() : route.abort();
    });
    await page.goto(origin + "/#science");
    // Production selects a workflow after its initial snapshot. Wait for that
    // selection so the workbench does not remount during the engine switch.
    const workflows = await (await page.request.get(origin + "/api/workflows")).json();
    if (Array.isArray(workflows) && workflows.length > 0) {
      await page.waitForFunction(() => document.querySelector('select[aria-label="分析关联实验"]')?.value);
    }
    await page.getByRole("button", { name: "仿真实测对照", exact: true }).click();
    const card = page.locator(".qutip-comparison");
    await card.getByLabel("QuTiP 实验").selectOption("sq_rabi_amplitude");
    await card.getByLabel("数据集", { exact: true }).selectOption("setup");
    await card.getByRole("button", { name: "模拟", exact: true }).waitFor();
    await card.getByLabel("校准记录").selectOption("q11-rabi-amplitude-measure");
    await card.getByLabel("验证记录").selectOption("q11-rabi-amplitude-verify");
    for (const expected of [/0\.02–0\.98 a\.u\. · 41 点/, /330\.5 ns × 5/, /2 个 capture × 8 块 × 2000 shots/]) {
      assert.match(await card.locator(".qutip-source").first().innerText(), expected);
    }
    assert.equal(await card.locator(".qutip-native-process[data-run-id]").count(), 0);
    await card.getByRole("button", { name: "模拟", exact: true }).click();
    await card.getByRole("status").filter({ hasText: "已完成 · 41 / 41 点" }).waitFor({ timeout: 35000 });
    assert.match(await card.innerText(), /缺少与复测读出设置/);
    assert.match(await card.innerText(), /周期残差/);
    const comparison = card.getByRole("img", { name: "独立复测与 QuTiP 预测" });
    await comparison.waitFor();
    assert.equal(await comparison.locator('[data-series="measured"]').count(), 2);
    assert.equal(await comparison.locator('[data-series="model"] path').count(), 1);
    await card.locator(".qutip-result").screenshot({path:path.join(output,"q11-comparison.png")});
    await card.getByText("逐点数据", { exact: true }).click();
    await card.getByRole("button", { name: "0.02", exact: true }).click();
    assert.match(await card.locator(".qutip-point").innerText(), /capture 1/);
    await card.getByLabel("排除原因").fill("验收测试临时排除");
    await card.getByRole("button", {name:"排除此点",exact:true}).click();
    await card.getByRole("button", {name:"恢复此点",exact:true}).click();
    const reportUrl = new URL(await card.getByRole("link", { name: "打开本次报告" }).getAttribute("href"), page.url()).href;
    assert.match(reportUrl,/\?qutipJob=qt-/);
    for (const [kind, label] of [["html","导出 HTML 报告"],["csv","导出 CSV"],["json","导出 JSON"]]) {
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        card.getByRole("link", { name: label, exact:true }).click(),
      ]);
      await download.saveAs(path.join(output,`q11-report.${kind}`));
    }
    const exported = JSON.parse(fs.readFileSync(path.join(output,"q11-report.json"),"utf8"));
    assert.equal(exported.status,"completed");
    assert.equal(exported.comparison.rows.length,41);
    assert.equal(exported.comparison.metrics.comparableCount,0);
    assert.equal(exported.comparison.metrics.excludedCount,0);
    assert.deepEqual(exported.mask,{});
    assert.ok(Number.isFinite(exported.comparison.metrics.periodBias));
    assert.notEqual(exported.calibrationSource.operationId,exported.targetSource.operationId);
    assert.match(fs.readFileSync(path.join(output,"q11-report.html"),"utf8"),/QuTiP/);
    assert.equal(fs.readFileSync(path.join(output,"q11-report.csv"),"utf8").trim().split(/\r?\n/).length,42);
    assert.ok(!new URL(page.url()).searchParams.has("qutipJob"));
    await page.goto(reportUrl);
    await card.getByRole("status").filter({ hasText:"已完成 · 41 / 41 点" }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get("qutipJob"),exported.id);
    assert.deepEqual(errors,[]);
    assert.ok(writes.length>0 && writes.every(url=>url.startsWith("/api/science/qutip/jobs")));
    fs.writeFileSync(path.join(output,"p0-browser.json"),JSON.stringify({
      origin, reportUrl, jobId:exported.id, engineVersion:exported.engineVersion,
      scan: exported.plan.axes, controls: {widthNs:exported.plan.controls.durationS*1e9,pulses:exported.plan.controls.repeats,
        captures:exported.plan.controls.captures,blocks:exported.plan.controls.blocksPerCapture,shots:exported.plan.controls.shotsPerBlock},
      modelHash:exported.modelHash,predictionHash:exported.predictionHash,metrics:exported.comparison.metrics,
      restored:true, reportFormats:["html","csv","json"], maskRestored:true, otherWrites:0,
    },null,2));
    console.log("P0 UI acceptance passed " + reportUrl);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
