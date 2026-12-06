// Exercises the production page and only reads an already-complete journey.
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs/promises");

async function checkSchematic(page, origin, id, output) {
  const base = origin + "/api/science/console";
  const direct = origin + "/signal-schematic.html?journey=" + id;
  const get = async (url) => {
    const response = await page.request.get(url);
    assert.equal(response.status(), 200);
    return response.json();
  };
  const journey = await get(base + "/journeys/" + id);
  assert.equal(journey.steps.length, 8);
  const panel = page.locator(".drawing-panel");
  const sheet = page.locator(".sd-paper");
  const button = (label) => page.getByRole("button", { name: label, exact: true });
  const zoom = (n) => page.waitForSelector('.drawing-panel[data-zoom="' + n + '"]');
  const stepAt = (n) =>
    page.waitForSelector('.journey-panel[data-step="' + n + '"][data-run="' + journey.steps[n].runId + '"]');
  const snap = async (file) => {
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: path.join(output, file) });
  };
  await page.setViewportSize({ width: 1366, height: 915 });
  await page.goto(direct + "&step=1");
  await zoom(1);
  await stepAt(0);
  assert.equal(await panel.locator("[data-device]").count(), 4);
  assert.equal(await panel.locator(".sd-traces").count(), 0);
  assert.equal(await panel.locator('[data-active="true"]').count(), 2);
  assert.ok(await panel.locator('[data-device="adc"][data-idle="true"]').isVisible());
  await page.getByLabel("界面风格").selectOption("paper");
  await snap("schematic-1x-vna.png");
  await sheet.hover();
  await page.mouse.wheel(0, -64);
  await zoom(2);
  assert.equal(await panel.locator(".sd-traces svg[role=img]").count(), 2);
  assert.ok((await sheet.textContent()).includes("网分 P2"));
  await button("放大图纸").click();
  await zoom(4);
  assert.equal(await page.locator("[data-bloch-z]").getAttribute("data-bloch-z"), "1");
  await sheet.focus();
  await page.keyboard.press("0");
  await zoom(1);
  await button("查看矢量网分").focus();
  await page.keyboard.press("Enter");
  await zoom(2);

  // Delay point responses and observe each animation frame across the original eight records.
  await page.route("**/points/*", async (route) => {
    await new Promise((r) => setTimeout(r, 90));
    await route.continue().catch(() => {});
  });
  await page.evaluate(() => {
    const root = document.querySelector(".drawing-panel"),
      canvas = root.querySelector(".sd-canvas");
    let id,
      frames = 0,
      blank = 0,
      mixed = 0,
      replaced = 0;
    function read() {
      const main = document.querySelector("main"),
        bench = document.querySelector(".drawing-panel"),
        flow = document.querySelector(".journey-panel");
      if (
        !bench ||
        !flow ||
        !bench.querySelector(".sd-readings b") ||
        bench.querySelectorAll(".sd-traces svg[role=img]").length !== 2
      )
        blank++;
      if (
        bench?.dataset.run !== main.dataset.run ||
        flow?.dataset.run !== main.dataset.run ||
        bench?.dataset.point !== main.dataset.point
      )
        mixed++;
      if (bench !== root || bench?.querySelector(".sd-canvas") !== canvas) replaced++;
      frames++;
      id = requestAnimationFrame(read);
    }
    read();
    window.endSchematicFrames = () => {
      cancelAnimationFrame(id);
      return { frames, blank, mixed, replaced };
    };
  });
  for (let n = 1; n < 8; n++) {
    await button("下一步").click();
    await stepAt(n);
    assert.equal(await panel.getAttribute("data-run"), journey.steps[n].runId);
    assert.ok((await page.locator(".journey-handoff").innerText()).includes(journey.steps[n].rule));
    assert.equal(await panel.locator(".sd-traces .gate rect").count(), 2);
  }
  const frames = await page.evaluate(() => window.endSchematicFrames());
  assert.ok(frames.frames > 20);
  assert.deepEqual([frames.blank, frames.mixed, frames.replaced], [0, 0, 0]);
  await page.unroute("**/points/*");

  const rabi = journey.steps[2];
  const raw = (await get(base + "/runs/" + rabi.runId + "/points/" + rabi.point)).point;
  const t = Math.floor(raw.xy.i.length / 2);
  await page.goto(direct + "&step=3&zoom=4&t=" + t);
  await page.waitForSelector('[data-model-kind="samples"]');
  assert.match(await panel.locator(".sd-player output").innerText(), new RegExp("^" + t + " ns$"));
  const middle = Number(await panel.locator("[data-bloch-z]").getAttribute("data-bloch-z"));
  assert.ok(Math.abs(middle) < 0.35);
  await snap("schematic-4x-rabi.png");
  await button("播放时序").click();
  await page.waitForFunction(
    (t) => parseInt(document.querySelector(".sd-player output").textContent, 10) > t,
    t,
  );
  await button("暂停").click();
  assert.ok(Number(new URL(page.url()).searchParams.get("t")) > t);
  const slider = panel.getByRole("slider", { name: "原理图时序游标" });
  await slider.focus();
  await slider.press("End");
  await page.waitForFunction(
    () => Number(document.querySelector(".sd-paper [data-bloch-z]").dataset.blochZ) < -0.8,
  );
  assert.ok(
    Math.abs(Number(await panel.locator("[data-bloch-z]").getAttribute("data-bloch-z")) - (1 - 2 * raw.p1)) <
      1e-7,
  );
  await button("缩小图纸").click();
  await zoom(2);
  const ns = raw.gateNs[0] + 2;
  await slider.evaluate((el, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, String(v));
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }, ns);
  await page.waitForFunction(() =>
    document.querySelector(".sd-readings b")?.textContent.includes("ADC 积分中"),
  );
  assert.equal(await panel.locator('[data-net="in"][data-active="true"]').count(), 1);
  assert.equal(await panel.locator('[data-net="out"][data-active="true"]').count(), 1);
  const frozen = await panel.locator(".sd-readings span").innerText();
  const gate = raw.gateNs.map((x) => (x - raw.readStartNs) / raw.dtNs);
  for (const field of ["i", "q"]) {
    const window = raw.readOut[field].slice(...gate);
    const number = Number((window.reduce((s, a) => s + a, 0) / window.length).toFixed(5));
    assert.ok(frozen.includes(field.toUpperCase() + " " + number));
  }
  await snap("schematic-2x-rabi.png");
  await button("查看 XY 控制波形").click();
  assert.ok(await panel.getByRole("img", { name: "归档 XY 控制包络 · " + journey.qubit }).isVisible());
  assert.ok((await panel.locator(".sd-drive").innerText()).includes(raw.driveMHz + " MHz"));

  await page.getByRole("link", { name: "查看完整波形" }).click();
  assert.ok(await page.locator("details.schematic-details").evaluate((e) => e.open));
  assert.ok(await page.locator("#readout").isVisible());
  await page.getByLabel("界面风格").selectOption("contrast");
  await button("纯数据视图").click();
  assert.ok(new URL(page.url()).pathname.endsWith("/experiment-console.html"));
  assert.equal(await panel.count(), 0);
  assert.equal(await page.locator("main").getAttribute("data-run"), rabi.runId);
  await button("信号原理图").click();
  await zoom(1);
  assert.ok(new URL(page.url()).pathname.endsWith("/signal-schematic.html"));
  assert.equal(await page.locator("html").getAttribute("data-theme"), "contrast");
  await page.getByLabel("界面风格").selectOption("paper");
  await page.setViewportSize({ width: 390, height: 844 });
  await button("查看低温芯片").click();
  await page.waitForSelector('[data-model-kind="samples"]');
  await snap("schematic-mobile.png");
  await page.setViewportSize({ width: 320, height: 740 });
  for (const n of [4, 2, 1]) {
    await zoom(n);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    if (n > 1) await button("缩小图纸").click();
  }
  await sheet.scrollIntoViewIfNeeded();
  const box = await sheet.boundingBox(),
    cx = box.x + box.width * 0.5,
    cy = box.y + box.height * 0.5;
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 2 });
  for (const [type, gap] of [
    ["touchStart", 48],
    ["touchMove", 74],
    ["touchEnd", 0],
  ]) {
    const touchPoints = gap
      ? [
          { x: cx - gap, y: cy, id: 1 },
          { x: cx + gap, y: cy, id: 2 },
        ]
      : [];
    await cdp.send("Input.dispatchTouchEvent", { type, touchPoints });
  }
  await zoom(2);
  await cdp.detach();
  assert.equal(await page.locator('path[d*="NaN"],path[d*="Infinity"]').count(), 0);
  const list = await get(base + "/runs");
  for (const [method, type] of [
    ["tq_truth_table", "boundaries"],
    ["tq_cz_setup", "program"],
  ]) {
    const rec = list.find((x) => x.experiment === method);
    if (!rec) continue;
    await page.goto(origin + "/signal-schematic.html?run=" + rec.id + "&zoom=4");
    await page.waitForSelector('[data-model-kind="' + type + '"]');
    if (type === "program") {
      assert.ok((await panel.locator(".sd-readings").innerText()).includes("无 ADC Reading"));
      assert.equal(await panel.locator("[data-bloch-z]").count(), 0);
    } else {
      const select = panel.getByLabel("图纸接收通道");
      await select.selectOption({ index: 1 });
      assert.match(await panel.locator(".sd-head-ref").textContent(), /Q1/);
      assert.ok(await panel.locator("[data-bloch-z]").count());
    }
  }
  await fs.writeFile(path.join(output, "schematic-frames.json"), JSON.stringify(frames, null, 2));
  console.log("schematic frames", frames);
  return frames;
}
module.exports = { checkSchematic };
