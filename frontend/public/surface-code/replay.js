import { surfaceFetch } from "./api.js";
const cases = {
  data_x: ["数据位 X 翻转", "单个数据位", "在测量等待窗口注入 X，观察下一次稳定子检查。"],
  data_z: ["数据位 Z 翻转", "单个数据位", "在测量等待窗口注入 Z，观察相位翻转留下的探测事件。"],
  readout: ["辅助位读出翻转", "测量记录", "翻转一次辅助位测量记录，观察同一位置相邻时刻的事件。"],
  cz_zz: ["CZ 门后相关 ZZ", "双比特门", "在一次 CZ 操作后，对两个参与比特同时施加 Z。"],
  logical_chain: ["贯穿码面的逻辑错误链", "多个数据位", "在同一窗口沿一条逻辑路径注入多个故障，检查端点和最终逻辑读出。"],
};

const stylesheet = new URL("./replay.css", import.meta.url).href;
if (!document.querySelector('link[href="' + stylesheet + '"]')) {
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = stylesheet;
  document.head.append(link);
}

function phase(round, total) {
  if (round === 0) return "初始化";
  if (round === total + 1) return "最终读出";
  return `第 ${round} 轮`;
}

function mapSvg(trace, round) {
  const coords = new Map(trace.qubits.map(q => [q.id, q]));
  const xs=trace.qubits.map(q=>q.x), ys=trace.qubits.map(q=>q.y);
  const minX=Math.min(...xs), minY=Math.min(...ys);
  const width=90+46*(Math.max(...xs)-minX), height=82+42*(Math.max(...ys)-minY);
  const xy = p => [45 + 46 * (p.x-minX), 42 + 42 * (p.y-minY)];
  const point = q => xy(q).join(",");
  const here = trace.detectors.filter(d => d.fired && d.round === round);
  const injected = new Set(trace.faults.filter(f => f.round === round).flatMap(f => f.qubits));
  const lines = trace.couplings.map(([a,b]) => `<polyline points="${point(coords.get(a))} ${point(coords.get(b))}"/>`).join("");
  const chain = trace.example === "logical_chain" && injected.size
    ? `<polyline class="rp-chain" points="${[...injected].map(q => point(coords.get(q))).join(" ")}"/>` : "";
  const matches = round === trace.rounds + 1 ? trace.matching_edges.map(([a,b]) => {
    const from = trace.detectors.find(d => d.id === a);
    const to = trace.detectors.find(d => d.id === b);
    const [x,y] = xy(from || to);
    if (!from || !to) return `<g class="rp-match"><title>匹配至解码图边界</title><path d="M${x} ${y} l-15 -15 h-6"/><circle cx="${x-21}" cy="${y-15}" r="3"/></g>`;
    if (from.x === to.x && from.y === to.y) {
      return `<circle class="rp-match" cx="${x}" cy="${y}" r="19"><title>跨时刻匹配 D${a} ↔ D${b}</title></circle>`;
    }
    return `<polyline class="rp-match" points="${point(from)} ${point(to)}"><title>匹配边 D${a} ↔ D${b}</title></polyline>`;
  }).join("") : "";
  const nodes = trace.qubits.map(q => {
    const [x,y] = xy(q);
    const mark = q.data ? '<circle class="rp-qdata" r="12"/>' : '<rect class="rp-qcheck" x="-8.5" y="-8.5" width="17" height="17" rx="2" transform="rotate(45)"/>';
    const detectors = here.filter(d => d.x === q.x && d.y === q.y);
    const fired = detectors.length > 0;
    const fault = injected.has(q.id);
    const halos = (fault ? '<circle class="rp-fault" r="18"/>' : '') + (fired ? '<circle class="rp-hit" r="16.5"/>' : '');
    return `<g transform="translate(${x} ${y})"><title>q${q.id} · ${q.data ? "数据位" : "辅助位"}${fault ? " · 故障注入" : ""}${fired ? ' · ' + detectors.map(d => 'D' + d.id).join('、') : ''}</title>${halos}${mark}<text class="rp-qid" dy=".35em">${q.id}</text>${fired ? `<text class="rp-hit-id" x="13" y="-14">${detectors.map(d => 'D' + d.id).join('/')}</text>` : ''}</g>`;
  }).join("");
  return `<svg class="${trace.distance>3 ? "rp-large-map" : ""}" viewBox="0 0 ${width} ${height}" style="--map-min:${Math.round(.76*width)}px; --map-max:${width}px" role="img" aria-label="码距 ${trace.distance}，${phase(round, trace.rounds)}的比特与探测事件"><g class="rp-links">${lines}</g>${chain}${matches}${nodes}</svg>`;
}

