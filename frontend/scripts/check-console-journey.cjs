// Runs inside the console's real HTTP/browser fixture with a persistent SQLite archive.
const assert = require("node:assert/strict");
const path = require("node:path");
const { checkFrames } = require("./check-console-frame.cjs");
async function checkJourney(page, origin, vna, output) {
  await page.setViewportSize({ width: 1366, height: 950 });
  const source = origin + "/?run=" + vna.id + "&point=0&stage=input&view=bench";
  const frames = await checkFrames(page, source, 110);
  assert.deepEqual([frames.blank, frames.replaced, frames.heightSwing], [0, false, 0]);
  const playing = await checkFrames(page, source, 100, true);
  assert.deepEqual([playing.blank, playing.replaced, playing.heightSwing], [0, false, 0]);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const panel = page.getByRole("region", { name: "单比特蓝图连续回放" });
  await button("单比特蓝图回放").click();
  assert.ok(await page.getByRole("checkbox", { name: "以当前网分归档作为第一步" }).isChecked());
  await button("从网分开始").click();
  await panel.waitFor();
  assert.equal(await panel.locator(".journey-signal .plot svg[role='img']").count(), 3);
  assert.ok(await panel.getByRole("img", { name: "Port 1 · 入射 a₁ 载波重建" }).isVisible());
  assert.ok(await panel.getByRole("img", { name: "Port 2 · 透射 b₂ 载波重建" }).isVisible());
  const id = new URL(page.url()).searchParams.get("journey");
  assert.ok(id);
  const getDoc = async () =>
    await (await page.request.get(origin + "/api/science/console/journeys/" + id)).json();
  assert.equal((await getDoc()).steps[0].runId, vna.id);
  await page.route("**/points/*", async (route) => {
    await new Promise((r) => setTimeout(r, 90));
    await route.continue().catch(() => {});
  });
  await page.evaluate(() => {
    const absent = [],
      mixed = [];
    let handle,
      frames = 0;
    function capture() {
      const box = document.querySelector(".journey-panel");
      if (box) {
        frames++;
        if (!document.querySelector("#readout")) absent.push(frames);
        if (box.dataset.run !== document.querySelector("main").dataset.run) mixed.push(frames);
      }
      handle = requestAnimationFrame(capture);
    }
    capture();
    window.journeyFrameCheck = () => {
      cancelAnimationFrame(handle);
      return { frames, absent, mixed };
    };
  });
  let penultimate;
  for (let n = 1; n <= 7; n++) {
    await panel.getByRole("button", { name: "下一步", exact: true }).click();
    await page.waitForFunction(
      (n) => document.querySelector(".journey-panel")?.dataset.step === String(n),
      n,
    );
    const doc = await getDoc();
    const step = doc.steps[n];
    await page.waitForFunction((id) => document.querySelector("main").dataset.run === id, step.runId);
    assert.equal(doc.steps.length, n + 1);
    const receiving = await panel.locator(".journey-evidence button").nth(1).innerText();
    assert.ok(receiving.includes("ADC") && receiving.includes("Δφ"));
    for (const end of ["Read in", "Read out"]) {
      const plot = panel.getByRole("img", { name: end + " 包络与积分窗" });
      assert.ok(await plot.isVisible());
      assert.ok(Number(await plot.locator(".gate rect").getAttribute("width")) > 0);
    }
    assert.ok(await panel.getByRole("img", { name: "当前 Reading 的复平面向量" }).isVisible());
    assert.ok((await panel.locator(".journey-handoff").innerText()).includes(step.rule));
    if (n === 5) {
      await panel.locator(".journey-inputs summary").click();
      assert.ok((await panel.locator(".journey-inputs").innerText()).includes("每个 shot 最近中心判读"));
      await page.screenshot({ path: path.join(output, "single-blueprint-t1.png"), fullPage: true });
    }
    if (n === 6) penultimate = step.runId;
  }
  await panel.getByRole("button", { name: "上一步", exact: true }).click();
  await page.waitForFunction((id) => document.querySelector("main").dataset.run === id, penultimate);
  // Trigger a true three-stage automatic transition, then pause on the final archive.
  await page.getByRole("combobox", { name: "每个信号阶段停留时间" }).selectOption("1200");
  await panel.getByRole("button", { name: "连续回放", exact: true }).click();
  await page.waitForFunction(() => document.querySelector(".journey-panel").dataset.step === "7");
  await panel.getByRole("button", { name: "暂停流程", exact: true }).click();
  const observed = await page.evaluate(() => window.journeyFrameCheck());
  assert.ok(observed.frames > 10);
  assert.deepEqual(observed.absent, []);
  assert.deepEqual(observed.mixed, []);
  await page.unroute("**/points/*");
  const stepUrl = page.url();
  await page.reload();
  await panel.waitFor();
  assert.equal(new URL(page.url()).searchParams.get("step"), "8");
  assert.equal(new URL(page.url()).searchParams.get("journey"), id);
  assert.ok((await panel.innerText()).includes("最深线路平均 P(0)"));
  await button("纯数据视图").click();
  assert.equal(await page.locator(".scene-panel").count(), 0);
  await button("退出回放").click();
  assert.equal(await panel.count(), 0);
  await button("单比特蓝图回放").click();
  await page.locator(".journey-dialog .history-row").first().click();
  await panel.waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  console.log(
    "journey frames",
    JSON.stringify(observed),
    "resume",
    new URL(stepUrl).searchParams.get("step"),
  );
  return { id, observed };
}
module.exports = { checkJourney };
