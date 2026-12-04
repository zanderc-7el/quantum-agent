const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.env.QCAL_SURFACE_URL || "http://127.0.0.1:8765";
  const output = process.argv[2] && path.resolve(process.argv[2]);
  if (output) fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.QCAL_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, locale: "zh-CN" });
    page.setDefaultTimeout(45_000);
    const errors = [], writes = [], blocked = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/**", route => {
      const request = route.request();
      const endpoint = new URL(request.url()).pathname;
      if (request.method() === "GET") return route.continue();
      if (request.method() === "POST" && endpoint.startsWith("/api/surface-code/")) {
        writes.push(endpoint.split("/").at(-1));
        return route.continue();
      }
      blocked.push(endpoint);
      return route.abort();
    });
    const lab = page.frameLocator('iframe[title="表面码实验台"]');
    const response = name => page.waitForResponse(r =>
      new URL(r.url()).pathname === "/api/surface-code/" + name && r.request().method() === "POST");
    const capture = async name => {
      if (output) await page.screenshot({ path: path.join(output, name + ".png") });
    };
    const tab = name => page.getByRole("button", { name, exact: true });
    await page.goto(origin + "/?sciencePanel=surface-code#science");
    await lab.locator("#layout-content svg").first().waitFor();
    assert.equal(await tab("表面码").getAttribute("aria-pressed"), "true");
    await tab("脉冲时序").click();
    assert.equal(new URL(page.url()).searchParams.has("sciencePanel"), false);
    await tab("表面码").click();
    assert.equal(new URL(page.url()).searchParams.get("sciencePanel"), "surface-code");
    await lab.locator("#layout-content svg").first().waitFor();
    await lab.locator("#circuit-content svg").first().waitFor();
    assert.equal(await lab.locator("#result-state").innerText(), "等待运行");
    await capture("01-workbench");
    const theme = await lab.locator("html").getAttribute("data-theme");
    assert.ok(["light", "dark"].includes(theme));
    const themeButton = page.getByRole("button", { name: /切换.*主题/ });
    await themeButton.click();
    await lab.locator(theme === "dark" ? 'html[data-theme="light"]' : 'html[data-theme="dark"]').waitFor();
    await capture("01-alternate-theme");
    await themeButton.click();
    await lab.locator('html[data-theme="' + theme + '"]').waitFor();
    const changed = response("layout");
    await lab.locator('[name="distance"]').selectOption("5");
    assert.equal((await changed).ok(), true);
    const reset = response("layout");
    await lab.locator("#reset-button").click();
    assert.equal((await reset).ok(), true);
    assert.equal(await lab.locator('[name="distance"]').inputValue(), "3");
    assert.equal(writes.includes("simulate"), false);

    const sampled = response("simulate");
    await lab.locator("#run-button").click();
    const http = await sampled;
    assert.equal(http.status(), 200);
    const result = await http.json();
    assert.equal(result.rate.shots, 20000);
    assert.equal(result.rate.count, 3267);
    await lab.getByText("当前配置已完成", { exact: true }).waitFor();
    await capture("02-sampled");
    await lab.locator('[data-nav="analysis"]').click();
    await lab.locator("#analysis-content svg, #analysis-content table").first().waitFor();
    await capture("03-analysis");
    const replay = response("replay");
    await lab.locator('[data-nav="replay"]').click();
    assert.equal((await replay).ok(), true);
    await lab.locator(".rp-map-wrap svg").waitFor();
    const phase = await lab.locator(".rp-phase").innerText();
    await lab.locator(".rp-next").click();
    assert.notEqual(await lab.locator(".rp-phase").innerText(), phase);
    await capture("04-replay");
    await page.reload();
    await lab.locator("#restore-result").waitFor();
    assert.equal(await lab.locator("#result-state").innerText(), "等待运行");
    await lab.locator("#restore-result").click();
    await lab.getByText("上次运行结果", { exact: true }).waitFor();
    assert.equal(writes.filter(x => x === "simulate").length, 1);
    assert.deepEqual(errors, []);
    assert.deepEqual(blocked, []);
    const receipt = { shots: result.rate.shots, failures: result.rate.count, rate: result.rate.rate,
      budgetTerms: result.budgets.length, writes, pageErrors: errors, unrelatedWrites: blocked };
    if (output) fs.writeFileSync(path.join(output, "browser-verification.json"), JSON.stringify(receipt, null, 2));
    console.log(JSON.stringify(receipt));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
