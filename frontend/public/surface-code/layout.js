import { surfaceFetch } from "./api.js";
// The geometry and operator labels come from the currently executed H/CZ circuit.
const sheet = new URL("./layout.css", import.meta.url).href;
if (![...document.styleSheets].some(s => s.href === sheet)) {
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = sheet;
  document.head.append(link);
}
const NS = "http://www.w3.org/2000/svg";
function svg(tag, attributes, text) {
  const element = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  if (text !== undefined) element.textContent = text;
  return element;
}
function entry(tag, text, cls = "") {
  const element = document.createElement(tag);
  if (cls) element.className = cls;
  element.textContent = text;
  return element;
}

const asXY = q => [33 + 41 * q.x, 29 + 41 * q.y];
const qName = id => "q" + id;
const supportText = check => check.support.map(q => check.type + q).join(" · ");

function checkFace(check, nodes) {
  const [cx, cy] = asXY(nodes.get(check.id));
  const points = check.support.map(q => asXY(nodes.get(q)));
  if (points.length === 2) {
    const [[x1,y1],[x2,y2]] = points;
    const radius = Math.hypot(x2 - x1, y2 - y1) / 2;
    // The ancillary qubit is on the exterior arc, at the apex of the half-cell.
    const side = (x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1);
    return "M " + x1 + " " + y1 + " A " + radius + " " + radius + " 0 0 " + (side < 0 ? 1 : 0) +
      " " + x2 + " " + y2 + " Z";
  }
  points.sort(([ax,ay],[bx,by]) => Math.atan2(ay - cy, ax - cx) - Math.atan2(by - cy, bx - cx));
  return "M " + points.map(p => p.join(" ")).join(" L ") + " Z";
}

function makeBoard(model, nodes, checks) {
  const last = 2 * model.distance;
  const [right, bottom] = asXY({x:last, y:last});
  const board = svg("svg", {class:"sl-board", viewBox:`0 0 ${right+33} ${bottom+51}`, role:"group", "aria-label":"可操作的稳定子棋盘"});
  const guides = svg("g", {class:"sl-guides","aria-hidden":"true"});
  for (let n = 0; n <= last; n++) {
    const [x,y] = asXY({x:n,y:n});
    guides.append(svg("path", {d:`M ${x} 19 V ${bottom+10} M 21 ${y} H ${right+10}`}));
    guides.append(svg("text", {x:x,y:bottom+44,"text-anchor":"middle"}, n));
    guides.append(svg("text", {x:8,y:y+3,"text-anchor":"middle"}, n));
  }
  guides.append(svg("text", {x:right+17,y:bottom+44}, "x"), svg("text", {x:6,y:13}, "y"));
  board.append(guides);
  for (const check of checks.values()) {
    board.append(svg("path", {d:checkFace(check,nodes),class:"sl-face sl-type-" + check.type,
      "data-id":check.id,"aria-hidden":"true"}));
  }
  board.append(svg("g", {class:"sl-links","aria-hidden":"true"}));
  for (const node of model.qubits) {
    const [x,y] = asXY(node);
    const check = checks.get(node.id);
    const label = qName(node.id) + (check ? "，" + check.type + " 检查，权重 " + check.weight : "，数据位") +
      "，格点坐标 " + node.x + "，" + node.y;
    const g = svg("g", {class:"sl-node " + (check ? "sl-anc sl-type-" + check.type : "sl-data"),
      "data-id":node.id, tabindex:0, role:"button","aria-label":label,"aria-pressed":"false",
      transform:"translate(" + x + "," + y + ")"});
    g.append(svg("title", {}, label));
    // Transparent hit region around the visible glyph improves touch and keyboard access.
    g.append(svg("circle", {class:"sl-hit",r:19}));
    if (check) {
      g.append(svg("rect", {class:"sl-ring",x:-17,y:-14,width:34,height:28,rx:8}));
      g.append(svg("rect", {class:"sl-mark",x:-13.5,y:-10.5,width:27,height:21,rx:5}));
      g.append(svg("text", {class:"sl-anc-glyph",y:1}, check.type));
      g.append(svg("text", {class:"sl-anc-id",y:22}, qName(node.id)));
    } else {
      g.append(svg("circle", {class:"sl-ring",r:16}));
      g.append(svg("circle", {class:"sl-mark",r:12}));
      g.append(svg("text", {class:"sl-data-glyph",y:1}, qName(node.id)));
    }
    board.append(g);
  }
  return board;
}

