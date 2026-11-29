(function(){
'use strict';
const $=id=>document.getElementById(id), E=QChip;
const titles={x:'X',sx:'√X',y:'Y',h:'H',cx:'CNOT',cz:'CZ',iswap:'iSWAP',spec:'量子比特扫频',rabi:'Rabi'};
const colors=['#50e1cf','#ab93fa','#ffbc66','#fa7fa9'];
const keys=id=>E.two(id) ? ['00','01','10','11'] : ['0','1'];
let id,frameId,playing=false,frac=1,curve=[],tracks=[];
const balls=[BlochView.create($('ball0')),BlochView.create($('ball1'))];
const deviceProfile=()=>$('in-qubit').value.trim()==='Q2' ? {center:5120,rate:16} : {center:5000,rate:10};
function settings(){
  return {initial:$('prep').value,center:Number($('center').value) || deviceProfile().center,
    rate:Number($('rate').value),scan:Number($('scan').value),detune:Number($('delta').value)};
}
function stop(){cancelAnimationFrame(frameId);playing=false;$('run').textContent='播放';}
function setupScan(reset){
  const s=settings(), slider=$('scan');
  if(id==='spec'){slider.min=s.center-60;slider.max=s.center+60;slider.step=.25;if(reset)slider.value=s.center;}
  if(id==='rabi'){slider.min=0;slider.max=Math.ceil(2000/s.rate);slider.step=.1;if(reset)slider.value=500/s.rate;}
}
function selectScene(next){
  stop();id=next;frac=0;
  const pair=E.two(id),scan=E.scan(id);
  const states=pair ? ['00','01','10','11','+0','++'] : scan ? ['0'] : ['0','1','+','-'];
  $('prep').replaceChildren(...states.map(value=>new Option('|'+value+'⟩',value)));
  $('prep').value=({cx:'+0',cz:'++',iswap:'10'})[id] ?? '0';

  $('state-title').textContent=pair ? '双比特联合态与局部布洛赫矢量' : '单比特布洛赫矢量';
  $('second').hidden=!pair;$('entangle').hidden=!pair;$('center-row').hidden=id!=='spec';
  $('scan-row').hidden=$('rate-row').hidden=!scan;$('delta-row').hidden=id!=='rabi';
  $('assumption').textContent=scan ? '示例比特参数 · 旋转参考系、矩形微波驱动、相干二能级模型。' :
    '理想门模型 · 已制备输入态。门内轨迹是有效幺正插值，时长取示例值。';
  $('scan-name').textContent=id==='spec' ? '驱动频率' : '驱动时长';
  $('curve-title').textContent=scan ? '扫描结束时的激发态概率' : '门内计算基布居';
  $('axis-label').textContent=id==='spec' ? '驱动频率 / MHz' : id==='rabi' ? '驱动时长 / ns' : '序列时间 / ns';
  setupScan(true);refresh();
}
function refresh(){
  const s=settings(),width=E.duration(id,s),scan=E.scan(id);
  const a=scan ? Number($('scan').min) : 0,b=scan ? Number($('scan').max) : width+20;
  curve=Array.from({length:321},(_,i)=>{
    const x=a+(b-a)*i/320;
    const conf=scan ? {...s,scan:x} : s;
    const p=E.observe(E.evolve(id,conf,scan ? E.duration(id,conf) : x)).probabilities;
    return {x,p:scan ? [p[1]] : p};
  });
  tracks=Array.from({length:E.two(id) ? 2 : 1},(_,q)=>Array.from({length:101},(_,i)=>{
    const t=width*i/100;
    return {...E.observe(E.evolve(id,s,t)).local[q],t};
  }));
  $('rate-value').textContent=s.rate+' MHz';$('delta-value').textContent=s.detune+' MHz';
  $('scan-value').textContent=s.scan+(id==='spec' ? ' MHz' : ' ns');
  $('sequence-note').textContent=id==='spec' ? '每个扫描点固定驱动 '+width.toFixed(1)+' ns。模型共振频率 f₀₁ = '+s.center+' MHz。' :
    id==='rabi' ? '共振 π 脉冲时长 tπ = 1/(2νᴿ) = '+(500/s.rate).toFixed(1)+' ns。' :
    '时间轴末端的 20 ns 是读出示意窗口。图中保留读出前的状态。';
  $('curve-legend').replaceChildren(...(scan ? ['P₁'] : keys(id).map(k=>'P('+k+')')).map((label,i)=>{
    const item=document.createElement('span');item.style.color=colors[i];item.textContent='━ '+label;return item;
  }));
  draw();
}
function draw(){
  const s=settings(),width=E.duration(id,s),total=width+20,time=total*frac;
  const v=E.evolve(id,s,time),obs=E.observe(v),pair=E.two(id);
  const read=time>=width;
  $('clock').textContent=time.toFixed(1)+' ns · '+(read ? 'Z 读出' : E.scan(id) ? '微波驱动' : titles[id]+' 门');
  $('clock-input').value=Math.round(frac*1000);
  const labels=[$('in-qubit').value.trim() || 'Q0',$('partner').value.trim() || 'Q1'];
  obs.local.forEach((point,i)=>{
    const traj=tracks[i];
    balls[i].setState({current:point,trajectory:traj,start:traj[0],idealEnd:E.scan(id)?null:traj.at(-1),idealLabel:'门末',t:time,showVector:true});
    balls[i].draw();
    $('local'+i).textContent=labels[i]+'  (x, y, z) = ('+[point.x,point.y,point.z].map(n=>(Math.abs(n)<.0005?0:n).toFixed(2)).join(', ')+')';
  });
  const ref=v.find(a=>QMath.cabs2(a)>1e-9);
  $('amplitudes').replaceChildren(...v.map((a,i)=>{
    const box=document.createElement('span'),phase=document.createElement('small');
    const relative=QMath.cmul(a,QMath.cconj(ref));
    box.textContent='|'+keys(id)[i]+'⟩  '+(obs.probabilities[i]*100).toFixed(1)+'%';
    phase.textContent=obs.probabilities[i]<1e-9 ? '相位未定义' : '相对相位 '+Math.round(Math.atan2(relative.im,relative.re)*180/Math.PI)+'°';
    box.append(phase);return box;
  }));
  if(pair)$('entangle').textContent='纯态并发度 C = '+obs.concurrence.toFixed(3)+'（0 可分，1 最大纠缠）';
  const pulse=document.createElement('span'),ro=document.createElement('span'),cursor=document.createElement('i');
  pulse.style.width=100*width/total+'%';ro.style.flex=1;cursor.style.left='calc('+100*frac+'% - 1px)';
  pulse.textContent=(E.scan(id)?'微波驱动':titles[id])+' · '+width.toFixed(1)+' ns';ro.textContent='读出';
  $('sequence').replaceChildren(pulse,ro,cursor);
  drawCurve(E.scan(id) ? s.scan : time,read);
}
function drawCurve(xNow,read){
  const x0=46,x1=653,y0=131,y1=13,lo=curve[0].x,hi=curve.at(-1).x;
  const X=x=>x0+(x1-x0)*(x-lo)/(hi-lo),Y=p=>y0-(y0-y1)*p;
  const text=(x,y,v)=>'<text x="'+x+'" y="'+y+'" fill="#a4b8cf" font-size="12" text-anchor="middle">'+v+'</text>';
  let svg='';
  for(let j=0;j<=4;j++){
    const y=Y(j/4);svg+='<path d="M46 '+y+' H653" stroke="#25364b"/>'+text(24,y+4,j/4)+text(X(lo+(hi-lo)*j/4),153,+(lo+(hi-lo)*j/4).toFixed(1));
  }
  curve[0].p.forEach((_,k)=>{
    const pts=curve.map(row=>X(row.x).toFixed(1)+','+Y(row.p[k]).toFixed(2)).join(' ');
    svg+='<polyline fill="none" stroke="'+colors[k]+'" stroke-width="2" '+(k%2?'stroke-dasharray="5 3" ':'')+'points="'+pts+'"/>';
  });
  const x=X(xNow);
  svg+='<path d="M'+x+' 12 V132" stroke="#e9f0ff" stroke-dasharray="3 3"/>';
  const s=settings(),p=E.observe(E.evolve(id,s,E.scan(id)?E.duration(id,s):xNow)).probabilities;
  (E.scan(id)?[p[1]]:p).forEach((n,i)=>{svg+='<circle cx="'+x+'" cy="'+Y(n)+'" r="4" stroke="'+colors[i]+'" fill="'+(read?colors[i]:'#0e1929')+'"/>';});
  $('curve').innerHTML=svg;
}
for(const key of ['prep','in-qubit','partner','rate','delta','scan'])$(key).addEventListener('input',()=>{
  if(!id)return;
  stop();
  if(key==='in-qubit'){ $('rate').value=deviceProfile().rate;$('center').value=deviceProfile().center;setupScan(true); }
  if(key==='rate')setupScan(false);
  refresh();
});
function seek(f){stop();frac=f;draw();}
$('center').addEventListener('change',()=>{
  const control=$('center');
  if (!control.value || !control.checkValidity()) {control.reportValidity();control.value=deviceProfile().center;}
  if (id==='spec') {stop();setupScan(true);refresh();}
});
function toggle(){
  if(playing){stop();return;}
  if(frac>=1)frac=0;
  let last=performance.now();playing=true;$('run').textContent='暂停';
  function tick(now){
    frac=Math.min(1,frac+(now-last)*Number($('in-speed').value)/4800);
    last=now;draw();
    if(frac<1)frameId=requestAnimationFrame(tick);else stop();
  }
  frameId=requestAnimationFrame(tick);
}
$('curve').addEventListener('click',e=>{
  stop();const svg=$('curve'),point=svg.createSVGPoint();
  point.x=e.clientX;point.y=e.clientY;
  const x=point.matrixTransform(svg.getScreenCTM().inverse()).x;
  const f=Math.min(1,Math.max(0,(x-46)/607));
  if(E.scan(id)){$('scan').value=curve[0].x+f*(curve.at(-1).x-curve[0].x);frac=1;refresh();}
  else {frac=f;draw();}
});
function snapshot() {
  return {parameters:{initial:$('prep').value,qubit:$('in-qubit').value,partner:$('partner').value,
    rate:Number($('rate').value),center:Number($('center').value),detune:Number($('delta').value),scan:Number($('scan').value)},
    cursor:{frac,speed:Number($('in-speed').value)}};
}
function restore(saved) {
  const p=saved.parameters, cursor=saved.cursor;
  const numeric=(x,min,max)=>typeof x==='number' && Number.isFinite(x) && x>=min && x<=max;
  if (!p || !cursor || !Array.from($('prep').options).some(o=>o.value===p.initial)
      || !numeric(p.rate,2,40) || !numeric(p.detune,-30,30) || !numeric(cursor.frac,0,1)
      || ![.5,1,2].includes(cursor.speed) || ![p.qubit,p.partner].every(s=>typeof s==='string' && s.length<=64))
    throw Error('模型快照参数无效');
  const center=p.center ?? (p.qubit.trim()==='Q2'?5120:5000);
  if (!numeric(center,1,100000)) throw Error('模型共振频率无效');
  if (id==='rabi' && !numeric(p.scan,0,Math.ceil(2000/p.rate)) || id==='spec' && !numeric(p.scan,center-60,center+60))
    throw Error('扫描点超出模型范围');
  stop();$('in-qubit').value=p.qubit;$('partner').value=p.partner;$('prep').value=p.initial;
  $('rate').value=String(p.rate);$('center').value=String(center);$('delta').value=String(p.detune);setupScan(false);
  if (E.scan(id)) $('scan').value=String(p.scan);
  $('in-speed').value=String(cursor.speed);frac=cursor.frac;refresh();
}
window.ChipBench={activate:selectScene,deactivate(){stop();id=null;},seek,toggle,snapshot,restore};
window.addEventListener('resize',()=>{if(id) draw();});
})();