function detectorLabel(d, rounds) {
  return `D${d.id} · ${phase(d.round, rounds)}`;
}

export function initReplay(container, getConfig) {
  container.classList.add("rp");
  container.innerHTML = `
    <div class="rp-picker"><label for="rp-case">选择故障案例</label><select id="rp-case">${Object.entries(cases).map(([id,[name]]) => `<option value="${id}">${name}</option>`).join("")}</select><span class="rp-context"></span></div>
    <div class="rp-status" role="status" hidden></div>
    <div class="rp-grid" hidden>
      <section class="rp-pane rp-map"><header><h2>码面上的故障轨迹</h2><strong class="rp-phase"></strong></header>
        <div class="rp-map-wrap"></div>
        <div class="rp-legend"><span><i class="rp-key data"></i>数据位</span><span><i class="rp-key check"></i>辅助位</span><span><i class="rp-key fault"></i>故障注入</span><span><i class="rp-key hit"></i>探测事件</span><span class="rp-match-label" hidden><i class="rp-key match"></i>解码匹配</span></div>
        <div class="rp-transport"><div class="rp-phase-line" role="group" aria-label="选择回放时刻"></div>
          <div class="rp-controls"><button class="rp-prev" type="button">上一步</button><button class="rp-play" type="button">播放</button><button class="rp-next" type="button">下一步</button></div>
        </div>
      </section>
      <div class="rp-details"><section class="rp-pane"><header><h2>注入设置</h2></header><div class="rp-detail-body rp-setup"></div></section>
        <section class="rp-pane"><header><h2>探测与解码</h2><strong class="rp-verdict"></strong></header><div class="rp-detail-body rp-observation"></div></section></div>
    </div>`;
  const el = selector => container.querySelector(selector);
  const chooser = el("#rp-case");
  const status = el(".rp-status");
  const grid = el(".rp-grid");
  let trace = null, round = 0, timer = 0, activeKey = "", pending = null;
  let busy = false, closed = false, desiredKey = "";
  const listeners = new AbortController();
  const listen = (node, event, handler) => node.addEventListener(event, handler, { signal: listeners.signal });
  const play = el(".rp-play");

  function pause() {
    window.clearInterval(timer);
    timer = 0;
    play.textContent = trace && round === trace.rounds + 1 ? "重新播放" : "播放";
  }

  function draw() {
    if (!trace) return;
    const final = round === trace.rounds + 1;
    const here = trace.detectors.filter(d => d.fired && d.round === round);
    const seen = trace.detectors.filter(d => d.fired && d.round <= round);
    el(".rp-phase").textContent = phase(round, trace.rounds);
    el(".rp-map-wrap").innerHTML = mapSvg(trace, round);
    el(".rp-match-label").hidden = !final || !trace.matching_edges.length;
    const timeline = el(".rp-phase-line");
    if (timeline.children.length !== trace.rounds + 2) {
      timeline.innerHTML = Array.from({length:trace.rounds + 2}, (_, i) => `<button type="button" data-round="${i}" aria-label="${phase(i,trace.rounds)}">${i === 0 ? "准备" : i === trace.rounds + 1 ? "读出" : 'R' + i}</button>`).join("");
    }
    for (const btn of timeline.children) {
      if (Number(btn.dataset.round) === round) btn.setAttribute("aria-current","step");
      else btn.removeAttribute("aria-current");
    }
    el(".rp-prev").disabled = round === 0;
    el(".rp-next").disabled = final;
    play.textContent = timer ? "暂停" : final ? "重新播放" : "播放";
    const verdict = el(".rp-verdict");
    verdict.className = "rp-verdict";
    verdict.textContent = final ? trace.failed === null ? "无法匹配" : trace.failed ? "逻辑失败" : "纠错成功" : "等待最终读出";
    if (final) verdict.classList.add(trace.failed === false ? "pass" : "warn");
    const tags = ds => ds.map(d => `<span class="rp-tag">${detectorLabel(d,trace.rounds)}</span>`).join("");
    let observation = `<div class="rp-counts"><div><small>本步事件</small><b>${here.length}</b></div><div><small>累计事件</small><b>${seen.length}</b></div></div>`;
    observation += seen.length ? `<div class="rp-tags">${tags(seen)}</div>` : '<p class="rp-sub">截至当前时刻，尚未触发探测器。</p>';
    if (final) {
      const label = id => id === -1 ? "边界" : `D${id}`;
      const edges = trace.matching_edges.map(([a,b]) => `${label(a)} ↔ ${label(b)}`).join("、");
      observation += `<dl class="rp-kv rp-decoded"><div><dt>逻辑翻转真值</dt><dd>${trace.truth}</dd></div><div><dt>PyMatching 预测</dt><dd>${trace.prediction ?? "—"}</dd></div></dl>`;
      if (trace.decoder_note) observation += '<p class="rp-sub">当前解码图无法匹配这组强制注入事件。</p>';
      else if (edges) observation += `<p class="rp-sub">匹配边　${edges}</p>`;
      else if (trace.failed) observation += '<p class="rp-sub">完整错误链改变了逻辑读出，沿途的探测事件两两抵消。</p>';
    }
    el(".rp-observation").innerHTML = observation;
  }

  function show(next) {
    trace = next;
    round = Math.min(...trace.faults.map(f => f.round));
    grid.hidden = false;
    status.hidden = true;
    el(".rp-context").textContent = `d = ${trace.distance}　·　${trace.basis} 基存储　·　${trace.rounds} 轮`;
    const details = trace.faults.map(f => {
      const name = f.outcome === "record_flip" ? "记录翻转" : f.outcome;
      return `<div class="rp-fault-row"><strong>${name}</strong><span>${f.qubits.map(q => "q" + q).join("、")}</span><small>R${f.round} · tick ${f.tick}</small></div>`;
    }).join("");
    el(".rp-setup").innerHTML = `<p>${cases[next.example][2]}</p>${details}<p class="rp-sub">本次仅强制注入列出的故障。解码权重取自工作台配置。</p>`;
    draw();
  }

  async function runQueue() {
    if (busy || closed) return;
    busy = true;
    try {
      while (pending && !closed) {
        const job = pending;
        pending = null;
        try {
          const res = await surfaceFetch("replay",{method:"POST",headers:{"Content-Type":"application/json"},body:job.key,signal:listeners.signal});
          const json = await res.json();
          if (closed || desiredKey !== job.key) continue;
          if (!res.ok) throw new Error(json.error || "故障轨迹计算失败");
          activeKey = job.key;
          show(json);
        } catch (e) {
          if (closed || desiredKey !== job.key) continue;
          activeKey = "";
          status.replaceChildren(document.createTextNode(e.message + "　"));
          const retry = document.createElement("button");
          retry.type = "button"; retry.textContent = "重新加载"; retry.onclick = refresh;
          status.append(retry);
        }
      }
    } finally { busy = false; }
  }

  function refresh() {
    if (closed) return;
    const key = JSON.stringify({config:getConfig(),example:chooser.value});
    if (activeKey === key && !grid.hidden || desiredKey === key && busy) return;
    desiredKey = key;
    pause();
    grid.hidden = true;
    trace = null;
    el(".rp-context").textContent = "";
    status.textContent = "正在从电路计算故障轨迹…";
    status.hidden = false;
    pending = {key};
    runQueue();
  }

  listen(chooser,"change",refresh);
  listen(el(".rp-prev"),"click",() => { pause(); if (round > 0) round--; draw(); });
  listen(el(".rp-next"),"click",() => { pause(); if (round <= trace.rounds) round++; draw(); });
  listen(el(".rp-phase-line"),"click",e => {
    const btn = e.target.closest("button[data-round]");
    if (btn) { pause(); round = Number(btn.dataset.round); draw(); }
  });
  listen(play,"click",() => {
    if (timer) { pause(); return; }
    if (round === trace.rounds + 1) round = 0;
    timer = window.setInterval(() => {
      if (document.hidden || !container.getClientRects().length) { pause(); return; }
      round++;
      if (round >= trace.rounds + 1) pause();
      draw();
    }, 1050);
    draw();
  });
  refresh();
  return {refresh,pause,destroy() { closed = true; pause(); listeners.abort(); container.replaceChildren(); }};
}
