import { surfaceFetch } from "./api.js";
const labels={p_1q:'H 门后噪声',p_2q:'CZ 门后噪声',p_idle:'普通等待',p_measure_idle:'测量窗口等待',p_reset:'初始化与复位'};
const pct=p=>(100*p).toFixed(3)+'%';
async function api(route,body){
  const res=await surfaceFetch(route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await res.json();if(!res.ok)throw Error(data.error||'计算失败');return data;
}
function options(el,entries,value) {
  el.replaceChildren(...entries.map(([v,text])=>new Option(text,v)));if(value!==undefined)el.value=value;
}
function outcomes(n){
  const axes=['I','X','Y','Z'];return n===1?axes:axes.flatMap(a=>axes.map(b=>a+b));
}
export function mountLocalStudy(root,r){
  root.className='sc-card sc-local';
  root.innerHTML='<details><summary>局部 Pauli 噪声对照</summary><p class="sc-note">按轮次和位置替换噪声通道，在原解码器下独立采样两组，计算逻辑失败率的变化。</p><div class="sc-fields"><label>修改方案<select data-k="mode"><option value="site">自定义一个位置</option><option value="reference">d = 3 参考案例 · 第 2 轮三处修改</option></select></label></div><div data-k="site-editor"><div class="sc-fields"><label>轮次<select data-k="round"></select></label><label>噪声类型<select data-k="type"></select></label><label>电路位置<select data-k="site"></select></label></div><div data-k="p-help" class="sc-note"></div><div class="sc-pauligrid"></div></div><p data-k="reference-note" hidden>第 2 轮 q4、q5 的测量等待总错误概率设为 1%，CZ(q9,q1) 改为 IX 0.1%、XI 0.1%、ZZ 0.8%。</p><button type="button" class="sc-pa-action" disabled>运行局部对照</button><div role="status" aria-live="polite"></div><div class="sc-local-output"></div></details>';
  const get=k=>root.querySelector('[data-k="'+k+'"]');
  const mode=get('mode'),round=get('round'),type=get('type'),site=get('site'),action=root.querySelector('button'),status=root.querySelector('[role=status]'),output=root.querySelector('.sc-local-output'),grid=root.querySelector('.sc-pauligrid');
  let sites=[],loaded=false,loading=false,busy=false;
  const selected=()=>sites.find(s=>s.id===site.value);
  function componentFields(){
    const s=selected();grid.replaceChildren();
    if(!s){get('p-help').textContent='该轮次没有可编辑的位置。';return;}
    const comps=outcomes(s.qubits.length).slice(1);
    get('p-help').textContent='输入各非恒等分量的概率（%），剩余概率归入恒等项。比特顺序 '+s.qubits.map(q=>'q'+q).join('、')+'，原总错误概率 '+pct(s.p)+'。';
    for(const key of comps){
      const el=document.createElement('label');el.textContent=key+' (%)';
      const input=document.createElement('input');input.type='number';input.min='0';input.max='100';input.step='any';input.required=true;input.dataset.pauli=key;
      input.value=Number((100*s.probabilities[key]).toPrecision(12));el.append(input);grid.append(el);
    }
  }
  function updateSites(){
    const list=sites.filter(s=>s.round===Number(round.value)&&s.parameter===type.value);
    options(site,list.map(s=>[s.id,'t'+s.tick+' · '+s.qubits.map(q=>'q'+q).join(', ')]));
    componentFields();
  }
  function updateTypes(){
    const found=[...new Set(sites.filter(s=>s.round===Number(round.value)).map(s=>s.parameter))];
    options(type,found.map(k=>[k,labels[k]||k]),found.includes('p_2q')?'p_2q':found[0]);updateSites();
  }
  function state(){
    const ref=mode.value==='reference';
    get('site-editor').hidden=ref;get('reference-note').hidden=!ref;
    action.disabled=busy||(!ref&&!selected())||(ref&&((r.config.distance ?? 3)!==3||r.config.basis!=='Z'||r.config.rounds<2));
    if(ref&&action.disabled&&!busy)status.textContent='参考案例适用于 d = 3 的 Z 基存储，至少 2 轮。';
  }
  async function load(){
    if(loaded||loading)return;
    loading=true;status.textContent='正在读取电路位置…';
    try{
      sites=await api('sites',{config:r.config});const rounds=[...new Set(sites.map(s=>s.round))];
      options(round,rounds.map(n=>[String(n),n===0?'初始化':'第 '+n+' 轮']),rounds.includes(2)?'2':String(rounds[0]));
      updateTypes();loaded=true;status.textContent='';
    }catch(e){status.textContent=e.message+'；可收起后重新展开重试。';}
    finally{loading=false;state();}
  }
  root.querySelector('details').addEventListener('toggle',e=>{if(e.target.open)load();});
  round.addEventListener('change',updateTypes);type.addEventListener('change',updateSites);site.addEventListener('change',componentFields);
  root.addEventListener('input',()=>{if(!busy){output.replaceChildren();status.textContent='';state();}});
  mode.addEventListener('change',state);
  action.addEventListener('click',async()=>{
    const body={config:r.config,mode:mode.value};output.replaceChildren();
    if(body.mode==='site'){
      const s=selected();if(!s)return;
      body.site=s.id;body.qubits=s.qubits;const values={};
      for(const i of grid.querySelectorAll('input')){
        if(!i.reportValidity())return;
        values[i.dataset.pauli]=Number(i.value)/100;
      }
      if(Object.values(values).reduce((a,b)=>a+b,0)>1+1e-12){status.textContent='非恒等分量概率之和须小于或等于 100%。';return;}
      body.probabilities=values;
    }
    busy=true;state();root.querySelectorAll('select,input').forEach(el=>el.disabled=true);status.textContent='正在执行两组独立采样…';
    try{
      const x=await api('local-study',body),[a,b]=x.rates;
      output.innerHTML='<h3>'+pct(a.rate)+' → '+pct(b.rate)+'</h3><p>前后各 '+a.shots.toLocaleString()+' 次，分别失败 '+a.count.toLocaleString()+' 和 '+b.count.toLocaleString()+' 次。</p><p>改善量（修改前减修改后） <strong>'+(100*x.drop).toFixed(3)+' 个百分点</strong>，95% 区间 ['+(100*x.low).toFixed(3)+', '+(100*x.high).toFixed(3)+']。</p>';
      status.textContent=x.low>0?'此次对照检测到改善。':x.high<0?'此次对照检测到恶化。':'此次对照的区间包含零，尚不能分辨变化方向。';
    }catch(e){status.textContent=e.message;}
    finally{busy=false;root.querySelectorAll('select,input').forEach(el=>el.disabled=false);state();}
  });
}
