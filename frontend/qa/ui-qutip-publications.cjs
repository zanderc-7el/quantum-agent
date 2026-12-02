// Read-only acceptance against the running application and bundled publication data.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.env.QCAL_BROWSER_QUTIP_URL || "http://127.0.0.1:8765";
  const output = process.argv[2] ? path.resolve(process.argv[2]) : undefined;
  if (output) fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.QCAL_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1500, height: 1024 }, locale: "zh-CN" });
    const errors = [],
      writes = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/api/**", route => {
      if (route.request().method() === "GET") return route.continue();
      writes.push(route.request().method() + " " + route.request().url());
      return route.abort();
    });
    const catalog = await (await page.request.get(origin + "/api/science/qutip/publications")).json();
    const curves = catalog.sources.flatMap(p => p.curves);
    const paired = curves.find(c => c.comparisonType === "published");
    const observed = curves.find(c => c.id === "guo26-pop-mid-0");
    assert.ok(paired && observed);
    const link = origin + "/?qutipPublications=" + encodeURIComponent(paired.id) + "#science";
    await page.goto(link);
    const card = page.locator(".pub-workbench");
    await card.getByRole("figure", { name: "实测与模型", exact: true }).waitFor();
    assert.equal(await card.getByLabel("实验曲线").inputValue(), paired.id);
    const observedPath = card.locator("path.pub-observed");
    const modelPath = card.locator("path.pub-model");
    assert.ok((await observedPath.getAttribute("d")).length > 10 && (await modelPath.getAttribute("d")).length > 10);
    await card.getByRole("img").focus();
    await page.keyboard.press("ArrowRight");
    await card
      .locator(".pub-inspect")
      .getByText(/实测点.*模型.*残差/)
      .waitFor();
    if (output) await card.locator(".pub-evidence").screenshot({ path: path.join(output, "overlay.png") });
    await card.getByRole("button", { name: "残差", exact: true }).click();
    await card.getByRole("figure", { name: "残差 · 实测减模型", exact: true }).waitFor();
    assert.equal(await card.locator(".pub-reference").count(), 1);
    if (output) await card.locator(".pub-evidence").screenshot({ path: path.join(output, "residual.png") });
    await card.getByRole("button", { name: "一致性图", exact: true }).click();
    await card.getByRole("figure", { name: "一致性 · 实测对模型", exact: true }).waitFor();
    await card.getByLabel("对照来源").selectOption("measurement");
    await card.getByLabel("检索").fill(observed.id);
    await card.getByRole("figure", { name: "实测数据", exact: true }).waitFor();
    assert.equal(await card.getByLabel("实验曲线").inputValue(), observed.id);
    assert.equal(await card.getByRole("button", { name: "残差", exact: true }).count(), 0);
    await card.getByText("仅实测", { exact: true }).waitFor();
    await card.getByLabel("实测误差棒").uncheck();
    assert.equal(await card.locator(".pub-errors").count(), 0);
    await card.getByLabel("实测误差棒").check();
    assert.ok((await card.locator(".pub-errors").getAttribute("d")).length > 0);
    await card.getByText("采集与数据处理", { exact: true }).click();
    assert.match(await card.locator(".pub-provenance").innerText(), /obs_list_all/);
    await card.getByLabel("检索").fill("no-such-paper-rw-check");
    await card.getByRole("status").filter({ hasText: "没有符合条件" }).waitFor();
    assert.equal(await card.locator("figure").count(), 0);
    await card.getByLabel("检索").fill("");
    await card.getByLabel("对照来源").selectOption("");
    await card.getByLabel("实验曲线").selectOption(observed.id);
    await page.reload();
    await card.getByRole("figure", { name: "实测数据", exact: true }).waitFor();
    assert.equal(await card.getByLabel("实验曲线").inputValue(), observed.id);
    await page.getByRole("button", { name: "本机实验", exact: true }).click();
    await page.getByRole("heading", { name: "QuTiP 仿真实测对照", exact: true }).waitFor();
    await page.getByRole("button", { name: "论文实验", exact: true }).click();
    await card.getByRole("heading", { name: "论文实验与仿真对照", exact: true }).waitFor();
    await page.setViewportSize({ width: 760, height: 900 });
    await card.getByRole("figure", { name: "实测数据", exact: true }).waitFor();
    assert.equal(await card.getByLabel("实验曲线").inputValue(), observed.id);
    assert.equal(await card.evaluate(e => e.scrollWidth <= e.clientWidth + 1), true);
    const rb = curves.find(c => c.id === "xiong-rb-241023083034-0");
    if (rb) {
      await page.goto(origin + "/?qutipPublications=" + encodeURIComponent(rb.id) + "#science");
      await card.getByText("同一曲线留点验证", { exact: true }).waitFor();
      await card.getByText("留出 RMSE", { exact: true }).waitFor();
      assert.ok((await card.locator("path.pub-heldout").getAttribute("d")).length > 20);
      await card.getByRole("button", { name: "残差", exact: true }).click();
      if (output) await card.locator(".pub-evidence").screenshot({ path: path.join(output, "holdout.png") });
    }
    const repeat = curves.find(c => c.comparisonType === "repeat");
    if (repeat) {
      await page.goto(origin + "/?qutipPublications=" + encodeURIComponent(repeat.id) + "#science");
      await card.getByRole("heading", { name: "跨次采集预测", exact: true }).waitFor();
      await card.getByText("复测 RMSE", { exact: true }).waitFor();
      assert.match(await card.locator(".pub-legend").innerText(), /首测冻结预测/);
      if (output) await card.locator(".pub-evidence").screenshot({ path: path.join(output, "repeat.png") });
      await card.getByRole("link", { name: "查看校准采集", exact: true }).click();
      await card.getByRole("figure").waitFor();
      assert.notEqual(await card.getByLabel("实验曲线").inputValue(), repeat.id);
    }
    const gridCurve = curves.find(c => c.id === "liu26-rabi-1");
    if (gridCurve) {
      await page.goto(origin + "/?qutipPublications=" + gridCurve.id + "#science");
      await card.getByRole("button", { name: "功率 × 时长热图" }).click();
      const heatmap = card.locator(".pub-heatmap");
      const rows = heatmap.locator("g[data-curve]");
      await rows.first().waitFor();
      assert.equal(await rows.count(), 25);
      assert.equal(await rows.locator("rect title").count(), 2900);
      const first = await rows.first().getAttribute("data-curve");
      await rows.first().locator("rect").nth(10).click();
      await card.getByLabel("实验曲线").evaluate((e, id) => {
        if (e.value !== id) throw Error("切片未同步");
      }, first);
      const select = heatmap.getByLabel("热图功率切片");
      await select.focus();
      await page.keyboard.press("ArrowDown");
      assert.notEqual(await select.inputValue(), first);
      assert.equal(await card.getByLabel("实验曲线").inputValue(), await select.inputValue());
      await card.locator(".pub-chart figure").waitFor();
      if (output) await heatmap.screenshot({ path: path.join(output, "rabi-power-heatmap.png") });
    }
    const hist = curves.find(c => c.id === "gunyho-shots-i-0");
    if (hist) {
      await page.goto(origin + "/?qutipPublications=" + hist.id + "#science");
      await card.getByRole("figure", { name: "实测直方图", exact: true }).waitFor();
      assert.ok((await card.locator("path.pub-bin").getAttribute("d")).length > 0);
      assert.equal(await card.locator(".pub-observed").count(), 0);
      if (output) await card.locator(".pub-chart").screenshot({ path: path.join(output, "readout-histogram.png") });
    }
    const large = catalog.sources.reduce(
      (largest, s) => (s.curves.length > largest.curves.length ? s : largest),
      catalog.sources[0],
    );
    if (large.curves.length > 80) {
      await card.getByLabel("论文来源").selectOption(large.id);
      const ranges = card.getByLabel("曲线范围");
      const n = await ranges.locator("option").count();
      assert.equal(n, Math.ceil(large.curves.length / 80));
      await ranges.selectOption(String(n - 1));
      assert.ok((await card.getByLabel("实验曲线").locator("option").count()) <= 80);
      const last = large.curves.at(-1).id;
      await card.getByLabel("实验曲线").selectOption(last);
      await page.reload();
      await card.getByRole("figure").waitFor();
      assert.equal(await ranges.inputValue(), String(n - 1));
      assert.equal(await card.getByLabel("实验曲线").inputValue(), last);
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(writes, []);
    const summary = {
      origin,
      counts: catalog.counts,
      model: paired.id,
      measured: observed.id,
      holdout: rb?.id,
      repeat: repeat?.id,
      grid: gridCurve?.id,
      bins: hist?.id,
      largest: large.curves.length,
      views: ["overlay", "residual", "parity"],
      restored: true,
      mobileNoOverflow: true,
      errors,
      writes,
    };
    if (output) fs.writeFileSync(path.join(output, "acceptance.json"), JSON.stringify(summary, null, 2));
    console.log(JSON.stringify(summary));
  } finally {
    await browser.close();
  }
}
main().catch(e => {
  console.error(e);
  process.exitCode = 1;
});
