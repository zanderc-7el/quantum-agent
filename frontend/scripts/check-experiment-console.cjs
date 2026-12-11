// Run the real standalone service against a fresh archive, then restart it and replay.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const os = require("node:os");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function main() {
  const repo = path.resolve(__dirname, "../..");
  const temp = await fs.mkdtemp(path.join(os.tmpdir(), "experiment-console-"));
  const output = path.resolve(process.argv[2] || path.join(repo, "frontend/qa-artifacts/experiment-console"));
  await fs.mkdir(output, { recursive: true });
  await fs.mkdir(path.join(temp, "frontend"));
  await fs.symlink(path.join(repo, "frontend/dist"), path.join(temp, "frontend/dist"), "junction");
  const python =
    process.env.QCAL_PYTHON ||
    (process.platform === "win32" ? "python" : path.join(repo, ".venv-leeq/bin/python"));
  let server, browser;
  async function start() {
    server = spawn(python, ["-u", "-m", "backend.server", "--console-only", "--port", "0", "--root", temp], {
      cwd: repo,
    });
    server.stderr.on("data", (data) => process.stderr.write(data));
    const line = await new Promise((resolve, reject) => {
      let text = "";
      const timer = setTimeout(() => reject(new Error("service startup timed out")), 20000);
      server.once("error", (e) => {
        clearTimeout(timer);
        reject(e);
      });
      server.once("exit", (code) => {
        clearTimeout(timer);
        reject(new Error("service exited: " + code));
      });
      server.stdout.on("data", (chunk) => {
        text += chunk;
        const match = text.match(/http:\/\/127\.0\.0\.1:\d+(?=\s)/);
        if (match) {
          clearTimeout(timer);
          resolve(match[0]);
        }
      });
    });
    console.log("standalone", server.pid, line);
    return line;
  }
  async function stop() {
    if (!server || server.exitCode !== null || server.signalCode !== null) return;
    const closed = once(server, "exit");
    server.kill();
    await closed;
  }
  try {
    let origin = await start();
    browser = await chromium.launch({ executablePath: process.env.QCAL_CHROME, headless: true });
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.setDefaultTimeout(15000);
    const button = (name) => page.getByRole("button", { name, exact: true });
    const field = (name) => page.getByLabel(name, { exact: true });
    const select = (name) => page.getByRole("combobox", { name, exact: true });
    const setMode = async (name) => {
      await button(name).click();
      assert.equal(await button(name).getAttribute("aria-pressed"), "true");
    };
    const stage = async (label) => page.locator(".stage-tabs button").filter({ hasText: label }).click();
    const pointReady = async () => {
      await page.locator(".trace-content, .record-view").waitFor();
    };
    async function execute() {
      const [response] = await Promise.all([
        page.waitForResponse((r) => r.url().endsWith("/console/runs") && r.request().method() === "POST"),
        button("运行实验").click(),
      ]);
      assert.equal(response.status(), 201, await response.text());
      const run = await response.json();
      await page.waitForSelector('main[data-run="' + run.id + '"]');
      await pointReady();
      return run;
    }
    async function savedPoint(run, idx) {
      return (
        await (
          await page.request.get(origin + "/api/science/console/runs/" + run.id + "/points/" + idx)
        ).json()
      ).point;
    }
    async function saveScreenshot(name) {
      await page.screenshot({ path: path.join(output, name), fullPage: true });
    }
    await page.goto(origin + "/signal-schematic.html");
    await page.waitForSelector('.drawing-panel[data-zoom="1"]');
    assert.equal(await page.locator('[data-device][data-idle="true"]').count(), 4);
    assert.equal(await page.locator('.sd-readings, [data-net][data-active="true"]').count(), 0);
    await button("查看低温芯片").click();
    await page.waitForSelector('[data-model-kind="standby"]');
    await page.goto(origin + "/");
    await page.getByText("等待首次采集").waitFor();
    assert.equal((await page.request.get(origin + "/api/workflows")).status(), 404);
    await button("新建实验").click();
    await field("扫描点数").fill("65");
    await field("扫频带宽 (MHz)").fill("48");
    await field("入射幅度 (a.u.)").fill("0.64");
    await field("入射相位 (°)").fill("28");
    const vna = await execute();
    assert.equal(vna.count, 65);
    await button("信号线路").click();
    await button("查看稀释制冷机与芯片").click();
    await page.getByRole("heading", { name: "返回与入射相量" }).waitFor();
    await button("查看矢量网络分析仪").click();
    assert.ok(await page.locator(".scene-photo img").evaluate((img) => img.complete && img.naturalWidth > 0));
    await saveScreenshot("bench-dark.png");
    const index = vna.index;
    const raw = await savedPoint(vna, index);
    assert.ok(Math.abs(Math.hypot(raw.incident.i, raw.incident.q) - 0.64) < 1e-12);
    const rx = raw.returned,
      tx = raw.incident,
      den = tx.i ** 2 + tx.q ** 2;
    assert.ok(Math.abs((rx.i * tx.i + rx.q * tx.q) / den - raw.i) < 1e-12);
    assert.ok(Math.abs((rx.q * tx.i - rx.i * tx.q) / den - raw.q) < 1e-12);
    const dbText = await page.locator(".reading strong").innerText();
    assert.ok(Math.abs(Number(dbText) - raw.magnitudeDb) < 0.00051);
    for (const view of ["纯数据视图", "解释性操作台"]) {
      await setMode(view);
      for (const theme of ["paper", "contrast", "instrument"]) {
        await select("界面风格").selectOption(theme);
        assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
        assert.equal(await page.locator(".scene-panel").count(), view === "纯数据视图" ? 0 : 1);
        assert.equal(await page.locator(".reading strong").innerText(), dbText);
        assert.equal(await page.locator("main").getAttribute("data-point"), String(index));
      }
    }
    await setMode("纯数据视图");
    await select("界面风格").selectOption("paper");
    await button("线性").click();
    assert.ok(
      Math.abs(Number(await page.locator(".reading strong").innerText()) - Math.hypot(raw.i, raw.q)) <
        0.00051,
    );
    await button("幅值").click();
    await button("坐标设置").click();
    await select("横轴单位").selectOption("MHz");
    await field("X 下限 (MHz)").fill(String(raw.x - 8));
    await field("X 上限 (MHz)").fill(String(raw.x + 8));
    await field("Y 下限 (dB)").fill("-12");
    await field("Y 上限 (dB)").fill("1");
    await button("应用范围").click();
    assert.ok((await page.locator(".response .plot-units").innerText()).includes("MHz"));
    const xticks = await page.locator(".response .plot svg text[text-anchor=middle]").allTextContents();
    assert.ok(xticks.length > 1 && xticks.every((x) => Number(x) >= raw.x - 8 && Number(x) <= raw.x + 8));
    await stage("采集记录");
    const [csv] = await Promise.all([page.waitForEvent("download"), button("曲线 CSV").click()]);
    const lines = (await fs.readFile(await csv.path(), "utf8")).trim().split(/\r?\n/);
    assert.equal(lines.length, 66);
    assert.equal(Number(lines[index + 1].split(",")[3]), raw.magnitudeDb);
    const [json] = await Promise.all([page.waitForEvent("download"), button("导出当前点 JSON").click()]);
    const exported = JSON.parse(await fs.readFile(await json.path(), "utf8"));
    assert.equal(exported.id, vna.id);
    assert.deepEqual(exported.trace, raw);
    await saveScreenshot("data-paper.png");
    await button("下一个扫描点").click();
    await pointReady();
    await button("逐点回放").click();
    await page.waitForFunction((n) => Number(document.querySelector("main").dataset.point) > n, index + 1);
    await button("暂停回放").click();
    await button("新建实验").click();
    await button("幅度 Rabi").click();
    await field("自定义扫描轴").check();
    await field("起点幅度 (a.u.)").fill("0.10");
    await field("终点幅度 (a.u.)").fill("0.85");
    await field("扫描点数").fill("17");
    await field("XY 脉宽 (ns)").fill("64");
    await field("读出脉宽 (ns)").fill("140");
    await field("积分起点 (ns)").fill("20");
    await field("积分窗宽 (ns)").fill("150");
    await button("运行实验").click();
    await page.getByRole("alert").filter({ hasText: "积分窗终点超出读出脉宽" }).waitFor();
    await field("积分窗宽 (ns)").fill("60");
    await select("读出包络").selectOption("blackman");
    const rabi = await execute();
    assert.equal(rabi.count, 17);
    assert.deepEqual(rabi.recipe.scan, { start: 0.1, stop: 0.85, points: 17 });
    await stage("返回信号");
    const pulse = await savedPoint(rabi, rabi.index);
    assert.deepEqual(pulse.gateNs, [108, 168]);
    for (const ch of ["i", "q"]) {
      const mean = pulse.readOut[ch].slice(20, 80).reduce((a, b) => a + b, 0) / 60;
      assert.ok(Math.abs(mean - rabi.points[rabi.index][ch]) < 1e-12);
    }
    assert.equal(await page.locator(".trace-content .gate rect").count(), 1);
    const gates = page.locator(".scope-lanes .gate rect");
    assert.equal(await gates.count(), 2);
    for (const attr of ["x", "width"])
      assert.equal(await gates.nth(0).getAttribute(attr), await gates.nth(1).getAttribute(attr));
    assert.match(await page.locator(".scope-readings").innerText(), /108–168 ns/);
    await setMode("解释性操作台");
    await select("界面风格").selectOption("contrast");
    await page.setViewportSize({ width: 390, height: 844 });
    await button("查看下变频与采集模块").click();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await saveScreenshot("mobile-contrast.png");
    await stage("入射微波");
    await button("XY").click();
    await page.getByRole("img", { name: "实际提交的输入包络" }).waitFor();
    await button("新建实验").click();
    await button("脉冲腔谱").click();
    await select("虚拟芯片").selectOption("b");
    const cavity = await execute();
    assert.equal(cavity.count, 61);
    assert.equal(cavity.score.count, 15);
    await field("实测对照").uncheck();
    assert.equal(await page.locator(".response .legend").innerText(), "接收 I · 模拟");
    await button("实验记录").click();
    await page
      .locator(".history-row")
      .filter({ hasText: vna.id.slice(-8) })
      .click();
    await page.waitForSelector('main[data-run="' + vna.id + '"]');
    await pointReady();
    await setMode("纯数据视图");
    await button("下一个扫描点").click();
    await stage("采集记录");
    await pointReady();
    const lastIndex = Number(await page.locator("main").getAttribute("data-point")),
      lastQuery = new URL(page.url()).search;
    const oldTrace = await savedPoint(vna, lastIndex);
    await stop();
    origin = await start();
    await page.goto(origin + "/experiment-console.html" + lastQuery);
    await pointReady();
    assert.equal(await page.locator("main").getAttribute("data-run"), vna.id);
    assert.equal(await page.locator("main").getAttribute("data-point"), String(lastIndex));
    assert.equal(await page.locator("main").getAttribute("data-mode"), "data");
    assert.deepEqual(await savedPoint(vna, lastIndex), oldTrace);
    assert.equal((await (await page.request.get(origin + "/api/science/console/runs")).json()).length, 3);
    await page.setViewportSize({ width: 320, height: 740 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.equal(await page.locator('path[d*="NaN"], path[d*="Infinity"]').count(), 0);
    assert.deepEqual(errors, []);
    // Start from the operator's blueprint rather than a synthetic component mount.
    await page.setViewportSize({ width: 1366, height: 920 });
    await button("实验蓝图").click();
    await page.getByRole("navigation", { name: "蓝图步骤" }).waitFor();
    assert.equal(await page.locator(".blueprint-columns nav button").count(), 15);
    await field("搜索实验蓝图").fill("tq_truth_table");
    await button("配置虚拟采集").click();
    assert.equal(await select("蓝图实验方法").inputValue(), "tq_truth_table");
    await field("每条线路 shots").fill("128");
    await field("读出脉宽 (ns)").fill("140");
    await field("积分起点 (ns)").fill("18");
    await field("积分窗宽 (ns)").fill("64");
    const pair = await execute();
    assert.equal(pair.count, 8);
    await select("选择实验条件").selectOption("1");
    await pointReady();
    await select("接收通道").selectOption("Q1");
    await select("时间范围").selectOption("积分窗");
    await select("分量").selectOption("相位");
    const pairIndex = Number(await page.locator("main").getAttribute("data-point"));
    const pairPoint = await savedPoint(pair, pairIndex);
    const partner = pairPoint.partnerReadout;
    const scoped = await page.locator(".scope-readings").innerText();
    assert.ok(
      scoped.includes(Math.abs(partner.i).toFixed(6)) || scoped.includes(Number(partner.i).toExponential(2)),
    );
    assert.match(scoped, /64 ·/);
    await page.getByText("查看游标附近的读出载波重建", { exact: true }).click();
    await page.getByRole("img", { name: "Read out 局部载波重建", exact: true }).waitFor();
    await select("分量").selectOption("I/Q");
    await select("时间范围").selectOption("关断与尾波");
    await field("读出样本游标").focus();
    await page.keyboard.press("End");
    assert.match(await page.locator(".scope-table tbody tr").first().innerText(), /—/);
    const [samplesDownload] = await Promise.all([
      page.waitForEvent("download"),
      button("逐样本 CSV").click(),
    ]);
    assert.equal(new URL(page.url()).searchParams.get("rx"), "Q1");
    assert.equal(new URL(page.url()).searchParams.get("window"), "tail");
    await page.reload();
    await pointReady();
    assert.equal(await select("接收通道").inputValue(), "Q1");
    assert.equal(await select("时间范围").inputValue(), "关断与尾波");
    assert.equal(Number(await field("读出样本游标").inputValue()), partner.readOut.i.length - 1);
    const samplesCsv = await fs.readFile(await samplesDownload.path(), "utf8");
    assert.equal(samplesCsv.trim().split(/\r?\n/).length, partner.readIn.i.length + 1);
    await stage("采集记录");
    await page.getByRole("heading", { name: "本条线路的读数" }).waitFor();
    assert.equal(await page.locator(".count-grid > div").count(), 9);
    await page.goto(origin + "/?procedure=sq_ramsey");
    await page.getByRole("dialog", { name: "新建实验" }).waitFor();
    assert.equal(await select("蓝图实验方法").inputValue(), "sq_ramsey");
    const ramsey = await execute();
    assert.equal(ramsey.slices.length, 2);
    await page.reload();
    await pointReady();
    assert.equal(await page.getByRole("dialog").count(), 0);
    await select("选择实验条件").selectOption("1");
    await stage("入射微波");
    await pointReady();
    await select("查看脉冲段").selectOption({ index: 1 });
    await select("时间范围").selectOption("激励前沿");
    await saveScreenshot("blueprint-readout.png");
    await page.goto(origin + "/?procedure=tq_cz_setup");
    await page.getByRole("dialog").waitFor();
    await button("编译波形").click();
    await page.getByRole("heading", { name: "CZ 波形编译预览" }).waitFor();
    assert.equal(await page.locator(".readout-scope").count(), 0);
    assert.equal(await page.locator(".response").count(), 0);
    await setMode("纯数据视图");
    assert.equal(await page.locator(".scene-panel").count(), 0);
    await page.goto(origin + "/?blueprint=1");
    await page.getByRole("dialog", { name: "实验蓝图" }).waitFor();
    await field("搜索实验蓝图").fill("过程层析");
    await page.getByText("16输入×9基过程层析", { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await saveScreenshot("blueprint-library.png");
    assert.deepEqual(errors, []);
    const journey = await require("./check-console-journey.cjs").checkJourney(page, origin, vna, output);
    await require("./check-console-schematic.cjs").checkSchematic(page, origin, journey.id, output);
    assert.deepEqual(errors, []);
    const result = {
      status: "pass",
      engine: vna.engine,
      counts: { vna: vna.count, rabi: rabi.count, resonator: cavity.count },
      styles: 3,
      modes: 3,
      verified: [
        "reference-plane ratio",
        "gate mean",
        "CSV",
        "point JSON",
        "custom scan",
        "manual axes",
        "playback",
        "history after restart",
        "320px layout",
        "15-step blueprint navigation",
        "partner readout mean",
        "raw waveform CSV",
        "RF reconstruction",
        "144-circuit tomography discovery",
        "CZ compile without ADC",
        "method deep link and reload",
        "single-qubit handoffs and automatic stage replay",
        "zero blank or mixed replay frames",
        "three schematic scales, touch zoom, matched state and frozen Reading",
      ],
      browserErrors: errors,
    };
    await fs.writeFile(path.join(output, "browser-acceptance.json"), JSON.stringify(result, null, 2));
    console.log(result);
  } finally {
    if (browser) await browser.close();
    await stop();
    await fs.rm(temp, { recursive: true, force: true });
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
