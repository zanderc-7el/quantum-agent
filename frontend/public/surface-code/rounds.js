import { surfaceFetch } from "./api.js";
const ns='http://www.w3.org/2000/svg';
const colors={X:'#a95a30',Z:'#087969'};
function svgEl(type,attrs,text) {
  const e=document.createElementNS(ns,type);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=text;return e;
}
function draw(container,points,skipped) {
  const svg=svgEl('svg',{viewBox:'0 0 540 256',role:'img','aria-label':'不同纠错轮数下 X 基和 Z 基累计逻辑失败率，误差线为 Wilson 95% 区间'});
  const add=(type,attrs,text)=>svg.append(svgEl(type,attrs,text));
  const max=Math.max(.01,...points.map(p=>p.ci95_high));
  const power=Math.pow(10,Math.floor(Math.log10(max/4)));
  const step=([1,2,2.5,5,10].find(x=>x*power>=max/4)||10)*power;
  const scale=Math.min(1,Math.ceil(max/step)*step);
  const posX=n=>52+(n-1)*468/9, posY=p=>217-p/scale*179;
  add('text',{x:10,y:19,fill:'#54676d','font-size':13},'累计失败率 (%)');
  for(let i=0;i<=4;i++){
    const y=posY(i*scale/4);add('line',{x1:52,x2:520,y1:y,y2:y,stroke:'#dce5e5','stroke-dasharray':i?'3 4':'0'});
    add('text',{x:44,y:y+4,'text-anchor':'end','font-size':12,fill:'#506369'},Number((25*i*scale).toPrecision(3)));
  }
  const ticks=[...new Set([...points,...skipped].map(p=>p.rounds))].sort((a,b)=>a-b);
  for(const n of ticks)add('text',{x:posX(n),y:238,'text-anchor':'middle','font-size':13,fill:'#52676c'},n);
  add('text',{x:518,y:253,'text-anchor':'end','font-size':12,fill:'#52676c'},'纠错轮数');
  for(const basis of ['X','Z']){
    const color=colors[basis],list=points.filter(p=>p.basis===basis);
    let segments=[], segment=[];
    for(const n of ticks) {
      const p=list.find(point=>point.rounds===n);
      if(p) segment.push(posX(n)+','+posY(p.rate));
      else if(segment.length) {segments.push(segment);segment=[];}
    }
    segments.push(segment);
    for(const path of segments.filter(s=>s.length>1))
      add('polyline',{points:path.join(' '),fill:'none',stroke:color,'stroke-width':2.5,'stroke-dasharray':basis==='X'?'6 4':'none'});
    for(const p of list){
      const x=posX(p.rounds),lo=posY(p.ci95_low),hi=posY(p.ci95_high),y=posY(p.rate);
      add('path',{d:'M'+x+' '+lo+'V'+hi+' M'+(x-3)+' '+lo+'h6 M'+(x-3)+' '+hi+'h6',stroke:color,fill:'none','stroke-width':1.1});
      const pt=basis==='X'?svgEl('rect',{x:x-3.2,y:y-3.2,width:6.4,height:6.4,fill:'white',stroke:color,'stroke-width':2}):svgEl('circle',{cx:x,cy:y,r:3.5,fill:color});
      pt.append(svgEl('title',{},basis+' 基 · '+p.rounds+' 轮 · '+p.count+'/'+p.shots+' = '+(100*p.rate).toFixed(3)+'%'));svg.append(pt);
    }
  }
  container.replaceChildren(svg);
}
export function mountRoundScan(root,result) {
  root.className='sc-card sc-rounds';
  root.innerHTML='<div class="sc-card-title"><div><div class="sc-kicker">LOGICAL MEMORY</div><h2>失败率随纠错轮数变化</h2></div><span class="sc-minor">X / Z 存储</span></div><p class="sc-scan-guide">每个点对应一种基底和一个轮数。每次采样独立完成该点的全部纠错轮次、末测与解码。</p><div class="sc-round-controls"><label>每点采样数 <input type="number" min="100" max="20000" step="1" required aria-label="扫描每点采样数" aria-describedby="sc-scan-limits"></label><button type="button">重新扫描</button></div><p class="sc-scan-limits" id="sc-scan-limits"></p><div class="sc-round-chart"></div><div class="sc-legend"><span>●　Z 基</span><span>□　X 基</span></div><p class="sc-note" role="status"></p><details class="sc-observations" hidden><summary>查看逐点数据</summary><div class="sc-table-wrap"></div><p class="sc-skipped"></p></details>';
  const input=root.querySelector('input'),btn=root.querySelector('button'),status=root.querySelector('[role=status]'),chart=root.querySelector('.sc-round-chart'),details=root.querySelector('details');
  root.querySelector('.sc-minor').textContent='d = '+(result.config.distance ?? 3)+' · X / Z 存储';
  input.value=Math.min(result.config.shots,5000);
  root.querySelector('.sc-scan-limits').textContent='本次默认 '+Number(input.value).toLocaleString('zh-CN')+'，取主仿真采样数与 5,000 的较小值。可设 100–20,000。';
  async function run(){
    if(!input.reportValidity())return;
    chart.replaceChildren();details.hidden=true;
    btn.disabled=input.disabled=true;status.textContent='正在为每个基底和轮数构建电路、采样并解码…';
    try{
      const res=await surfaceFetch('round-scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({config:result.config,shots:Number(input.value)})});
      const data=await res.json();if(!res.ok)throw Error(data.error);
      const skipped=data.skipped || [], completed=data.points.length;
      const totalShots=data.points.reduce((sum,p)=>sum+p.shots,0);
      if(completed)draw(chart,data.points,skipped);else chart.textContent='当前覆盖规则在所有扫描电路中均未命中。';
      details.querySelector('.sc-table-wrap').innerHTML=completed?'<table><thead><tr><th>基底</th><th>轮数</th><th>失败 / 采样</th><th>累计失败率</th><th>Wilson 95% 区间</th><th>采样种子</th></tr></thead><tbody>'+data.points.map(p=>'<tr><th>'+p.basis+'</th><td>'+p.rounds+'</td><td>'+p.count+' / '+p.shots+'</td><td>'+(100*p.rate).toFixed(3)+'%</td><td>'+(100*p.ci95_low).toFixed(3)+'% – '+(100*p.ci95_high).toFixed(3)+'%</td><td>'+p.seed+'</td></tr>').join('')+'</tbody></table>':'';
      const skipList=details.querySelector('.sc-skipped');
      skipList.replaceChildren();
      for(const p of skipped){
        const line=document.createElement('div');line.textContent=p.basis+' 基 '+p.rounds+' 轮 · '+p.reason;skipList.append(line);
      }
      details.hidden=false;
      details.querySelector('summary').textContent=skipped.length?'查看逐点数据和跳过原因':'查看逐点数据';
      status.textContent='已计算 '+completed+' / '+(completed+skipped.length)+' 个点，本次扫描另采 '+totalShots.toLocaleString('zh-CN')+' 次以估计累计失败率。误差线为 Wilson 95% 区间。'+(skipped.length?' 有 '+skipped.length+' 个点因位置覆盖未命中而跳过。':'');
    }catch(e){status.textContent='扫描未完成：'+e.message;}
    finally {btn.disabled=input.disabled=false;}
  }
  btn.textContent = '扫描轮数';
  btn.addEventListener('click',run);
}