function draw(container, model) {
  const nodes = new Map(model.qubits.map(q => [q.id, q]));
  const checks = new Map(model.checks.map(c => [c.id, c]));
  let pinned = model.checks.find(c => c.type === model.basis && c.weight === 4).id;
  let displayed = null;
  let round = 0;
  const wrap = entry("section", "", "sl-layout");
  wrap.setAttribute("aria-label", "交互稳定子码面");
  wrap.innerHTML = '<header class="sl-heading"><div><h2>稳定子码面</h2><p></p></div><div class="sl-legend">' +
    '<span><i class="sl-dot"></i>数据位</span><span><i class="sl-key-x">X</i>X 检查</span>' +
    '<span><i class="sl-key-z">Z</i>Z 检查</span></div></header>' +
    '<div class="sl-body"><div class="sl-map"></div><div class="sl-inspector"></div></div>';
  wrap.querySelector(".sl-heading p").textContent = "d = " + model.distance + " · " + (nodes.size - checks.size) +
    " 数据位 / " + checks.size + " 辅助位 · " + model.basis + " 基存储";
  const inspector = wrap.querySelector(".sl-inspector");
  const board = makeBoard(model,nodes,checks);
  const map = wrap.querySelector(".sl-map");
  const viewport = entry("div","","sl-map-viewport");
  viewport.append(board);
  map.append(viewport);
  const hint = entry("div","","sl-map-footer");
  hint.append(entry("span","点击锁定比特，悬停预览邻接关系。","sl-map-hint"));
  if (model.distance > 3) {
    wrap.classList.add("sl-large");
    const zoom = entry("button","放大码面","sl-chip");
    zoom.type = "button";
    zoom.setAttribute("aria-pressed","false");
    zoom.addEventListener("click",() => {
      const enlarged = viewport.classList.toggle("sl-enlarged");
      const enlargedWidth = Math.max((2 * model.distance + 1) * 41, viewport.clientWidth * 1.5);
      board.style.minWidth = enlarged ? Math.ceil(enlargedWidth) + "px" : "";
      zoom.textContent = enlarged ? "适应宽度" : "放大码面";
      zoom.setAttribute("aria-pressed",String(enlarged));
    });
    hint.append(zoom);
  }
  map.append(hint);
  const index = entry("div","","sl-check-index");
  index.setAttribute("aria-label","按稳定子类型选择辅助位");
  for (const type of ["X","Z"]) {
    const group = entry("div","","sl-index-group");
    group.append(entry("strong",type + " 校验","sl-index-title sl-type-"+type));
    for (const check of model.checks.filter(c => c.type === type)) {
      const button = entry("button",qName(check.id),"sl-chip");
      button.type = "button";
      button.dataset.check = check.id;
      button.setAttribute("aria-label",type+" 校验 "+qName(check.id));
      button.addEventListener("click",() => choose(check.id));
      group.append(button);
    }
    index.append(group);
  }
  if (model.distance > 3) {
    const allChecks = document.createElement("details");
    allChecks.className = "sl-all-checks";
    allChecks.append(entry("summary","查看全部 " + checks.size + " 个校验"),index);
    wrap.append(allChecks);
  } else wrap.append(index);
  container.replaceChildren(wrap);

  function choose(id) {
    pinned = id;
    for (const item of board.querySelectorAll("[role=button]"))
      item.setAttribute("aria-pressed", String(Number(item.dataset.id) === pinned));
    for (const item of index.querySelectorAll("[data-check]"))
      item.setAttribute("aria-pressed",String(Number(item.dataset.check) === pinned));
    inspect(id);
  }
  function pills(title, ids) {
    const section = entry("div","","sl-details-part");
    section.append(entry("h4",title));
    const row = entry("div","","sl-chips");
    for (const id of ids) {
      const check = checks.get(id);
      const button = entry("button",qName(id) + (check ? " · " + check.type : ""), "sl-chip");
      button.type = "button";
      button.addEventListener("click", () => {
        choose(id);
        board.querySelector('.sl-node[data-id="'+id+'"]').focus({preventScroll:true});
      });
      row.append(button);
    }
    section.append(row);
    return section;
  }
  function inspect(id) {
    if (displayed === id) return;
    displayed = id;
    const node = nodes.get(id);
    const check = checks.get(id);
    const touched = check ? check.support : model.checks.filter(c => c.support.includes(id)).map(c => c.id);
    board.classList.toggle("sl-data-selection", !check);
    const links = board.querySelector(".sl-links");
    links.replaceChildren();
    if (!check) {
      const [x1,y1] = asXY(node);
      for (const other of touched) {
        const [x2,y2] = asXY(nodes.get(other));
        const line = {x1,y1,x2,y2};
        links.append(svg("line",{...line,class:"sl-link-base"}),svg("line",{...line,class:"sl-link sl-type-"+checks.get(other).type}));
      }
    }
    for (const item of index.querySelectorAll("[data-check]")) {
      const linked = !check && touched.includes(Number(item.dataset.check));
      item.classList.toggle("sl-linked",linked);
    }
    for (const item of board.querySelectorAll("[data-id]")) {
      const gid = Number(item.dataset.id);
      item.classList.toggle("sl-selected", gid === id);
      item.classList.toggle("sl-linked", touched.includes(gid));
    }
    const title = entry("div","","sl-detail-title");
    title.append(entry("span",check ? check.type : "D",check ? "sl-type-badge sl-type-"+check.type : "sl-type-badge"),
      entry("h3",qName(id) + (check ? " · " + check.type + " 检查" : " · 数据位")));
    const metadata = entry("p","格点 (" + node.x + ", " + node.y + ")" + (check ?
      "　·　" + (check.weight === 2 ? "边界" : "内部") + "　·　权重 " + check.weight : ""),"sl-meta");
    inspector.replaceChildren(title,metadata);
    if (!check) {
      inspector.append(pills("关联校验（" + touched.length + "）",touched));
      const last = model.final_readout;
      inspector.append(entry("p","末态在 tick " + last.tick + " 沿 " + last.basis + " 基读出。","sl-note"));
      if (last.logical_support.includes(id)) {
        inspector.append(entry("p","此位参与逻辑读出。该代表算符为 " +
          last.logical_support.map(q => last.basis + q).join(" · ") + "。","sl-note"));
      }
      return;
    }
    inspector.append(entry("div",supportText(check),"sl-operator"));
    inspector.append(pills("支持的数据位",check.support));
    const timeSection = entry("div","","sl-details-part");
    const timeHead = entry("div","","sl-time-head");
    const select = entry("select","");
    select.setAttribute("aria-label","查看测量轮次");
    for (let index=0; index<model.rounds; index++) {
      const option=entry("option","第 " + (index+1) + " 轮");
      option.value=index; select.append(option);
    }
    select.value=round;
    const timeline = entry("ol","","sl-timeline");
    function times() {
      const schedule = check.rounds[round];
      const steps = schedule.interactions.map(s => [s.tick, "CZ · " + qName(s.qubit)]);
      for (const tick of schedule.hadamard_ticks ?? []) steps.push([tick, "H · " + qName(id)]);
      steps.sort((a,b)=>a[0]-b[0]);
      steps.push([schedule.measurement_tick, "测量 / 复位 " + qName(id)]);
      timeline.replaceChildren(...steps.map(([tick,description]) => {
        const li = entry("li","");
        li.append(entry("span","tick " + tick),entry("strong",description)); return li;
      }));
    }
    select.addEventListener("change",() => {round=Number(select.value);times();});
    timeHead.append(entry("h4","辅助位时序"),select);
    timeSection.append(timeHead,timeline);
    inspector.append(timeSection);
    times();
  }
  const getId = event => {
    const target = event.target.closest("[data-id]");
    return target ? Number(target.dataset.id) : null;
  };
  board.addEventListener("pointerover",event => {
    const node = event.target.closest(".sl-node");
    inspect(node ? Number(node.dataset.id) : pinned);
  });
  board.addEventListener("pointerleave",() => inspect(pinned));
  board.addEventListener("focusin",event => { const id=getId(event); if(id !== null) inspect(id); });
  board.addEventListener("focusout",event => { if (!board.contains(event.relatedTarget)) inspect(pinned); });
  board.addEventListener("click",event => { const id=getId(event); if(id !== null) choose(id); });
  board.addEventListener("keydown",event => {
    if (event.key === "Enter" || event.key === " ") {
      const id=getId(event); if(id !== null) {event.preventDefault();choose(id);}
    }
  });
  choose(pinned);
}

export function initLayout(container) {
  let key;
  let request;
  return {
    async update(config) {
      const nextKey = [config.distance,config.basis,config.rounds].join(":");
      if (key === nextKey) return;
      key = nextKey;
      request?.abort();
      const controller = new AbortController();
      request = controller;
      container.replaceChildren(entry("p","正在提取实际电路的稳定子…","sl-loading"));
      try {
        const response = await surfaceFetch("layout",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({config}),signal:controller.signal});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "无法读取码面");
        if (!controller.signal.aborted) draw(container,data);
      } catch(error) {
        if (controller.signal.aborted) return;
        key = null;
        const message = entry("p","码面加载失败 · " + error.message,"sl-loading");
        const retry = entry("button","重试","sl-chip");
        retry.type="button"; retry.addEventListener("click",() => this.update(config));
        message.append(" ",retry);
        container.replaceChildren(message);
      }
    }
  };
}
