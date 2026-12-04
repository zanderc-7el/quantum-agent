import { surfaceFetch } from "./api.js";
const cssUrl = new URL("./circuit.css", import.meta.url).href;
if (![...document.styleSheets].some(s => s.href === cssUrl)) {
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = cssUrl;
  document.head.append(link);
}

const roles = {gate:"门后噪声", idle:"普通等待", measurement_idle:"测量等待", reset:"复位错误", measure:"测量读出"};
const gates = {H:"Hadamard 门", CZ:"受控 Z 门", R:"Z 基复位", RX:"X 基复位", MR:"测量并复位", M:"Z 基测量", MX:"X 基测量", WAIT:"等待"};
const fmt = p => Number.isFinite(p) ? Number(p.toPrecision(7)).toString() : "—";
const clamp = (v,min,max) => Math.max(min, Math.min(max,v));
const basisOfReadout = {M:"Z", MX:"X"};
const basisOfPreparation = {R:"Z", RX:"X"};

function sameSite(svg, old) {
  if (!old) return null;
  const {kind,tick,qubits} = old.dataset;
  const previous = old.cvRow;
  const candidates = [...svg.querySelectorAll(`g[data-kind="${kind}"][data-tick="${tick}"][data-qubits="${qubits}"]`)]
    .filter(n => {
      const row = n.cvRow;
      if (kind === "noise") return row.role === previous.role && row.placement === previous.placement;
      return row.name === previous.name ||
        (basisOfPreparation[row.name] && basisOfPreparation[previous.name]) ||
        (basisOfReadout[row.name] && basisOfReadout[previous.name]);
    });
  return candidates.find(n => n.dataset.id === old.dataset.id) || (candidates.length === 1 ? candidates[0] : null);
}

