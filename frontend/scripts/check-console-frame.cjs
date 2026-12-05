// Observe actual painted frames between archive points, including a slow localhost response.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

async function checkFrames(page, url, delayMs, automatic = false) {
  await page.route("**/points/*", async (route) => {
    if (delayMs) await new Promise((resolve) => setTimeout(resolve, delayMs));
    await route.continue().catch(() => {});
  });
  await page.goto(url);
  await page.locator("#readout").waitFor();
  const original = Number(await page.locator("main").getAttribute("data-point"));
  await page.evaluate(() => {
    const first = document.querySelector("#readout");
    const heights = [],
      blank = [];
    let raf,
      count = 0;
    function frame(t) {
      count++;
      if (!document.querySelector("#readout")) blank.push(t);
      heights.push(document.querySelector(".replay").getBoundingClientRect().height);
      raf = requestAnimationFrame(frame);
    }
    raf = requestAnimationFrame(frame);
    window.stopFrameCheck = () => {
      cancelAnimationFrame(raf);
      return {
        frames: count,
        blank: blank.length,
        replaced: first !== document.querySelector("#readout"),
        heightSwing: Math.round(Math.max(...heights) - Math.min(...heights)),
      };
    };
  });
  await page.getByRole("button", { name: automatic ? "逐点回放" : "下一个扫描点", exact: true }).click();
  await page.waitForFunction(
    (n) => Number(document.querySelector("main").dataset.point) === n && document.querySelector("#readout"),
    original + (automatic ? 3 : 1),
  );
  if (automatic) await page.getByRole("button", { name: "暂停回放", exact: true }).click();
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  );
  const result = await page.evaluate(() => window.stopFrameCheck());
  await page.unroute("**/points/*");
  console.log(JSON.stringify({ delayMs, automatic, ...result }));
  return result;
}

if (require.main === module)
  (async () => {
    const browser = await chromium.launch({ executablePath: process.env.QCAL_CHROME });
    try {
      const page = await browser.newPage({ viewport: { width: 1350, height: 940 } });
      const results = [];
      for (const delay of [0, 100, 100]) results.push(await checkFrames(page, process.argv[2], delay));
      results.push(await checkFrames(page, process.argv[2], 100, true));
      for (const result of results) {
        assert.equal(result.blank, 0, "the waveform vanished between two archived samples");
        assert.equal(result.replaced, false, "the scope was remounted between two samples");
        assert.ok(result.heightSwing <= 3, "the replay panel collapsed between samples");
      }
    } finally {
      await browser.close();
    }
  })().catch((e) => {
    console.error(e.message);
    process.exitCode = 1;
  });
module.exports = { checkFrames };
