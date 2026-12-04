// node scripts/check-surface-code-gate.cjs [origin]
// Browser-local inputs, one real local simulation, and archive restore; no device access.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { chromium } = require("playwright-core");

async function main() {
  const origin = process.argv[2] || "http://127.0.0.1:8765";
  const browser = await chromium.launch({
    executablePath: process.env.QCAL_CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe",
    headless: true,
  });
  try {
    const page = await browser.newPage({viewport:{width:1480, height:1000}, locale:"zh-CN", acceptDownloads:true});
    const writes = [];
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/**", route => {
      const req = route.request();
      const api = new URL(req.url()).pathname;
      if (req.method() === "GET") return route.continue();
      writes.push(api);
      return api.startsWith("/api/surface-code/") ? route.continue() : route.abort();
    });
    await page.goto(origin + "/?sciencePanel=surface-code#science");
    const frame = page.frameLocator('iframe[title="表面码实验台"]');
    const panel = frame.locator("#single-gate-import");
    const file = panel.locator("input[type=file]");
    const summary = panel.locator("summary");
    const confirm = panel.getByRole("button", {name:"应用到 H 门基础模型"});
    const probability = frame.locator('[name="p_1q"]');
    const twoQubit = frame.locator('[name="p_2q"]');
    const source = frame.locator("#single-gate-result-source");
    await summary.click();
    const downloadPromise = page.waitForEvent("download");
    await panel.getByRole("link", {name:"下载示例"}).click();
    const download = await downloadPromise;
    assert.equal(download.suggestedFilename(), "h-gate.example.json");
    const example = JSON.parse(readFileSync(await download.path(), "utf8"));
    const upload = async (name, data) => file.setInputFiles({
      name, mimeType:"application/json", buffer:Buffer.from(typeof data === "string" ? data : JSON.stringify(data)),
    });
    const initial = await probability.inputValue();
    const twoQubitInitial = await twoQubit.inputValue();
    await upload("invalid.json", "{");
    await panel.getByText("JSON 格式有误", {exact:false}).waitFor();
    await upload("rb.json", {...example, metric:"clifford_fidelity"});
    await panel.getByText("需要 H 平均门保真度。").waitFor();
    assert.equal(await confirm.count(),0);
    const shared = {sourceWorkflowId:"qa-child", attemptId:"qa-attempt"};
    await upload("reader.json", {schema:"qcal-reader-report/1", workflowId:"qa-parent", title:"Q11 测量报告",
      smartGate:{verified:true, fidelity:[
        {...shared, role:"首测", value:.98, operationId:"qa-first"},
        {...shared, role:"独立复测", value:.99, operationId:"qa-repeat"},
      ]}});
    await panel.getByText("仅供对照", {exact:false}).waitFor();
    assert.equal(await confirm.count(),0);
    assert.equal(await probability.inputValue(),initial);
    await upload("h-import.json", example);
    await confirm.waitFor();
    assert.equal(await probability.inputValue(),initial);
    const channel = frame.locator('[data-channel-editor="p_1q"]');
    await channel.locator('[data-mode="custom"]').click();
    assert.equal(await confirm.isEnabled(),false);
    await channel.locator('[data-mode="base"]').click();
    await confirm.click();
    assert.ok(Math.abs(Number(await probability.inputValue()) - .3) < 1e-12);
    assert.equal(await twoQubit.inputValue(),twoQubitInitial);
    await panel.locator(".scl-gate-active").filter({hasText:"h-import.json"}).waitFor();
    await frame.locator('[name="shots"]').fill("128");
    const resultWait = page.waitForResponse(r => new URL(r.url()).pathname === "/api/surface-code/simulate", {timeout:90_000});
    await frame.locator("#run-from-form").click();
    const response = await resultWait;
    assert.equal(response.status(),200);
    const json = await response.json();
    assert.equal(json.rate.shots,128);
    assert.ok(Math.abs(json.config.noise.p_1q - .003)<1e-14);
    assert.equal(json.config.noise.p_2q,Number(twoQubitInitial)/100);
    assert.equal(response.request().postDataJSON().gateImport,undefined);
    await source.waitFor();
    assert.match(await source.textContent(), /示例.*h-import\.json/);
    await page.reload();
    await frame.locator("#restore-result").click();
    await source.waitFor();
    assert.match(await source.textContent(), /h-import\.json/);
    await panel.locator(".scl-gate-active").waitFor();
    await probability.fill("0.5");
    assert.equal(await panel.locator(".scl-gate-active").isVisible(),false);
    assert.match(await source.textContent(), /h-import\.json/);
    await frame.locator("#reset-button").click();
    assert.equal(await probability.inputValue(),initial);
    assert.equal(writes.filter(p => p === "/api/surface-code/simulate").length,1);
    assert.equal(writes.filter(p => !p.startsWith("/api/surface-code/")).length,0);
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({origin, shots:json.rate.shots, p_1q:json.config.noise.p_1q,
      verified:["download","invalid JSON","metric rejection","X/2 report reference","custom channel exclusion",
        "preview and confirm","CZ unchanged","simulation","result provenance","restore","manual edit","reset"]}));
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
