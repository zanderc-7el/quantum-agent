// Exercise the deployed comparison screen using its API and real archived measurements.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.env.QCAL_BROWSER_QUTIP_URL || "http://127.0.0.1:8765";
  const output = process.argv[2] && path.resolve(process.argv[2]);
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
      const path = new URL(route.request().url()).pathname;
      writes.push(path);
      return /\/publications\/curves\/[\w.-]+\/calculations$/.test(path) ? route.continue() : route.abort();
    });
    const api = async path => {
      const r = await page.request.get(origin + "/api/science/qutip" + path);
      assert.ok(r.ok());
      return r.json();
    };
    const capture = async (locator, name) => {
      if (output) await locator.screenshot({ path: path.join(output, name + ".png") });
    };
    const catalog = await api("/publications");
    const curveSelect = page.getByLabel("实验曲线", { exact: true }),
      dataset = page.getByLabel("数据集", { exact: true });
    const chart = page.locator(".pub-chart"),
      svg = chart.getByRole("img");
    const gotoCurve = async id => {
      await page.goto(origin + "/?qutipPublications=" + id + "#science");
      await chart.getByRole("figure").waitFor();
      assert.equal(await curveSelect.inputValue(), id);
    };
    const noOldModes = async () => {
      for (const label of ["本机实验", "论文实验", "Bloch"])
        assert.equal(await page.getByRole("button", { name: label, exact: true }).count(), 0, label);
      assert.equal(await page.getByRole("searchbox", { name: "检索" }).count(), 0);
    };
    const primary = "arnold-converted-ramsey-mean",
      extra = "arnold-mw-ramsey-mean";
    const simulate = async id => {
      assert.equal(await svg.locator('[data-series="qutip"],[data-series="author"],[data-series="response"]').count(), 0);
      const panel = page.getByRole("region", { name: "QuTiP 运算过程" });
      await panel.getByRole("button", { name: "模拟", exact: true }).click();
      await page.locator('.publication-calculation[data-run-status="completed"]').waitFor();
      const run = await api("/publications/calculations/" + await panel.getAttribute("data-run-id"));
      assert.equal(run.curveId, id);
      return run.result;
    };
    await gotoCurve(primary);
    await noOldModes();
    await page.getByRole("button", { name: "用八号机 Q11 模拟", exact: true }).waitFor();
    assert.ok(await dataset.isVisible());
    assert.ok(await page.getByLabel("QuTiP 实验", { exact: true }).isVisible());
    assert.equal(await svg.count(), 1);
    async function layer(id) {
      const layer = svg.locator(`[data-series="${id}"]`);
      await layer.waitFor();
      return layer;
    }
    assert.deepEqual(writes, []);
    const raw = await simulate(primary);
    for (const id of ["measured", "qutip", "author"])
      assert.ok((await (await layer(id)).locator("path").first().getAttribute("d")).length > 30);
    assert.equal(
      (await (await layer("author")).locator("path").evaluate(p => getComputedStyle(p).strokeDasharray)) === "none",
      false,
    );
    const add = page.getByLabel("叠加实测", { exact: true });
    await add.selectOption(extra);
    await layer("overlay-0");
    await svg.focus();
    await page.keyboard.press("ArrowRight");
    const probe = chart.locator(".pub-inspect");
    await probe.waitFor();
    const readings = await probe.innerText();
    for (const expected of ["本地 QuTiP", "作者模型", "实测 − 本地 QuTiP", "实测 − 作者模型"])
      assert.ok(readings.includes(expected), expected);
    assert.ok(raw.comparison.engine === "QuTiP" && raw.authorComparison.engine === "author");
    const format = n =>
      n === 0
        ? "0"
        : Math.abs(n) < 0.001 || Math.abs(n) >= 1e6
          ? n.toExponential(3)
          : Number(n.toPrecision(5)).toString();
    for (const c of [raw.comparison, raw.authorComparison])
      assert.ok(readings.includes(format(c.simulation[0])) && readings.includes(format(c.residual[0])));
    await capture(chart, "unified-overlay");
    await chart.getByRole("button", { name: "残差", exact: true }).click();
    for (const id of ["qutip", "author"]) assert.match(await (await layer(id)).getAttribute("aria-label"), /实测 −/);
    assert.equal(await svg.locator(".pub-reference").count(), 1);
    await capture(chart, "dual-residuals");
    await chart.getByRole("button", { name: "一致性图", exact: true }).click();
    await chart.getByRole("figure", { name: "一致性 · 实测对模型", exact: true }).waitFor();
    const experiment = page.getByLabel("QuTiP 实验", { exact: true });
    await experiment.selectOption({ label: "T₁" });
    await dataset.selectOption("source-arnold-optical-readout");
    await curveSelect.selectOption("arnold-optical-t1-mean");
    await simulate("arnold-optical-t1-mean");
    await layer("qutip");
    await layer("author");
    assert.equal(new URL(page.url()).searchParams.get("qutipPublications"), "arnold-optical-t1-mean");
    await gotoCurve("guo26-minus-state-short-gg");
    await layer("measured");
    assert.equal(await svg.locator("[data-series=author]").count(), 0);
    assert.equal(await svg.locator("[data-series=qutip]").count(), 0);
    await gotoCurve("xiong-rb-241023083034-0");
    await layer("measured");
    assert.equal(await svg.locator("[data-series=response]").count(), 0);
    assert.equal(await svg.locator("[data-series=qutip]").count(), 0);
    await gotoCurve("guo26-pop-mid-0");
    assert.equal(await chart.getByRole("button", { name: "残差", exact: true }).count(), 0);
    await chart.getByLabel("实测误差棒").uncheck();
    assert.equal(await svg.locator(".pub-errors").count(), 0);
    await chart.getByLabel("实测误差棒").check();
    assert.ok(await svg.locator(".pub-errors").count());
    const last = catalog.sources
      .flatMap(s => s.curves)
      .filter(c => c.id.startsWith("tuokkola") && c.experiment === "echo")
      .at(-1);
    assert.ok(last);
    await gotoCurve(last.id);
    const range = page.getByLabel("曲线范围", { exact: true });
    assert.ok(Number(await range.inputValue()) > 0);
    assert.ok((await curveSelect.locator("option").count()) <= 80);
    await page.reload();
    await chart.getByRole("figure").waitFor();
    assert.equal(await curveSelect.inputValue(), last.id);
    await gotoCurve("liu26-rabi-1");
    await page.getByRole("button", { name: "功率 × 时长热图" }).click();
    const grid = page.locator(".pub-heatmap"),
      rows = grid.locator("g[data-curve]");
    await rows.first().waitFor();
    assert.equal(await rows.count(), 25);
    assert.equal(await grid.locator("rect title").count(), 2900);
    const id = await rows.first().getAttribute("data-curve");
    await rows.first().locator("rect").nth(10).click();
    assert.equal(await curveSelect.inputValue(), id);
    await grid.getByLabel("热图功率切片").focus();
    await page.keyboard.press("ArrowDown");
    assert.notEqual(await curveSelect.inputValue(), id);
    await gotoCurve("gunyho-shots-i-0");
    await chart.getByRole("figure", { name: "实测直方图", exact: true }).waitFor();
    assert.ok((await svg.locator("path.pub-bin").getAttribute("d")).length > 20);
    await page.setViewportSize({ width: 760, height: 900 });
    assert.equal(await chart.evaluate(e => e.scrollWidth <= e.clientWidth + 1), true);
    const { jobs } = await api("/jobs");
    const simulation = jobs.find(j => j.status === "completed" && j.mode === "simulation" && j.procedureId === "pair_cz");
    if (simulation) {
      await page.goto(origin + "/?qutipJob=" + simulation.id + "#science");
      await page.locator(".qutip-run").getByRole("status").filter({ hasText: "已完成" }).waitFor();
      assert.match(await dataset.locator("option:checked").innerText(), /仿真/);
    }
    const native = jobs.find(j => j.status === "completed" && j.mode === "comparison" &&
      j.procedureId === "sq_rabi_amplitude" && j.targetSource?.orderedQubits?.includes("Q11"));
    if (native) {
      await page.goto(origin + "/?qutipJob=" + native.id + "#science");
      await page.locator(".qutip-run").getByRole("status").filter({ hasText: "已完成" }).waitFor();
      assert.equal(new URL(page.url()).searchParams.get("qutipJob"), native.id);
      assert.match(await dataset.locator("option:checked").innerText(), /对照/);
      await noOldModes();
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(writes, [primary, "arnold-optical-t1-mean"].map(id => "/api/science/qutip/publications/curves/" + id + "/calculations"));
    const evidence = {
      origin,
      counts: catalog.counts,
      primary,
      extra,
      native: native?.id ?? null,
      measured: raw.x.length,
      localScored: raw.comparison.metrics.count,
      authorScored: raw.authorComparison.metrics.count,
      sharedSvg: true,
      dualResiduals: true,
      referenceCurvesOpenAsMeasurements: true,
      histogram: true,
      gridPoints: 2900,
      pagedDeepLink: last.id,
      errors,
      writes,
    };
    if (output) fs.writeFileSync(path.join(output, "acceptance.json"), JSON.stringify(evidence, null, 2));
    console.log(JSON.stringify(evidence));
  } finally {
    await browser.close();
  }
}
main().catch(err => {
  console.error(err);
  process.exitCode = 1;
});
