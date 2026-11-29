/* Scene catalogue and the playback controls shared by all experiments. */
(function(){
  'use strict';
  const byId=id=>document.getElementById(id);
  const groups=[
    ['芯片标定',[['spec','量子比特扫频'],['rabi','Rabi 振荡'],['ramsey','Ramsey 干涉']]],
    ['单比特门',[['x','X 门'],['sx','√X 门'],['y','Y 门'],['h','Hadamard 门']]],
    ['双比特门',[['cx','CNOT 门'],['cz','CZ 门'],['iswap','iSWAP 门']]],
    ['弛豫与回波',[['t1','T₁ 弛豫'],['echo','Hahn echo'],['cpmg','CPMG']]]
  ];
  const catalogue=new Map();
  let current,controller;
  for(const [group,items] of groups){
    const section=document.createElement('section'),heading=document.createElement('h3');
    heading.textContent=group;section.append(heading);
    for(const [id,name] of items){
      const link=document.createElement('a');
      link.href='#'+id;link.textContent=name;section.append(link);
      catalogue.set(id,{name,group,link});
    }
    byId('catalog').append(section);
  }
  function select(id,fromRecord=false){
    if(current===id || !catalogue.has(id))return;
    if(controller && !fromRecord)controller.deactivate();
    if(current)catalogue.get(current).link.removeAttribute('aria-current');
    current=id;
    const scene=catalogue.get(id),coherent=Object.hasOwn(QExperiment.TEMPLATES,id);
    scene.link.setAttribute('aria-current','page');
    document.body.dataset.mode=coherent?'coherence':'chip';
    document.title=scene.name+' · Bloch Lab';
    byId('scene-name').textContent=scene.name;
    byId('family').textContent=scene.group;
    byId('partner-row').hidden=!QChip.two(id);
    PhysicsGuide.show(id,byId('guide'));
    if(coherent){
      byId('state-title').textContent='单比特布洛赫矢量';
      byId('curve-title').textContent='等待时间扫描';
      controller=CoherenceBench;
    }else{
      byId('source-badge').className='source-badge';
      byId('source-badge').textContent='模型演示';
      controller=ChipBench;
    }
    if(!fromRecord)controller.activate(id);
  }
  window.addEventListener('lab-record-scene',event=>{
    if(controller!==CoherenceBench || event.detail===current)return;
    history.replaceState(null,'','#'+event.detail);
    select(event.detail,true);
  });
  function route(){const key=location.hash.slice(1);select(catalogue.has(key)?key:'spec');}
  window.addEventListener('hashchange',route);
  function selectScene(id) {
    if (!catalogue.has(id)) throw Error('当前版本不支持此场景');
    history.replaceState(null,'','#'+id);select(id);
  }
  window.addEventListener('lab-record-select',e=>selectScene(e.detail));
  window.BlochWorkbench={
    selectScene,
    snapshot() { return {page:'lab',scene:current,...controller.snapshot()}; },
    restore(saved) {
      if (saved.page!=='lab' || !catalogue.has(saved.scene)) throw Error('未知场景');
      const previous=current===saved.scene?null:current;
      selectScene(saved.scene);
      try { controller.restore(saved); } catch(error) {
        if (previous) selectScene(previous);
        throw error;
      }
    }
  };
  byId('run').onclick=()=>controller.toggle();
  byId('reset').onclick=()=>controller.seek(0);
  byId('clock-input').oninput=e=>controller.seek(Number(e.target.value)/1000);
  byId('in-speed').onchange=()=>controller.speed?.();
  byId('in-qubit').addEventListener('change',()=>{
    const n=/^Q(\d+)$/i.exec(byId('in-qubit').value.trim());
    if(n)byId('partner').value='Q'+(Number(n[1])+1);
    byId('partner').dispatchEvent(new Event('input'));
  });
  window.addEventListener('keydown',e=>{
    if(e.code==='Space' && !e.repeat && !e.target.closest('input,select,button,a,textarea,summary')){
      e.preventDefault();controller.toggle();
    }
  });
  route();
})();
