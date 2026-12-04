import { surfaceFetch } from "./api.js";
const groupNames = {
  p_1q: "H 门后噪声", p_2q: "CZ 门后噪声", p_idle: "普通空闲",
  p_measure_idle: "测量窗口空闲", p_measure: "读出记录翻转", p_reset: "初始化与复位"
};
const pauliGroups = Object.keys(groupNames).filter(k => k !== "p_measure");
const axes = ["I", "X", "Y", "Z"];
const words = key => key === "p_2q" ? axes.flatMap(a => axes.map(b => a+b)) : axes;
const pretty = n => Number.isFinite(n) ? String(Number((n*100).toPrecision(14))) : "—";
const clone = v => structuredClone(v);
const editorStyle = new URL("./pauli-editor.css",import.meta.url).href;
if (![...document.styleSheets].some(sheet => sheet.href === editorStyle)) {
  const link = document.createElement("link");
  link.rel = "stylesheet"; link.href = editorStyle; document.head.append(link);
}
function nonIdentity(key, probabilities) {
  return Object.fromEntries(words(key).slice(1).map(w => [w, probabilities[w] ?? 0]));
}
function distribution(key, probability, axis) {
  const outcomes = words(key).slice(1);
  return Object.fromEntries(outcomes.map(w => [w, axis ? (w===axis ? probability : 0) : probability/outcomes.length]));
}
function names(select, items) { select.replaceChildren(...items.map(([value,label]) => new Option(label,value))); }
function total(values) {
  // Python validates with math.fsum. Avoid losing small terms beside a large one.
  let sum=0, correction=0;
  for (const [key,n] of Object.entries(values)) {
    if (key === "I" || key === "II") continue;
    const next=sum+n;
    correction+=Math.abs(sum)>=Math.abs(n) ? (sum-next)+n : (n-next)+sum;
    sum=next;
  }
  return sum+correction;
}

function inherited(key, cfg) {
  const p=cfg.noise[key], timing=cfg.timing;
  if (key==="p_reset") {
    // After an X/Z eigenstate preparation, Y reverses either eigenvalue.
    // In a Z memory with only Z resets the engine uses X directly.
    return distribution(key,p,cfg.basis === "X" ? "Y" : "X");
  }
  if (timing?.model==="pauli_twirl" && (key==="p_idle" || key==="p_measure_idle")) {
    const ns=key==="p_idle" ? timing.one_qubit_ns : timing.measurement_ns;
    if (![ns,timing.t1_us,timing.t2_us].every(n=>Number.isFinite(n) && n>0) || timing.t2_us>2*timing.t1_us)
      return distribution(key,NaN);
    const a=ns/timing.t1_us/1000, b=ns/timing.t2_us/1000;
    const xy=-Math.expm1(-a)/4;
    const z=(Math.expm1(-b)**2 + Math.exp(-a)*-Math.expm1(-Math.max(0,2*b-a)))/4;
    return {X:xy,Y:xy,Z:z};
  }
  return distribution(key,p);
}
function overlaps(a,b) {
  return a.parameter===b.parameter && a.qubits.join()===b.qubits.join() &&
    ["round","tick"].every(k => a[k]===undefined || b[k]===undefined || a[k]===b[k]);
}
function place(rule) {
  return rule.qubits.map(q=>"q"+q).join("、")+" · "+(rule.round===undefined?"所有轮次":rule.round===0?"初始化":"第 "+rule.round+" 轮")+
    (rule.tick===undefined?"":" · tick "+rule.tick);
}
function matrix(host,key,values,onInput) {
  host.replaceChildren();
  const grid=document.createElement("div");
  grid.className="hw-matrix "+(key==="p_2q"?"two":"one");
  const current=nonIdentity(key,values), identity=document.createElement("output");
  identity.dataset.identity=words(key)[0];
  for(const [index,w] of words(key).entries()) {
    const cell=document.createElement("label");
    const name=document.createElement("span"); name.textContent=w;cell.append(name);
    if(!index)cell.append(identity);
    else {
      const input=document.createElement("input");input.type="number";input.min=0;input.max=100;input.step="any";
      input.dataset.pauli=w;
      input.value=Number.isFinite(current[w]) ? pretty(current[w]) : "";
      input.setAttribute("aria-label",groupNames[key]+" · "+w+" 概率 (%)");
      input.addEventListener("input",event=>{
        event.stopPropagation();
        current[w]=input.value==="" && !input.validity.badInput ? 0 : input.valueAsNumber/100;
        refresh();
        onInput({...current});
      });
      cell.append(input);
    }
    grid.append(cell);
  }
  host.append(grid);
  function refresh(){
    const valid=validDistribution(current);
    identity.textContent=valid ? pretty(1-total(current))+"%" : "—";
    grid.classList.toggle("invalid",!valid);
  }
  refresh();
}
function validDistribution(v){return Object.values(v).every(x=>Number.isFinite(x)&&x>=0&&x<=1)&&total(v)<=1;}

