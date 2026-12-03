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
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN", acceptDownloads: true });
    const errors = [], blocked = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/api/**", route => {
      if (route.request().method() === "GET") return route.continue();
      const url = new URL(route.request().url());
      if (url.pathname.startsWith("/api/science/qutip/jobs")) return route.continue();
      blocked.push(url.pathname);
      return route.abort();
    });
    await page.goto(origin + "/#science");
    const workflows = await (await page.request.get(origin + "/api/workflows")).json();
    if (Array.isArray(workflows) && workflows.length > 0) {
      await page.waitForFunction(() => document.querySelector('select[aria-label="分析关联实验"]')?.value);
    }
    await page.getByRole("button", { name: "仿真实测对照", exact: true }).click();
    const card = page.locator(".qutip-comparison");
    const current = card.locator(".qutip-run").getByRole("status");
    const start = card.getByRole("button", { name: "模拟", exact: true });
    const method = card.getByLabel("QuTiP 实验");
    const fetchJob = async () => {
      const id = await card.locator(".qutip-native-process").getAttribute("data-run-id");
      return page.request.get(origin+"/api/science/qutip/jobs/"+id).then(response=>response.json());
    };
    const waitDone = async () => {
      await current.filter({ hasText: /已完成|失败/ }).waitFor({timeout:75000});
      const job = await fetchJob();
      assert.equal(job.status,"completed",job.error);
      return job;
    };
    const report = job => ({
      id:job.id, method:job.procedureId, mode:job.mode, points:job.completed, total:job.total,
      orderedQubits:job.orderedQubits, metrics:job.comparison.metrics, reason:job.comparison.reason,
      rawSources:[job.calibrationSource?.id,job.targetSource?.id], missingData:job.missingData,
    });
    const finished = [];
    for (const id of ["sq_t1","sq_rabi_time","sq_spectroscopy","sq_ramsey","sq_echo","ro_resonator_survey"]) {
      await method.selectOption(id);
      await card.getByLabel("数据集", { exact: true }).selectOption("setup");
      await start.click();
      const job = await waitDone();
      assert.equal(job.mode,"comparison");
      assert.equal(job.calibrationSource.stage,"measure");
      assert.equal(job.targetSource.stage,"verify");
      assert.equal(Object.hasOwn(job.options,"driveGainHzPerAU"),false);
      finished.push(report(job));
      if(id==="sq_t1")await card.locator(".qutip-result").screenshot({path:path.join(output,"q11-t1-comparison.png")});
    }
    for (const id of ["pair_conditional_ramsey","pair_exchange","pair_cz"]) {
      await method.selectOption(id);
      await card.getByRole("heading",{name:"仅仿真",exact:true}).waitFor();
      assert.match(await card.innerText(),/完成实测对照需要/);
      await start.click();
      if(id==="pair_cz"){
        await card.getByRole("button",{name:"取消仿真",exact:true}).click();
        await current.filter({hasText:"已取消"}).waitFor({timeout:12000});
        const cancelled=await fetchJob();
        await card.getByRole("button",{name:"用冻结输入重试",exact:true}).click();
        const completed=await waitDone();
        assert.equal(completed.id,cancelled.id);
        assert.equal(completed.planHash,cancelled.planHash);
        assert.equal(completed.total,315);
        await card.getByRole("img",{name:/QuTiP 预测/}).waitFor();
        await card.getByRole("combobox",{name:/切片/}).selectOption("10");
        await card.getByRole("img",{name:/切片/}).waitFor();
        await card.screenshot({path:path.join(output,"pair-cz-simulation.png")});
        finished.push({...report(completed),cancelledAt:cancelled.completed,retryKeptFrozenInput:true});
      }else{
        const completed=await waitDone();
        assert.equal(completed.mode,"simulation");
        assert.ok(completed.missingData.length);
        assert.equal(completed.comparison.metrics.comparableCount,0);
        finished.push(report(completed));
      }
    }
    const reportUrl = new URL(await card.getByRole("link", { name: "打开本次报告" }).getAttribute("href"), page.url()).href;
    await page.goto(reportUrl);
    await current.filter({hasText:"已完成 · 315 / 315 点"}).waitFor();
    assert.deepEqual(errors,[]);
    assert.deepEqual(blocked,[]);
    fs.writeFileSync(path.join(output,"p1-browser.json"),JSON.stringify({origin,jobs:finished,refreshed:true,otherWrites:0},null,2));
    console.log("P1 UI acceptance passed " + page.url());
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
