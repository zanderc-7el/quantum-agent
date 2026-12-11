const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.env.LEEQ_URL || "http://127.0.0.1:8765";
  const browser = await chromium.launch({ executablePath: process.env.QCAL_CHROME, headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1366, height: 930 }, locale: "zh-CN" });
    const errors = [];
    context.on("page", (page) => page.on("pageerror", (e) => errors.push(e.message)));
    const blueprint = await context.newPage();
    await blueprint.goto(origin + "/?demo=1#blueprint");
    await blueprint.locator("[name=username]").fill("leader");
    await blueprint.locator("[name=password]").fill("Leader123!");
    await blueprint.locator("form button[type=submit]").click();
    await blueprint
      .getByRole("button", { name: /单比特相干刷新/ })
      .first()
      .click();
    const entry = blueprint.getByRole("link", { name: "虚拟测控台" });
    await entry.waitFor();
    const [consolePage] = await Promise.all([
      blueprint.waitForEvent("popup"),
      blueprint.getByRole("link", { name: "虚拟实验操作台", exact: true }).click(),
    ]);
    assert.equal(new URL(consolePage.url()).pathname, "/experiment-console.html");
    await consolePage.getByRole("heading", { name: "虚拟实验操作台" }).waitFor();
    await consolePage.locator(".context").filter({ hasText: "虚拟后端已连接" }).waitFor();
    if (!(await consolePage.getByRole("dialog").count()))
      await consolePage.getByRole("button", { name: "新建实验" }).click();
    await consolePage.getByRole("button", { name: "网分传输谱" }).waitFor();
    await consolePage.close();
    const [customer] = await Promise.all([
      blueprint.waitForEvent("popup"),
      blueprint.getByRole("button", { name: /Rabi 定幅客户演示/ }).click(),
    ]);
    await customer.waitForFunction(() => document.querySelector("#linkState").textContent.includes("跟随"));
    assert.equal(await customer.locator("#leeqLaunch").getAttribute("href"), "leeq-station.html");
    const [page] = await Promise.all([
      customer.waitForEvent("popup"),
      customer.locator("#leeqLaunch").click(),
    ]);
    assert.equal(new URL(page.url()).pathname, "/leeq-station.html");
    await page.waitForSelector("#output[data-run-id]", { timeout: 65000 });
    const id = (k) => page.locator("#" + k);
    async function recompute() {
      const [res] = await Promise.all([
        page.waitForResponse((r) => r.url().endsWith("/leeq/simulate")),
        id("compute").click(),
      ]);
      assert.equal(res.status(), 200);
      const data = await res.json();
      await page.waitForFunction(
        (hash) => document.querySelector("#output").dataset.runId === hash,
        data.runId,
      );
      return data;
    }
    async function checkPoint(trigger) {
      const [res] = await Promise.all([
        page.waitForResponse((r) => r.url().endsWith("/leeq/point")),
        trigger(),
      ]);
      assert.equal(res.status(), 200);
      const data = await res.json();
      await page.waitForFunction(({ index, runId }) => {
        const state = document.querySelector("#output").dataset;
        return state.index === String(index) && state.runId === runId;
      }, data);
      const p = data.point;
      for (const [key, target] of [
        ["i", "meanI"],
        ["q", "meanQ"],
      ]) {
        const start = p.gateNs[0] - p.readStartNs,
          stop = p.gateNs[1] - p.readStartNs;
        const samples = p.readOut[key].slice(start, stop);
        const mean = samples.reduce((a, b) => a + b, 0) / samples.length;
        assert.ok(Math.abs(mean - p[key]) < 1e-12);
        assert.ok(
          Math.abs(parseFloat(await id(target).textContent()) - mean) <
            Math.max(0.000001, Math.abs(mean) * 0.005),
        );
      }
      return data;
    }
    assert.match(await id("score").textContent(), /16 个标定点 · 5 个留出点/);
    assert.equal(await page.locator("#scope polyline").count(), 2);
    assert.notEqual(
      await page.locator("#inScope polyline").getAttribute("points"),
      await page.locator("#outScope polyline").getAttribute("points"),
    );
    const initialId = await id("output").getAttribute("data-run-id");
    const curve = await id("curvePlot").boundingBox();
    const at = await checkPoint(() =>
      id("curvePlot").click({ position: { x: curve.width * 0.35, y: curve.height / 2 } }),
    );
    assert.notEqual(at.index, 10);
    assert.equal(await id("matrix").locator("span").count(), 4);
    for (const name of ["xyPlot", "inPlot", "outPlot"])
      assert.equal(await id(name).locator("polyline").count(), 2);
    await id("editor").locator("summary").click();
    await id("xyPhaseDeg").fill("90");
    await id("xyWidthNs").fill("62");
    await id("xyShape").selectOption("gaussian");
    await id("scan").focus();
    const before = await checkPoint(() => id("scan").press("ArrowRight"));
    assert.equal(before.runId, initialId);
    assert.equal(before.point.xy.i.length, 40);
    const edited = await recompute();
    assert.notEqual(edited.runId, initialId);
    assert.equal(edited.point.xy.i.length, 62);
    assert.ok(Math.max(...edited.point.xy.q) > 0.3);
    assert.equal(edited.score, null);
    await id("gateStartNs").fill("875");
    await id("compute").click();
    await page.waitForFunction(() =>
      document.querySelector("#status").textContent.includes("积分窗必须落在"),
    );
    assert.equal(await id("output").getAttribute("data-run-id"), edited.runId);
    await id("reset").click();
    const restored = await recompute();
    assert.equal(restored.runId, initialId);
    await id("chip").selectOption("b");
    await id("experiment").selectOption("resonator");
    const cavity = await recompute();
    assert.equal(cavity.points.length, 61);
    assert.match(await id("score").textContent(), /46 个标定点 · 15 个留出点/);
    await id("channel").selectOption("q");
    assert.equal(await id("holdoutKey").isVisible(), true);
    await id("channel").selectOption("p1");
    assert.equal(await id("holdoutKey").isVisible(), false);
    await id("qubit").selectOption("Q1");
    const other = await recompute();
    assert.equal(other.station.id, cavity.station.id);
    assert.equal(other.record, null);
    assert.match(await id("runLabel").textContent(), /Q1/);
    await id("editor").locator("summary").click();
    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 840 });
      await page.waitForFunction(() => document.querySelector("#curvePlot svg").viewBox.baseVal.width < 400);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    }
    await page.getByRole("link", { name: /八号机 Q11 的独立复测归档/ }).click();
    await page.waitForSelector("#twinCompare[open]");
    assert.equal(await page.locator("#twinDataset").inputValue(), "q11");
    assert.equal(await page.locator("#twinStation").isVisible(), true);
    // Transfer a computed legacy run and selected sample into the persistent, dual-channel scope.
    await page.goto(origin + "/leeq-station.html");
    await page.waitForSelector("#output[data-run-id]", { timeout: 65000 });
    const modelId = await id("output").getAttribute("data-run-id");
    const sampleIdx = Number(await id("scan").inputValue());
    await Promise.all([page.waitForURL("**/experiment-console.html?**"), id("archiveScope").click()]);
    const archiveId = new URL(page.url()).searchParams.get("run");
    const archived = await (await page.request.get(origin + "/api/science/console/runs/" + archiveId)).json();
    assert.equal(archived.modelId, modelId);
    await page.waitForSelector('main[data-run="' + archived.id + '"]');
    await page.getByRole("region", { name: "读入读出同步示波" }).waitFor();
    assert.equal(Number(await page.locator("main").getAttribute("data-point")), sampleIdx);
    assert.deepEqual(errors, []);
    console.log(
      "PASS blueprint → customer → station, frozen scan points, raw IQ integration, pulse edits, invalid gate, reset, held-out data, chip & qubit selection, mobile widths",
    );
    console.log(JSON.stringify({ rabi: restored.score, resonator: cavity.score, engine: restored.engine }));
  } finally {
    await browser.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