export function initHardware(root, getBasic, changed) {
  root.innerHTML='<div class="control-heading"><h2>位置覆盖规则</h2><span class="pe-count" data-count>0</span></div><div class="hw-body" data-panel="overrides"><p class="hw-help">按比特或有序 CZ 门对设置例外，可限定轮次与 tick。切换码距时分别保留本页已保存的规则。</p><div class="hw-tools"><button type="button" data-add>新增位置覆盖</button><button type="button" data-reference>加入 d = 3 参考案例</button></div><div class="hw-rules"></div><div class="hw-draft" hidden></div><p data-rule-state role="status" class="hw-status"></p></div>';
  const scope=document.createElement("details");
  scope.className="hw-scope";
  scope.innerHTML="<summary>位置规则如何生效</summary><p>命中位置采用覆盖值，其他位置采用该类的全局设置。总概率覆盖保留原有非恒等分量比例，Pauli 分量覆盖替换整个通道。双比特分量依照电路指令中的比特顺序。读出位置采用经典记录翻转概率。</p>";
  root.append(scope);
  const q=s=>root.querySelector(s);
  let channels={}, inactive={}, overrides=[], catalog=[],catalogKey="", nextToken=0, draftIndex=-1,pending=false;
  const draftBox=q(".hw-draft");
  const editors = new Map();

  function channelEditor(key, host) {
    const two = key === "p_2q";
    host.classList.add("pe-editor");
    host.innerHTML = `<div class="pe-heading"><span class="pe-title">${two?"双比特 Pauli 分量 · 15 项":"单比特 Pauli 分量 · X / Y / Z"}</span>
      <div class="pe-mode" role="group" aria-label="${groupNames[key]}的概率来源">
        <button type="button" data-mode="base">基础模型</button><button type="button" data-mode="custom">自定义分量</button>
      </div></div>
      <p class="pe-info" data-total aria-live="polite"></p>
      <div class="pe-fields" hidden>
        <p class="pe-info">${two?"以有序门对 (a, b) 读取。IX 表示 b 上的 X，XI 表示 a 上的 X，ZZ 表示两位同时发生 Z。":key==="p_idle"?"每个普通空闲位置应用同一张概率表，覆盖按时长换算的基础概率。":key==="p_reset"?"每次 R、RX 或 MR 完成复位后，按同一张表抽取一个 Pauli 操作。":"X、Y、Z 是该位置每次出现时互斥的错误结果。"} 各项填绝对概率（%），${two?"II":"I"} 自动补足。</p>
        <div data-matrix></div>
        <div class="pe-presets"><label>按当前总量分配<select aria-label="${groupNames[key]}的分配方式" data-preset></select></label>
        <button type="button" data-apply>应用分配</button><button type="button" data-undo hidden>撤销分配</button></div>
      </div>`;
    const part = sel => host.querySelector(sel);
    const base=part('[data-mode="base"]'), custom=part('[data-mode="custom"]');
    const panel=part(".pe-fields"), status=part("[data-total]"), undo=part("[data-undo]");
    const preset=part("[data-preset]"), apply=part("[data-apply]");
    const patterns = two ? ["ZZ","XX","IX","XI"] : ["X","Y","Z"];
    names(preset,[["","选择分布"],["uniform","非恒等分量均分"],...patterns.map(a=>[a,"全部分给 "+a])]);
    let undoValues;
    function resetUndo() {
      undoValues=null; undo.hidden=true; preset.value="";
    }
    function refresh() {
      const cfg = getBasic(), customValues = channels[key], enabled = !!customValues;
      base.setAttribute("aria-pressed",String(!enabled));
      custom.setAttribute("aria-pressed",String(enabled));
      panel.hidden = !enabled;
      const values = customValues || inherited(key,cfg);
      const valid = validDistribution(values);
      status.classList.toggle("pe-error",!valid);
      apply.disabled = !valid || !preset.value;
      if (!valid) {
        status.textContent=enabled ? "各分量须在 0–100% 内，非恒等分量合计不得超过 100%。" : "请补全本组的基础参数。";
      } else if (enabled) {
        status.textContent="自定义 · 非恒等总概率 "+pretty(total(values))+"%";
      } else {
        const p=" · "+pretty(total(values))+"%";
        if (key==="p_reset") {
          status.textContent="反向本征态制备"+p+"。R / MR 后沿 X 翻转，RX 后沿 Z 翻转。";
        } else if (key==="p_idle" && cfg.timing) {
          status.textContent="参考 H 时长 "+cfg.timing.one_qubit_ns+" ns"+p+"，实际按各空闲区间时长换算。";
        } else if (key==="p_measure_idle" && cfg.timing) {
          status.textContent="测量窗口 "+cfg.timing.measurement_ns+" ns"+p+"，沿用时长模型。";
        } else {
          status.textContent=(two?"15 项非恒等分量均分（含 IX、XI、ZZ）":"X、Y、Z 均分")+p+" 总概率";
        }
      }
    }
    function render() {
      const area=part("[data-matrix]");
      if (channels[key]) {
        matrix(area,key,channels[key],v=>{
          channels[key]=v;
          resetUndo();
          refresh();
          changed();
        });
      } else area.replaceChildren();
      refresh();
    }
    custom.onclick=()=>{
      if (channels[key]) return;
      channels[key] = inactive[key] || inherited(key,getBasic());
      delete inactive[key];resetUndo();render();changed();
    };
    base.onclick=()=>{
      if (!channels[key]) return;
      inactive[key]=channels[key];delete channels[key];resetUndo();render();changed();
    };
    preset.onchange=()=>{apply.disabled=!preset.value || !validDistribution(channels[key]);};
    apply.onclick=()=>{
      if (!preset.value || !validDistribution(channels[key])) return;
      undoValues=clone(channels[key]);
      channels[key]=distribution(key,total(undoValues),preset.value==="uniform"?undefined:preset.value);
      preset.value="";undo.hidden=false;render();changed();
    };
    undo.onclick=()=>{
      if (!undoValues) return;
      channels[key]=undoValues;resetUndo();render();changed();
    };
    // This host lives inside the main form. Only a committed model change should
    // dispatch the outer changed callback (choosing a preset is just a preview).
    host.addEventListener("input", e=>e.stopPropagation());
    return {refresh, render, resetUndo, focus() {
      panel.hidden=false; host.scrollIntoView({block:"center"});
      (panel.querySelector("input:invalid") || panel.querySelector("input"))?.focus({preventScroll:true});
    }};
  }
  for (const key of pauliGroups) {
    const host=document.querySelector(`[data-channel-editor="${key}"]`);
    if (host) editors.set(key,channelEditor(key,host));
  }
  let activeDistance = 3;
  const rulesByDistance = new Map();
  function closeDraft(){draftBox.hidden=true;pending=false;draftIndex=-1;nextToken++;}
  function rules(){
    q("[data-count]").textContent=overrides.length;
    const list=q(".hw-rules");list.replaceChildren();
    if(!overrides.length){const p=document.createElement("p");p.className="hw-help";p.textContent="当前所有位置继承全局设置。";list.append(p);}
    overrides.forEach((r,i)=>{
      const row=document.createElement("div");row.className="hw-rule";
      const info=document.createElement("div"),n=document.createElement("strong"),sub=document.createElement("small");
      n.textContent=groupNames[r.parameter]+" · "+pretty(r.p??total(r.probabilities))+"%";sub.textContent=place(r);info.append(n,sub);
      const edit=document.createElement("button");edit.type="button";edit.textContent="编辑";edit.onclick=()=>openDraft(r,i);
      const remove=document.createElement("button");remove.type="button";remove.textContent="移除";remove.onclick=()=>{overrides.splice(i,1);closeDraft();rules();changed();};
      row.append(info,edit,remove);list.append(row);
    });
  }
  async function positions(){
    const base=getBasic(), key=[base.distance,base.basis,base.rounds].join(":");
    if(catalogKey!==key){
      const response=await surfaceFetch("noise-positions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({config:{distance:base.distance,basis:base.basis,rounds:base.rounds}})});
      const data=await response.json();if(!response.ok)throw Error(data.error);
      catalog=data;catalogKey=key;
    }
    return catalog;
  }
  async function openDraft(initial={},index=-1){
    closeDraft();const ticket=nextToken;
    draftBox.hidden=false;draftBox.textContent="正在读取当前电路位置…";
    let rows;
    try{rows=await positions();}catch(e){if(ticket===nextToken)draftBox.textContent=e.message;return;}
    if(ticket!==nextToken)return;
    draftIndex=index;pending=false;
    draftBox.innerHTML='<div class="hw-draft-heading"><strong>位置规则</strong></div><div class="hw-fields"><label>噪声来源<select data-f="parameter"></select></label><label>作用比特（电路顺序）<select data-f="qubits"></select></label><label>轮次<select data-f="round"></select></label><label>tick<select data-f="tick"></select></label><label>覆盖方式<select data-f="mode"><option value="p">总错误概率</option><option value="probabilities">Pauli 分量</option></select></label><label data-single>总错误概率 (%)<input data-f="p" type="number" step="any" min="0" max="100"></label></div><div data-rule-matrix></div><div class="hw-tools"><button type="button" data-save>保存位置规则</button><button type="button" data-cancel>取消</button></div><p data-edit-note class="hw-help">保存规则后运行仿真，统计结果才会更新。</p>';
    const f=k=>draftBox.querySelector('[data-f="'+k+'"]');
    names(f("parameter"),Object.keys(groupNames).map(k=>[k,groupNames[k]]));
    f("parameter").value=initial.parameter||"p_2q";
    let vals={};
    function defaultValues(k){return channels[k]?clone(channels[k]):inherited(k,getBasic());}
    function fillTicks(value){
      const list=rows.filter(r=>r.parameter===f("parameter").value&&r.qubits.join()===f("qubits").value&&(f("round").value===""||r.round===Number(f("round").value)));
      names(f("tick"),[["","全部 tick"],...[...new Set(list.map(r=>r.tick))].sort((a,b)=>a-b).map(t=>[t,"tick "+t])]);
      if(value!==undefined)f("tick").value=String(value);
    }
    function fillRounds(rr,tt){
      const list=rows.filter(r=>r.parameter===f("parameter").value&&r.qubits.join()===f("qubits").value);
      names(f("round"),[["","所有轮次"],...[...new Set(list.map(r=>r.round))].sort((a,b)=>a-b).map(n=>[n,n===0?"初始化":"第 "+n+" 轮"])]);
      if(rr!==undefined)f("round").value=String(rr);fillTicks(tt);
    }
    function fillQ(ids,rr,tt){
      const pair=[...new Set(rows.filter(r=>r.parameter===f("parameter").value).map(r=>r.qubits.join()))];
      names(f("qubits"),pair.map(s=>[s,s.split(",").map(q=>"q"+q).join("、")]));
      if(ids)f("qubits").value=ids.join();fillRounds(rr,tt);
    }
    function fills(input){
      const k=f("parameter").value,allow=k!=="p_measure";f("mode").options[1].disabled=!allow;
      f("mode").value=allow&&input?.probabilities?"probabilities":"p";
      vals=input?.probabilities?nonIdentity(k,input.probabilities):defaultValues(k);
      f("p").value=pretty(input?.p??total(vals));showMode();
    }
    function showMode(){
      const useMatrix=f("mode").value==="probabilities", host=draftBox.querySelector("[data-rule-matrix]");
      draftBox.querySelector("[data-single]").hidden=useMatrix;host.replaceChildren();
      if(useMatrix)matrix(host,f("parameter").value,vals,v=>{vals=v;markPending();});
    }
    function markPending(){pending=true;q("[data-rule-state]").textContent="位置规则正在编辑，保存后生效。";changed();}
    function getRule(){
      const parameter=f("parameter").value,qubits=f("qubits").value.split(",").map(Number);
      const r={parameter,qubits};
      for(const k of ["round","tick"])if(f(k).value!=="")r[k]=Number(f(k).value);
      if(f("mode").value==="p")r.p=f("p").valueAsNumber/100;else r.probabilities={...vals};return r;
    }
    fillQ(initial.qubits,initial.round,initial.tick);fills(initial);
    // A saved scope can disappear after changing the circuit. Keep the mismatch explicit.
    const missing=(initial.qubits&&f("qubits").value!==initial.qubits.join())||
      ["round","tick"].some(k=>initial[k]!==undefined&&f(k).value!==String(initial[k]));
    if(missing)draftBox.querySelector("[data-edit-note]").textContent="原规则未命中当前电路。请重新选择作用范围，或移除这条规则。";
    f("parameter").onchange=()=>{fillQ();fills(null);markPending();};
    f("qubits").onchange=()=>{fillRounds();markPending();};f("round").onchange=()=>{fillTicks();markPending();};
    f("tick").onchange=markPending;f("mode").onchange=()=>{showMode();markPending();};f("p").oninput=markPending;
    draftBox.querySelector("[data-cancel]").onclick=()=>{closeDraft();q("[data-rule-state]").textContent="";changed();};
    draftBox.querySelector("[data-save]").onclick=()=>{
      const r=getRule(),status=q("[data-rule-state]");
      const valid=f("qubits").value!==""&&(r.probabilities?validDistribution(r.probabilities):Number.isFinite(r.p)&&r.p>=0&&r.p<=1);
      if(!valid){status.textContent="请检查目标与概率。各概率均须有效，非恒等分量和须 ≤ 100%。";return;}
      if(overrides.some((o,i)=>i!==draftIndex&&overlaps(o,r))){status.textContent="该范围与已有规则重叠，请编辑已有规则。";return;}
      if(draftIndex<0)overrides.push(r);else overrides[draftIndex]=r;
      closeDraft();rules();status.textContent="位置规则已保存到当前配置。";changed();
    };
  }
  q("[data-add]").onclick=()=>openDraft();
  q("[data-reference]").onclick=()=>{
    const base=getBasic(),status=q("[data-rule-state]");
    if(base.distance!==3||base.basis!=="Z"||base.rounds<2){status.textContent="参考案例适用于 d = 3 的 Z 基存储，至少 2 轮。";return;}
    const add=[
      {parameter:"p_measure_idle",qubits:[4],round:2,probabilities:{X:.002,Y:.002,Z:.006}},
      {parameter:"p_measure_idle",qubits:[5],round:2,probabilities:{X:.003,Y:.001,Z:.006}},
      {parameter:"p_2q",qubits:[9,1],round:2,probabilities:{IX:.001,XI:.001,ZZ:.008}}];
    if(add.some(r=>overrides.some(o=>overlaps(o,r)))){status.textContent="参考位置已有覆盖，请先检查已有规则。";return;}
    overrides.push(...add);closeDraft();rules();status.textContent="已加入三处修改，运行后可比较总体失败率。";changed();
  };
  function error(){
    if(pending)return "请保存或取消正在编辑的位置规则。";
    const invalid=Object.keys(channels).find(k=>!validDistribution(channels[k]));
    return invalid?groupNames[invalid]+"的 Pauli 概率无效，请检查各分量及合计。":"";
  }
  function fill(cfg){
    channels=Object.fromEntries(Object.entries(cfg.channels||{}).map(([k,v])=>[k,nonIdentity(k,v)]));
    inactive={};
    activeDistance = cfg.distance ?? 3;
    rulesByDistance.clear();
    overrides=clone(cfg.overrides||[]);closeDraft();q("[data-rule-state]").textContent="";
    for (const editor of editors.values()) {editor.resetUndo();editor.render();}
    refreshReference();
    rules();
  }
  function refreshReference() {
    const {distance,basis,rounds} = getBasic();
    const button = q("[data-reference]");
    button.disabled = distance !== 3 || basis !== "Z" || !(rounds >= 2);
    button.title = "d = 3、Z 基、至少两轮时可加入第 2 轮的三处参考修改";
  }
  function refresh(){
    refreshReference();
    for(const editor of editors.values()) editor.refresh();
  }
  function focusError(){
    if (pending) {
      draftBox.scrollIntoView({block:"center"});
      (draftBox.querySelector("input:invalid") || draftBox.querySelector("[data-save]"))?.focus({preventScroll:true});
      return true;
    }
    const key=Object.keys(channels).find(k=>!validDistribution(channels[k]));
    if (!key || !editors.has(key)) return false;
    editors.get(key).focus();return true;
  }
  function read(){
    return {...(Object.keys(channels).length?{channels:clone(channels)}:{}),...(overrides.length?{overrides:clone(overrides)}:{})};
  }
  function editSite(info){
    const rule={parameter:info.parameter,qubits:info.qubits,round:info.round,tick:info.tick};
    const matches=overrides.findIndex(o=>overlaps(o,rule));
    if(matches>=0){openDraft(overrides[matches],matches);}
    else if(info.probabilities && info.parameter!=="p_measure")openDraft({...rule,probabilities:info.probabilities});
    else openDraft({...rule,p:info.p});
    root.scrollIntoView({block:"start"});
  }
  function geometryChanged(){
    const distance = getBasic().distance;
    if (distance !== activeDistance) {
      rulesByDistance.set(activeDistance, overrides);
      overrides = rulesByDistance.get(distance) || [];
      activeDistance = distance;
      closeDraft();
      rules();
      q("[data-rule-state]").textContent = "d = " + distance + " · 已保存 " + overrides.length + " 条位置规则";
      return;
    }
    if(draftBox.hidden)return;
    closeDraft();
    q("[data-rule-state]").textContent="电路基底或轮数已改变。重新打开位置编辑器可选择新电路中的比特和时间。";
  }
  return {fill,read,error,editSite,geometryChanged,refresh,focusError};
}
