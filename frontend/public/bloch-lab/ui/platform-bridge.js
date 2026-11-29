/* Embedded model laboratory: only accept the current platform frame. */
(function () {
  'use strict';
  if (window.parent === window || location.origin === 'null') return;
  const schema = 'qcal-bloch-lab-bridge/1';
  const host = window.parent, origin = location.origin;
  const recordPane = document.getElementById('platform-record');
  const circuit = Boolean(document.getElementById('circuit'));
  document.documentElement.classList.add('embedded-lab');
  let session, scope;
  const reply = (type, more = {}) => host.postMessage({schema, type, sessionId:session, ...more}, origin);
  const tag = (name, text) => {
    const element = document.createElement(name);
    if (text !== undefined) element.textContent = String(text);
    return element;
  };
  const finite = Number.isFinite;
  const fmt = n => Number(n.toPrecision(5)).toString();
  const axisNames = {Scan:'扫描轴',time:'时间',frequency:'频率'};
  const statuses = {failed:'未通过',passed:'已通过',unverified:'待验收',partial:'部分采集',stale:'待复测'};
  const labels = {t1_s:'T₁',t2_s:'T₂',r_squared:'R²',contrast_snr:'对比信噪比',relative_stderr:'相对标准误',peak_snr:'峰值信噪比'};
  const methods = {sq_t1:'T₁ 弛豫',sq_echo:'Hahn 回波',sq_ramsey:'Ramsey 干涉',sq_cpmg:'CPMG',sq_spectroscopy:'比特能谱',sq_rabi_time:'时间 Rabi',sq_time_rabi:'时间 Rabi',sq_rabi_amplitude:'幅度 Rabi'};
  const curveLabel = text => String(text).replace(/^raw trace (\d+)$/i,'采集曲线 $1');
  function svg(name, attrs) {
    const el=document.createElementNS('http://www.w3.org/2000/svg',name);
    for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,String(value));
    return el;
  }
  function curve(box, seq, axis) {
    const xx=seq.x || axis?.values || [], yy=seq.values || seq.y || [];
    if (xx.length!==yy.length || !xx.length || !xx.every(finite) || !yy.every(finite)) {
      box.replaceChildren(tag('p','这条记录缺少可配对的横纵坐标。'));return;
    }
    let a=Infinity,b=-Infinity,c=Infinity,d=-Infinity;
    for (let i=0;i<xx.length;i++) {a=Math.min(a,xx[i]);b=Math.max(b,xx[i]);c=Math.min(c,yy[i]);d=Math.max(d,yy[i]);}
    const X=v=>54+580*(a===b?.5:(v-a)/(b-a)), Y=v=>110-95*(c===d?.5:(v-c)/(d-c));
    const graph=svg('svg',{viewBox:'0 0 664 143',role:'img','aria-label':seq.label||seq.name||'记录曲线'});
    const text=(x,y,label,align='start')=>{const t=svg('text',{x,y,'text-anchor':align,fill:'#bacbda','font-size':11});t.textContent=label;graph.append(t);};
    for (let i=0;i<3;i++) {const py=15+47.5*i;graph.append(svg('line',{x1:54,x2:634,y1:py,y2:py,stroke:'#35495a'}));text(50,py+4,fmt(d-(d-c)*i/2),'end');}
    graph.append(svg('polyline',{points:xx.map((x,i)=>X(x).toFixed(2)+','+Y(yy[i]).toFixed(2)).join(' '),fill:'none',stroke:'#65dbc8','stroke-width':1.8}));
    if (xx.length===1) graph.append(svg('circle',{cx:X(xx[0]),cy:Y(yy[0]),r:3,fill:'#65dbc8'}));
    text(54,130,fmt(a));text(634,130,fmt(b),'end');
    const caption=tag('p',(axisNames[axis?.name] || axis?.name || '横轴')+'（'+(seq.xUnit || axis?.unit || '未记录单位')+'） · '+
      (seq.unit || seq.yUnit || '纵轴单位未记录')+' · '+xx.length+' 点');
    box.replaceChildren(graph,caption);
  }
  function showRecord(data) {
    if (!scope || !data.scope || data.scope.workflowId!==scope.workflowId ||
        JSON.stringify([...(data.scope.resourceIds || [])].sort())!==JSON.stringify([...scope.resourceIds].sort())) throw Error('记录与当前任务不匹配');
    const s=data.source;
    if (!s || !['acquisition','saved_model'].includes(s.type)) throw Error('记录来源不支持');
    if (s.type==='acquisition' && (!s.reference?.attemptId || s.reference.workflowId!==scope.workflowId)) throw Error('缺少同任务的采集凭据');
    const panel=tag('div'), model=s.type==='saved_model';
    const title=tag('h2',model?'已保存的模型记录':'平台采集记录');
    const q=s.quality?.status || (typeof s.quality==='string'?s.quality:'');
    const status=[scope.resourceIds.join('、'),methods[s.procedureId] || s.procedureId || s.modelVersion, model?'模型计算':statuses[q] || q || '验收状态未记录',
      s.evidenceCurrent===false?'归档条件已变化':''].filter(Boolean).join(' · ');
    panel.append(title,tag('p',status));
    if (!circuit) {
      const byProcedure={sq_spectroscopy:'spec',sq_rabi_time:'rabi',sq_time_rabi:'rabi',sq_t1:'t1',sq_ramsey:'ramsey',sq_echo:'echo',sq_cpmg:'cpmg'};
      const scene=byProcedure[s.procedureId] || (model ? data.modelInput?.sequence : null);
      if (['spec','rabi','x','t1','ramsey','echo','cpmg'].includes(scene)) window.BlochWorkbench.selectScene(scene);
      const n=model ? data.modelInput?.piPulses : s.parameters?.pi_pulses;
      if (scene==='cpmg' && Number.isInteger(n) && n>=1 && n<=16) {
        const slider=document.getElementById('in-npi');slider.value=String(n);slider.dispatchEvent(new Event('input'));
      }
    }
    const series=model?(data.modelResult?.series || []):(data.rawObservation?.series || []);
    if (series.length) {
      const label=tag('label','曲线 '),select=tag('select'),plot=tag('div');
      for (const [i,t] of series.entries()) select.add(new Option(curveLabel(t.label || t.name || '曲线 '+(i+1)),String(i)));
      label.append(select);panel.append(label,plot);
      const draw=()=>curve(plot,series[select.selectedIndex],model?data.modelResult?.axes?.x:data.rawObservation?.axis);
      select.addEventListener('change',draw);draw();
    }
    if (model && !series.length) panel.append(tag('p','可在“平台数值回放”中恢复已保存的模型参数。'));
    if (!model && !series.length) panel.append(tag('p','本次归档未提供扫描点。'));
    const metrics=Object.entries(data.nativeMetrics || {}).filter(([k,v])=>Object.hasOwn(labels,k) && finite(v));
    if (metrics.length) panel.append(tag('p',(q==='failed'?'本次拟合（未通过验收）　':'归档指标　')+metrics.map(([k,v])=>labels[k]+' '+(k==='t1_s'||k==='t2_s'?fmt(v*1e6)+' μs':fmt(v))).join('　')));
    const details=tag('details');details.append(tag('summary','记录来源'),tag('p',[s.recordId,s.procedureId,s.reference?.attemptId,s.acquiredAt || s.createdAt].filter(Boolean).join(' · ')));
    panel.append(details);recordPane.replaceChildren(panel);recordPane.hidden=false;
  }
  function bench() {return circuit ? window.CircuitBench : window.BlochWorkbench;}
  window.addEventListener('message',event=>{
    const data=event.data;
    if (event.source!==host || event.origin!==origin || !data || data.schema!==schema || typeof data.sessionId!=='string') return;
    if (data.type==='hello') {reply('ready');return;}
    if (data.type==='init') {
      if (session && session!==data.sessionId || !Array.isArray(data.scope?.resourceIds)) return;
      const first=!session;session=data.sessionId;scope=data.scope;
      if (first && !circuit && scope.resourceIds.length===1 && typeof scope.resourceIds[0]==='string') {
        const label=document.getElementById('in-qubit');
        label.value=scope.resourceIds[0];label.dispatchEvent(new Event('input'));label.dispatchEvent(new Event('change'));
      }
      return;
    }
    if (session!==data.sessionId || !session || typeof data.requestId!=='string') return;
    try {
      if (data.type==='load') showRecord(data);
      else if (data.type==='restore') {bench().restore(data.state);recordPane.hidden=true;recordPane.replaceChildren();}
      else if (data.type==='snapshot') {reply('snapshot-result',{requestId:data.requestId,state:bench().snapshot()});return;}
      else return;
      reply('ack',{requestId:data.requestId});
    } catch(error) {reply('error',{requestId:data.requestId,message:error.message || '无法载入记录'});}
  });
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',()=>reply('ready'),{once:true});
  else reply('ready');
})();