export function initCircuit(container) {
  container.classList.add("cv");
  container.innerHTML = `<header class="cv-heading"><div><h2>完整电路</h2><p>沿比特线浏览每个时间片，点选门或噪声位置查看参数。</p></div><div class="cv-heading-actions"><span class="cv-summary"></span><button type="button" class="cv-expand" aria-expanded="false">展开画布</button></div></header>
    <div class="cv-body" hidden><div class="cv-toolbar">
      <div class="cv-memory" role="group" aria-label="当前电路的数据位制备与终测" hidden>
        <strong class="cv-basis"></strong><label>数据位<select class="cv-qubit" aria-label="定位数据位"></select></label><button type="button" class="cv-preparation"></button><button type="button" class="cv-readout"></button>
      </div>
      <div class="cv-paging"><label>浏览范围<select class="cv-window" aria-label="选择 tick 窗口"></select></label><button type="button" class="cv-prev" aria-label="上一窗口" title="上一窗口">‹</button><button type="button" class="cv-next" aria-label="下一窗口" title="下一窗口">›</button></div>
      <label>定位 tick<input class="cv-jump" type="number" min="0" step="1" value="0" aria-label="定位 tick"></label><button type="button" class="cv-go">跳转</button>
      <div class="cv-zoom"><button type="button" class="cv-minus" aria-label="缩小电路">−</button><output>100%</output><button type="button" class="cv-plus" aria-label="放大电路">+</button></div>
      <button type="button" class="cv-reset">重置视图</button>
    </div><div class="cv-scene">
      <div class="cv-scroll" role="region" tabindex="0" aria-label="可平移和缩放的完整电路。方向键平移，Home 和 End 跳到起点和终点，减号和加号缩放。"><div class="cv-paper"></div></div>
      <div class="cv-wires" aria-hidden="true"></div><div class="cv-tip" role="tooltip" hidden></div>
    </div>
    <div class="cv-caption"><span class="cv-visible"></span><span><i class="cv-op"></i>物理门 <i class="cv-ns"></i>噪声位置 <i class="cv-rec"></i>读出翻转</span><span>拖动平移 · Ctrl + 滚轮缩放 · 回车选点，[ ] 切换</span></div>
    <div class="cv-detail" aria-label="节点详情"></div></div>
    <div class="cv-status" role="status">等待实验配置。</div>`;
  const find = sel => container.querySelector(sel);
  const status = find(".cv-status"), body = find(".cv-body"), viewport = find(".cv-scroll");
  const paper = find(".cv-paper"), gutter = find(".cv-wires"), range = find(".cv-window");
  const jump = find(".cv-jump"), detail = find(".cv-detail");
  const tip = find(".cv-tip"), qubit = find(".cv-qubit"), expandButton = find(".cv-expand");
  let model = null, svg = null, zoom = 1, left = 0, right = 0, visible = [];
  let scrollLock = null;
  const appHeader = document.querySelector(".app-header");
  const background = new Map();
  function headerHeight() {
    container.style.setProperty("--cv-header-height", (appHeader?.getBoundingClientRect().height ?? 0) + "px");
  }
  let pinned = null, inspected = null, drag = null, suppressClick = false;
  let wanted = "", savedKey = "", inflight = null, config = null, generation = 0;
  let scrollFrame = 0, renderedConfig = null;
  const off = new AbortController();
  const listen = (on, event, fn, opts={}) => on.addEventListener(event,fn,{...opts,signal:off.signal});

  function clearStatus() {
    status.hidden = true;
    body.hidden = false;
    body.inert = false;
    container.classList.remove("cv-updating");
  }

  function markNode(node) {
    if (pinned) pinned.classList.remove("cv-pinned");
    pinned = node;
    if (pinned) pinned.classList.add("cv-pinned");
    inspect(node);
  }

  function inspect(node) {
    if (inspected === node && detail.childElementCount) return;
    inspected = node;
    detail.replaceChildren();
    if (!node) {
      const tip = document.createElement("span");
      tip.textContent = "将指针移到节点上可读详细信息，点击可固定选择。";
      detail.append(tip);
      return;
    }
    const row = node.cvRow;
    const isNoise = node.dataset.kind === "noise";
    const qubits = node.dataset.qubits.split(",").map(Number);
    const title = document.createElement("strong");
    title.textContent = isNoise ? roles[row.role] || row.role : gates[row.name] || row.name;
    const tag = document.createElement("code");
    tag.textContent = node.dataset.id;
    const head = document.createElement("div");
    head.className = "cv-detail-head";
    head.append(title,tag);
    detail.append(head);
    const facts = [["轮次", row.round], ["tick", node.dataset.tick], ["比特", qubits.map(n => "q" + n).join("、")]];
    if (isNoise) {
      facts.push(["角色",row.role], ["通道",row.placement === "record" ? "record_flip" : row.channel],
        ["参数",row.parameter || row.source_parameter], ["位置概率",fmt(row.p)]);
      if (Number.isFinite(row.reference_p) && row.reference_p !== row.p) facts.push(["参考概率",fmt(row.reference_p)]);
      if (row.pauli_probabilities) {
        const components = Object.entries(row.pauli_probabilities).filter(([,p]) => p > 0);
        facts.push(["成分",components.map(([a,p]) => a + "=" + fmt(p)).join(" · ")]);
      }
    } else {
      facts.push(["角色","物理操作"], ["指令", row.text]);
      for (const site of node.cvSites || []) {
        facts.push([roles[site.role] || site.role,`${site.source_parameter} · p=${fmt(site.p)}`]);
      }
    }
    const dl = document.createElement("dl");
    facts.forEach(([k,v]) => {
      const group = document.createElement("div"), key = document.createElement("dt"), value = document.createElement("dd");
      key.textContent = k; value.textContent = v; group.append(key,value); dl.append(group);
    });
    detail.append(dl);
    if (isNoise) {
      const button = document.createElement("button");
      button.type = "button"; button.textContent = "设置此处噪声";
      button.onclick = () => {
        markNode(node);
        const selected = {parameter:row.source_parameter, qubits, round:Number(row.round), tick:Number(node.dataset.tick),
          site_id:row.site_id, p:row.p};
        if (row.pauli_probabilities) selected.probabilities = row.pauli_probabilities;
        setExpanded(false);
        container.dispatchEvent(new CustomEvent("edit-noise-position",{bubbles:true,detail:selected}));
      };
      detail.append(button);
    }
  }

  function scrollInfo() {
    if (!model || !svg) return;
    const x = left + viewport.scrollLeft / zoom, end = x + viewport.clientWidth / zoom;
    const seen = visible.filter(t => t.x + t.width >= x && t.x <= end);
    find(".cv-visible").textContent = seen.length ? "当前 tick " + seen[0].tick + (seen.length > 1 ? " – " + seen.at(-1).tick : "") : "";
    for (const label of gutter.children) {
      const y = Number(label.dataset.y) * zoom - viewport.scrollTop;
      label.style.top = y + "px";
      label.hidden = y < -12 || y > viewport.clientHeight + 12;
    }
    gutter.style.height = viewport.clientHeight + "px";
  }

  function resize() {
    if (!svg) return;
    svg.setAttribute("viewBox", `${left} 0 ${right-left} ${model.height}`);
    svg.style.width = (right-left)*zoom + "px";
    svg.style.height = model.height*zoom + "px";
    paper.style.width = svg.style.width;
    paper.style.height = svg.style.height;
    find(".cv-zoom output").textContent = Math.round(zoom*100) + "%";
    find(".cv-minus").disabled = zoom <= .35;
    find(".cv-plus").disabled = zoom >= 2.5;
    scrollInfo();
  }

  function setZoom(value, centerX=viewport.clientWidth/2, centerY=viewport.clientHeight/2) {
    const old = zoom;
    zoom = clamp(Math.round(value*100)/100,.35,2.5);
    const x = (viewport.scrollLeft + centerX) / old, y = (viewport.scrollTop + centerY)/old;
    resize();
    viewport.scrollLeft = x*zoom-centerX; viewport.scrollTop = y*zoom-centerY;
    scrollInfo();
  }

  function windowChanged(resetPosition=true) {
    find(".cv-prev").disabled = range.selectedIndex <= 0;
    find(".cv-next").disabled = range.selectedIndex >= range.options.length-1;
    const bounds = range.value === "all" ? null : range.value.split("-").map(Number);
    visible = model.ticks.filter(t => !bounds || (t.tick >= bounds[0] && t.tick <= bounds[1]));
    left = bounds ? Math.max(0,visible[0].x-4) : 0;
    right = bounds ? visible.at(-1).x + visible.at(-1).width + 4 : model.width;
    if (pinned && !visible.some(t => t.tick === Number(pinned.dataset.tick))) markNode(null);
    resize();
    if (resetPosition) { viewport.scrollLeft = 0; viewport.scrollTop = 0; }
    scrollInfo();
  }

  function locate() {
    const at = Number(jump.value);
    if (!jump.value || !Number.isInteger(at) || !model.ticks.some(t=>t.tick===at)) {
      jump.setCustomValidity("请输入电路范围内的整数 tick。"); jump.reportValidity(); return;
    }
    jump.setCustomValidity("");
    const expanded = !visible.some(t=>t.tick===at);
    if (expanded && model.page) {
      update(config, false, {tick:at, action:"locate"});
      return;
    }
    if (expanded) { range.value = "all"; windowChanged(false); }
    const band = model.ticks.find(t=>t.tick===at);
    const target = Math.max(0,(band.x-left)*zoom-35);
    const move = () => {
      viewport.scrollLeft = target;
      scrollInfo();
    };
    move();
    // Chromium may clamp the first programmatic scroll to the preceding SVG
    // window while updating its scroll layer. Reposition after the new layout.
    if (expanded) requestAnimationFrame(() => requestAnimationFrame(() => {
      if (range.value === "all" && Number(jump.value) === at) move();
    }));
  }

  function visitEndpoint(node) {
    if (!node || body.inert) return;
    const tick = Number(node.dataset.tick);
    jump.value = tick;
    jump.setCustomValidity("");
    const expand = !visible.some(t => t.tick === tick);
    if (expand) {
      const section = [...range.options].find(o => {
        if (o.value === "all") return false;
        const [a,b] = o.value.split("-").map(Number);
        return a <= tick && tick <= b;
      });
      range.value = section?.value || "all";
      windowChanged(false);
    }
    tip.hidden = true;
    markNode(node);
    node.focus({preventScroll:true});
    const center = () => {
      if (pinned !== node || Number(jump.value) !== tick || !paper.contains(node)) return;
      // Center the actual gate glyph in the scrollport, excluding its sticky wire labels.
      const box = viewport.getBoundingClientRect(), gate = node.querySelector("rect").getBoundingClientRect();
      const wireWidth = gutter.offsetWidth;
      viewport.scrollBy(gate.left + gate.width/2 - box.left - (viewport.clientWidth + wireWidth)/2,
        gate.top + gate.height/2 - box.top - viewport.clientHeight/2);
      scrollInfo();
    };
    center();
    if (expand) requestAnimationFrame(() => requestAnimationFrame(center));
  }

  function updateEndpointLabels() {
    for (const [key,label] of [["preparation","制备"],["readout","终测"]]) {
      const button = find(".cv-"+key), point = model.memory[key];
      button.textContent = label + " " + point.name;
      button.title = `定位数据位 q${qubit.value} · tick ${point.tick} · ${point.name}`;
      button.setAttribute("aria-label",button.textContent + "，" + button.title);
    }
  }

  function selectEndpoint(key) {
    const point = model.memory[key];
    if (model.page && (point.tick < model.page[0] || point.tick > model.page[1])) {
      update(config, false, {tick:point.tick, action:key});
      return;
    }
    const gates = svg.querySelectorAll(`g[data-kind="operation"][data-tick="${point.tick}"][data-qubits="${qubit.value}"]`);
    visitEndpoint([...gates].find(n=>n.cvRow.name===point.name));
  }

  function finishNavigation(intent) {
    if (!intent) return;
    jump.value = intent.tick;
    if (intent.action === "readout" || intent.action === "preparation") {
      selectEndpoint(intent.action);
    } else if (intent.action === "locate") {
      locate();
    } else if (intent.action === "reset") {
      zoom=1; markNode(null); windowChanged();
    }
  }

  function show(data, intent, sameGeometry) {
    let previous;
    if (model && svg && sameGeometry) {
      const x = left + viewport.scrollLeft / zoom;
      const anch = visible.find(t => t.x + t.width > x) || visible.at(-1);
      previous = {window:range.value, tick:anch.tick, fraction:(x - anch.x)/anch.width,
        top:viewport.scrollTop, jump:jump.value, pinned, inspected, zoom};
    }
    model = data;
    svg = new DOMParser().parseFromString(data.svg,"image/svg+xml").documentElement;
    if (svg.localName !== "svg") throw Error("电路图内容无效。");
    const operations=new Map(), byOperation=new Map();
    for (const node of svg.querySelectorAll("g[data-id]")) {
      const title = node.querySelector("title");
      node.cvRow = JSON.parse(title.textContent);
      if (node.dataset.kind === "operation") operations.set(node.dataset.id,node);
      else {
        const id=node.cvRow.operation_id;
        if (!byOperation.has(id)) byOperation.set(id,[]);
        byOperation.get(id).push(node.cvRow);
      }
      title.textContent = node.dataset.id;
      node.setAttribute("role","button");
      node.setAttribute("tabindex","-1");
      node.setAttribute("aria-label",`${node.dataset.id}，tick ${node.dataset.tick}，q${node.dataset.qubits}`);
    }
    for (const [id,op] of operations) op.cvSites=byOperation.get(id) || [];
    const previousQubit = Number(qubit.value);
    qubit.replaceChildren(...data.memory.data_qubits.map(q=>new Option("q" + q, q)));
    if (previous && data.memory.data_qubits.includes(previousQubit)) qubit.value=previousQubit;
    find(".cv-memory").hidden = false;
    find(".cv-basis").textContent = data.memory.basis + " 基存储";
    updateEndpointLabels();
    paper.replaceChildren(svg);
    const labelNodes = [...svg.querySelectorAll('g[data-panel] > text[x="10"]')];
    gutter.replaceChildren(...labelNodes.map(t => {
      const tag = document.createElement("span");
      tag.dataset.y = Number(t.getAttribute("y")) + 3;
      tag.textContent = t.textContent;
      t.setAttribute("visibility", "hidden");
      return tag;
    }));
    range.replaceChildren();
    if (!data.page) range.add(new Option("全电路 · 连续浏览","all"));
    for (let i=0; i<data.ticks.length; i+=3) {
      const a = data.ticks[i].tick, b = data.ticks[Math.min(i+2,data.ticks.length-1)].tick;
      range.add(new Option(a === b ? "tick " + a : `tick ${a} – ${b}`, a + "-" + b));
    }
    jump.min=data.ticks[0].tick; jump.max=data.ticks.at(-1).tick;
    jump.value=previous ? clamp(Number(previous.jump), Number(jump.min), Number(jump.max)) : jump.min;
    zoom=previous?.zoom ?? 1; pinned=null; inspected=undefined;
    find(".cv-summary").textContent = `${data.ticks.length} 个时间片　·　${data.operations} 个物理操作　·　${data.sites} 个噪声位置`;
    container.classList.add("cv-rendered");
    clearStatus();
    if (data.page) range.value=data.page.join("-");
    else if (previous && [...range.options].some(o => o.value === previous.window)) range.value=previous.window;
    windowChanged(!previous);
    if (previous && visible.some(t=>t.tick===previous.tick) && !intent) {
      const anchor=visible.find(t => t.tick === previous.tick);
      const x=(anchor.x + previous.fraction*anchor.width-left)*zoom;
      viewport.scrollTo(Math.max(0,x),previous.top);
      const selected = sameSite(svg, previous.pinned);
      const preview = sameSite(svg, previous.inspected);
      if (selected) markNode(selected);
      else inspect(preview || null);
      scrollInfo();
    } else {
      viewport.scrollTo(0,previous?.top || 0);
      inspect(null);
    }
    finishNavigation(intent);
  }

  function suspend() {
    generation++;
    wanted = "";
    inflight = null;
    body.inert = true;
    tip.hidden = true;
    status.hidden = true;
    container.classList.toggle("cv-updating", Boolean(svg));
  }

  function update(nextConfig, force=false, intent=null) {
    if (inflight && !intent && !force && JSON.stringify(nextConfig)===JSON.stringify(config)) return inflight;
    const sameGeometry = renderedConfig && renderedConfig.distance === nextConfig.distance && renderedConfig.rounds === nextConfig.rounds;
    const requested = intent?.tick ?? (sameGeometry ? model?.page?.[0] : 0) ?? 0;
    const bodyData = {config:nextConfig};
    if (Number(nextConfig.distance)>3) bodyData.tick=Math.floor(requested/3)*3;
    const key=JSON.stringify(bodyData);
    config=nextConfig;
    if (wanted === key && inflight && !intent) return inflight;
    if (!force && savedKey === key && !body.hidden) {
      generation++; inflight=null; wanted=key; clearStatus(); finishNavigation(intent); return Promise.resolve();
    }
    wanted=key; const id=++generation;
    if (svg) {
      body.inert=true;
      tip.hidden=true;
      container.classList.add("cv-updating");
    } else body.hidden=true;
    status.hidden=false;
    status.textContent=svg ? "正在更新 · 显示上次电路" : "正在编译电路及位置概率…";
    inflight=(async()=>{
      try {
        // Invalidate the old response immediately; debounce only the network work.
        if (!force && !intent) await new Promise(resolve => setTimeout(resolve, 250));
        let response;
        for (let retry=0;retry<4;retry++) {
          if (id!==generation) return;
          response=await surfaceFetch("circuit",{method:"POST",headers:{"Content-Type":"application/json"},body:key,signal:off.signal});
          if (response.status!==429 || retry===3) break;
          await new Promise(resolve=>setTimeout(resolve,350*(retry+1)));
        }
        const data=await response.json();
        if (id!==generation) return;
        if (!response.ok) throw Error(data.error || "电路载入失败。");
        show(data,intent,sameGeometry); savedKey=key; renderedConfig=nextConfig;
      } catch(e) {
        if (id!==generation || off.signal.aborted) return;
        body.hidden=!svg; status.hidden=false; status.replaceChildren(document.createTextNode(e.message + "　"));
        const retry=document.createElement("button"); retry.type="button"; retry.textContent="重新加载"; retry.onclick=()=>update(config,true,intent);
        status.append(retry);
      } finally { if(id===generation) inflight=null; }
    })();
    return inflight;
  }

  function chooseWindow() {
    if (model.page) {
      const tick = Number(range.value.split("-")[0]);
      update(config,false,{tick,action:"window"});
    } else windowChanged();
  }
  listen(range,"change",chooseWindow);
  for (const [selector,direction] of [[".cv-prev",-1],[".cv-next",1]]) {
    listen(find(selector),"click",()=>{range.selectedIndex+=direction; chooseWindow();});
  }
  listen(qubit,"change",()=>{
    updateEndpointLabels();
    const wire = [...gutter.children].find(label=>label.textContent==="q"+qubit.value);
    if (wire) viewport.scrollTop=Number(wire.dataset.y)*zoom-viewport.clientHeight/2;
    if (pinned && pinned.dataset.kind==="operation") {
      const key=["preparation","readout"].find(k=>model.memory[k].tick===Number(pinned.dataset.tick)
        && model.memory[k].name===pinned.cvRow.name);
      if (key) selectEndpoint(key);
    }
  });
  listen(find(".cv-preparation"),"click",()=>selectEndpoint("preparation"));
  listen(find(".cv-readout"),"click",()=>selectEndpoint("readout"));
  function setExpanded(value, focus=true) {
    if (value === (scrollLock !== null)) return;
    const x=viewport.scrollLeft, y=viewport.scrollTop, originalSvg=svg;
    if (value) {
      headerHeight();
      for (const sibling of container.parentElement.children) {
        if (sibling === container) continue;
        background.set(sibling,sibling.inert);
        sibling.inert=true;
      }
      scrollLock=document.body.style.overflow;
      document.body.style.overflow="hidden";
    } else {
      for (const [sibling,wasInert] of background) sibling.inert=wasInert;
      background.clear();
      document.body.style.overflow=scrollLock;
      scrollLock=null;
    }
    container.classList.toggle("cv-expanded",value);
    expandButton.setAttribute("aria-expanded",String(value));
    expandButton.textContent=value?"还原画布":"展开画布";
    if (focus) expandButton.focus({preventScroll:true});
    // Chromium recreates the scroll layer when toggling fixed positioning.
    // Restore its offsets after layout settles, if the user is still on this page.
    const restore=()=>{
      if (svg===originalSvg && container.isConnected && !container.closest("[hidden]") &&
          container.classList.contains("cv-expanded")===value) viewport.scrollTo(x,y);
      scrollInfo();
    };
    restore();
    requestAnimationFrame(()=>requestAnimationFrame(restore));
  }
  listen(expandButton,"click",()=>setExpanded(scrollLock===null));
  listen(window,"hashchange",()=>{
    if (location.hash!=="#workbench") setExpanded(false,false);
  });
  listen(document,"keydown",e=>{
    if (e.key==="Escape" && scrollLock!==null) {
      e.preventDefault(); setExpanded(false);
    }
  });
  listen(find(".cv-go"),"click",locate);
  listen(jump,"input",()=>jump.setCustomValidity(""));
  listen(jump,"keydown",e=>{if(e.key==="Enter"){e.preventDefault();locate();}});
  listen(find(".cv-plus"),"click",()=>setZoom(zoom+.15));
  listen(find(".cv-minus"),"click",()=>setZoom(zoom-.15));
  listen(find(".cv-reset"),"click",()=>{
    if (model.page) { update(config,false,{tick:0,action:"reset"}); return; }
    range.value="all";jump.value=jump.min;zoom=1;markNode(null);windowChanged();
  });
  listen(viewport,"wheel",e=>{
    if (!e.ctrlKey || !svg) return;
    e.preventDefault();
    const box=viewport.getBoundingClientRect();
    setZoom(zoom*Math.exp(-clamp(e.deltaY,-100,100)*.006),e.clientX-box.left,e.clientY-box.top);
  },{passive:false});
  listen(viewport,"scroll",()=>{if(!scrollFrame) scrollFrame=requestAnimationFrame(()=>{scrollFrame=0;scrollInfo();});});
  const observer=new ResizeObserver(scrollInfo); observer.observe(viewport);
  const headerObserver=new ResizeObserver(headerHeight);
  if (appHeader) headerObserver.observe(appHeader);

  function nodeAt(target) { return target?.closest?.("g[data-id]"); }
  listen(viewport,"pointermove",e=>{
    const n=nodeAt(e.target);
    if (!n || drag || e.pointerType==="touch") {tip.hidden=true;return;}
    const row=n.cvRow, data=n.dataset;
    const kind=data.kind==="noise"?roles[row.role]:gates[row.name] || row.name;
    const params=data.kind==="noise"?` · ${row.parameter || row.source_parameter} · p=${fmt(row.p)}`:
      (n.cvSites || []).map(site=>` · ${site.source_parameter}=${fmt(site.p)}`).join("");
    tip.textContent=`${kind}　R${row.round} · tick ${data.tick} · q[${data.qubits}]${params}\n${data.id}`;
    tip.hidden=false;
    const box=viewport.getBoundingClientRect();
    tip.style.left=clamp(e.clientX-box.left+14,5,box.width-tip.offsetWidth-8)+"px";
    tip.style.top=clamp(e.clientY-box.top+16,4,box.height-tip.offsetHeight-7)+"px";
  });
  listen(viewport,"pointerover",e=>{const n=nodeAt(e.target);if(n && !drag && e.pointerType!=="touch") inspect(n);});
  listen(viewport,"pointerleave",e=>{tip.hidden=true;if(pinned && !detail.contains(e.relatedTarget)) inspect(pinned);});
  listen(viewport,"focusin",e=>{const n=nodeAt(e.target); if(n)inspect(n);});
  listen(viewport,"click",e=>{if(!suppressClick){const n=nodeAt(e.target);if(n)markNode(n);} suppressClick=false;});
  listen(viewport,"pointerdown",e=>{
    suppressClick=false;
    if(e.pointerType!=="mouse" || e.button!==0)return;
    drag={id:e.pointerId,x:e.clientX,y:e.clientY,startX:viewport.scrollLeft,startY:viewport.scrollTop,moved:false};
  });
  listen(window,"pointermove",e=>{
    if(!drag || e.pointerId!==drag.id)return;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(!drag.moved && Math.abs(dx)+Math.abs(dy)<5)return;
    drag.moved=true; viewport.classList.add("cv-panning");
    if(!viewport.hasPointerCapture(e.pointerId))viewport.setPointerCapture(e.pointerId);
    viewport.scrollLeft=drag.startX-dx; viewport.scrollTop=drag.startY-dy;
  });
  function release(e) {
    if(!drag || e.pointerId!==drag.id)return;
    suppressClick=drag.moved;drag=null;viewport.classList.remove("cv-panning");
    if(viewport.hasPointerCapture(e.pointerId))viewport.releasePointerCapture(e.pointerId);
  }
  listen(window,"pointerup",release);listen(window,"pointercancel",release);
  listen(viewport,"keydown",e=>{
    if(!svg)return;
    const n=nodeAt(e.target), step=e.shiftKey?Math.max(180,viewport.clientWidth*.8):88;
    if(e.key==="ArrowRight")viewport.scrollLeft+=step;
    else if(e.key==="ArrowLeft")viewport.scrollLeft-=step;
    else if(e.key==="ArrowDown")viewport.scrollTop+=step;
    else if(e.key==="ArrowUp")viewport.scrollTop-=step;
    else if(e.key==="End" || e.key==="Home"){
      if (model.page) {jump.value=e.key==="End"?jump.max:jump.min; locate();}
      else viewport.scrollLeft=e.key==="End"?viewport.scrollWidth:0;
    }
    else if(e.key==="+" || e.key==="=")setZoom(zoom+.15);
    else if(e.key==="-")setZoom(zoom-.15);
    else if(e.key==="Escape")markNode(null);
    else if((e.key===" " || e.key==="Enter") && n)markNode(n);
    else if(e.key==="]" || e.key==="[" || (e.key==="Enter" && !n)) {
      const nodes=[...svg.querySelectorAll("g[data-id]")].filter(x=>visible.some(t=>t.tick===Number(x.dataset.tick)));
      const here=nodes.indexOf(n);
      const next=here<0?nodes.find(x=>Number(x.dataset.x)>=left+viewport.scrollLeft/zoom):nodes[clamp(here+(e.key==="["?-1:1),0,nodes.length-1)];
      if(next){next.focus({preventScroll:true});next.scrollIntoView({block:"nearest",inline:"nearest"}); inspect(next);}
    } else return;
    e.preventDefault();
  });
  return {update,suspend,destroy(){setExpanded(false);generation++;off.abort();observer.disconnect();headerObserver.disconnect();cancelAnimationFrame(scrollFrame);container.replaceChildren();}};
}
