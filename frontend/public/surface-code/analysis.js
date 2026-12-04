import { mountLocalStudy } from './local.js';
import { mountRoundScan } from './rounds.js';

const names = {
  p_1q:'H 门后噪声', p_2q:'CZ 门后噪声', p_idle:'普通等待',
  p_measure_idle:'测量窗口等待', p_measure:'读出翻转', p_reset:'初始化与复位'
};
const nf = new Intl.NumberFormat('zh-CN');
const fmt = (v,n=3) => Number(v).toFixed(n);
const pct = (p,n=3) => fmt(100*p,n) + '%';
const label = c => 'd = '+(c.distance ?? 3)+' · '+c.basis+' 基 · '+c.rounds+' 轮';
const interval = r => pct(r.ci95_low)+' – '+pct(r.ci95_high);
const sortBudget = r => [...r.budgets].sort((a,b) => b.budget - a.budget);
function budgetMethod(r) {
  if (r.budget_method === 'group_conditional_scale') return r.budget_method;
  // Early snapshots used the same method label for Diff and rate-only runs.
  if (r.budget_method === 'zero_noise_exact' ||
      (r.sampling === 'stim_circuit' && r.budgets.every(b => b.gradient === null))) return 'zero_noise_exact';
  return r.budget_method;
}
function budgetExplanation(r) {
  const shots = nf.format(r.rate.shots);
  switch (budgetMethod(r)) {
    case 'zero_noise_exact':
      return {
        label: '全零噪声',
        note: '六类噪声的乘性预算均为 0。逻辑失败率来自 '+shots+' 次完整电路采样。',
        detail: '噪声概率为 0 时，相对降低 1% 后仍为 0。此处直接确定预算，边界处的加性梯度未估计。',
      };
    case 'group_conditional_scale': {
      if (r.budgets.every(b => b.active_sites === 0)) return {
        label: '分类通道 · 全零',
        note: '六类噪声在所有位置的非恒等概率均为 0。逻辑失败率来自 '+shots+' 次分类采样。',
        detail: '每一组的总权重都是 0，因此该组预算直接取 0，无需进行条件干预解码。',
      };
      const regularization = r.decoder_regularization > 0
        ? ' 本次匹配图加入 '+r.decoder_regularization.toExponential()+' 的辅助噪声以覆盖稀疏通道，采样仍用原概率。' : '';
      return {
        label: '分组条件采样',
        note: '用 '+shots+' 个噪声背景估计各组的影响，保持解码器固定。横线为逐组经验 Bernstein 95% 区间。',
        detail: '每组按各位置的非恒等概率抽取一个位置，在同一背景下分别施加恒等和随机非恒等结果。将失败指示之差取平均，再乘全组非恒等概率之和。匹配图对互斥事件采用近似，物理采样按实际 Pauli 分布进行。'+regularization,
      };
    }
    default: {
      const mixed = r.budgets.some(b => b.gradient === null) ? ' 零概率项的乘性预算直接取 0。' : '';
      const ci = r.budgets.some(b => b.low_counts) ? '成功或失败少于 30 次，采样估计项只显示点估计。' : '横线为逐项正态近似 95% 区间。';
      return {
        label: 'Diff · 得分估计',
        note: '用主仿真的 '+shots+' 次采样同时估计逻辑失败率和六类预算，保持解码器固定。'+ci,
        detail: '将噪声通道转为传播等价的独立事件。每次采样按事件是否发生及其概率对参数的导数计算得分，取失败指示与得分乘积的均值，得到参数梯度，再乘参考概率。'+mixed,
      };
    }
  }
}
function hero(r) {
  return '<section class="sc-hero"><div class="sc-hero-main"><div class="sc-overline"><span class="sc-live"></span>逻辑失败率</div><div class="sc-primary">'+fmt(100*r.rate.rate,3)+'<span>%</span></div><div class="sc-hero-ci">95% 置信区间 <strong>'+interval(r.rate)+'</strong></div></div><footer><span>'+label(r.config)+'</span><span>'+nf.format(r.rate.count)+' 次失败 / '+nf.format(r.rate.shots)+' 次采样</span></footer></section>';
}
function budgetCard(r) {
  const sec=document.createElement('section');sec.className='sc-card';
  const method=budgetExplanation(r);
  sec.innerHTML='<div class="sc-card-title"><div><div class="sc-kicker">ERROR BUDGET</div><h2>硬件噪声影响</h2></div><span class="sc-minor">'+method.label+'</span></div><div class="sc-budget-sub"><span>各参数相对降低 1% 时，逻辑失败率的预计降幅</span><span>单位：百分点</span></div><div class="sc-bars"></div><p class="sc-note">'+method.note+'</p><details class="sc-observations"><summary>预算计算方法</summary><p>'+method.detail+'</p></details>';
  const rows=sortBudget(r);
  const lo=Math.min(0,...rows.map(x=>x.ci95_low ?? x.budget)), hi=Math.max(0,...rows.map(x=>x.ci95_high ?? x.budget));
  if(r.budget_method==="group_conditional_scale"){
    sec.querySelector(".sc-budget-sub span").textContent="同类全部有效位置的非恒等概率相对降低 1% 时的预计降幅";
  }
  const span=hi-lo || 1, pos=x=>100*(x-lo)/span;
  for(const [i,b] of rows.entries()){
    const row=document.createElement('div');row.className='sc-bar-row';
    const z=pos(0), v=pos(b.budget), l=pos(b.ci95_low ?? b.budget),h=pos(b.ci95_high ?? b.budget);
    const whisker=b.ci95_low===null?'':'<i class="sc-whisker" style="left:'+l+'%;width:'+(h-l)+'%"></i>';
    row.innerHTML='<span class="sc-bar-name">'+names[b.parameter]+'</span><div class="sc-track"><i class="sc-zero" style="left:'+z+'%"></i><i class="sc-fill '+(!i?'sc-leading':'')+'" style="left:'+Math.min(z,v)+'%;width:'+Math.abs(v-z)+'%"></i>'+whisker+'</div><strong>'+fmt(b.budget,4)+'</strong>';
    row.title=names[b.parameter]+'：预计降幅 '+fmt(b.budget,5)+' 个百分点'+(b.ci95_low===null?'，样本不足以估计区间':'，区间 ['+fmt(b.ci95_low,5)+', '+fmt(b.ci95_high,5)+']');
    sec.querySelector('.sc-bars').append(row);
  }
  return sec;
}
export function renderOverview(container,r) {
  container.innerHTML=hero(r);
  container.append(budgetCard(r));
}
function comparison(r,prev) {
  const n=r.rate, c=r.config;
  const delta=prev ? 100*(n.rate-prev.rate.rate) : null;
  const prevLine=prev?'<tr><th scope="row">上次结果</th><td>'+label(prev.config)+'</td><td>'+nf.format(prev.rate.count)+' / '+nf.format(prev.rate.shots)+'</td><td>'+pct(prev.rate.rate)+'</td><td>'+interval(prev.rate)+'</td></tr>':'';
  return '<section class="sc-card"><div class="sc-card-title"><h2>逻辑存储结果</h2><span class="sc-minor">Wilson 95%</span></div><div class="sc-table-wrap"><table><thead><tr><th>实验</th><th>电路设置</th><th>失败 / 采样</th><th>累计失败率</th><th>置信区间</th></tr></thead><tbody><tr><th scope="row">本次结果</th><td>'+label(c)+'</td><td>'+nf.format(n.count)+' / '+nf.format(n.shots)+'</td><td>'+pct(n.rate)+'</td><td>'+interval(n)+'</td></tr>'+prevLine+'</tbody></table></div><p class="sc-note">'+(prev?'本次相对上次的观测差值 '+(delta>0?'+':'')+fmt(delta)+' 个百分点。表内区间分别对应各次实验。':'修改参数并再次运行，即可与上一次成功运行比较。')+'</p></section>';
}
function effectiveRange(result,key) {
  const row=result.budgets.find(b=>b.parameter===key);
  if(Number.isFinite(row?.min_site_p) && Number.isFinite(row?.max_site_p)){
    const lo=pct(row.min_site_p),hi=pct(row.max_site_p);
    return lo===hi?lo:lo+' – '+hi;
  }
  return pct(result.config.noise[key]);
}
function parameterTable(r,prev) {
  const grouped=r.budget_method==="group_conditional_scale";
  const rows=sortBudget(r).map(b=>{
    const effective=effectiveRange(r,b.parameter);
    const last=prev?'<td>'+effectiveRange(prev,b.parameter)+'</td>':'';
    const bounds=b.ci95_low===null?'样本不足':'['+fmt(b.ci95_low,5)+', '+fmt(b.ci95_high,5)+']';
    return '<tr><th scope="row">'+names[b.parameter]+'<small>'+b.parameter+'</small></th>'+last+'<td>'+effective+'</td><td>'+fmt(b.budget,5)+'</td><td>'+(b.se===null?'—':fmt(b.se,5))+'</td><td>'+bounds+'</td></tr>';
  }).join('');
  return '<section class="sc-card"><div class="sc-card-title"><h2>参数与预算明细</h2><button type="button" data-down="csv">导出 CSV</button></div><div class="sc-table-wrap"><table><thead><tr><th>噪声来源</th>'+(prev?'<th>上次概率</th>':'')+'<th>本次'+(grouped?'位置概率范围':'参考概率')+'</th><th>预算 Bᵢ</th><th>标准误</th><th>预算 95% 区间</th></tr></thead><tbody>'+rows+'</tbody></table></div><p class="sc-note">'+(grouped?'同一来源所有实际位置的非恒等概率共乘 λ，预算为 λ = 1 处的逻辑失败率导数。':'Bᵢ = pᵢ × ∂P<sub>L</sub>/∂pᵢ，采用概率单位。')+'将该组噪声强度相对降低 1% 时，预计降幅为 0.01 × Bᵢ，换成百分点后数值等于 Bᵢ。</p></section>';
}
function download(r,mode) {
  const method = budgetMethod(r);
  const report = {...r, budget_method:method};
  if (method === 'zero_noise_exact') report.budget_interval = '全零噪声的乘性预算为 0，各项区间为 [0, 0]';
  const csv='parameter,reference_probability,min_site_probability,max_site_probability,budget,standard_error,ci95_low,ci95_high,method\r\n'+r.budgets.map(b=>[b.parameter,r.config.noise[b.parameter],b.min_site_p,b.max_site_p,b.budget,b.se,b.ci95_low,b.ci95_high,method].join(',')).join('\r\n');
  const url=URL.createObjectURL(new Blob([mode==='csv'?csv:JSON.stringify(report,null,2)],{type:mode==='csv'?'text/csv;charset=utf-8':'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='surface-code-d'+(r.config.distance ?? 3)+'-'+r.config.basis+'-r'+r.config.rounds+'-'+r.config.seed+'.'+mode;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export function renderAnalysis(container,r,previous) {
  const c=r.config;
  container.innerHTML='<div class="sc-analysis-heading"><span>'+label(c)+'　·　种子 '+c.seed+'</span><button type="button" data-down="json">导出本次结果 JSON</button></div>'+comparison(r,previous);
  const plots=document.createElement('div'),scan=document.createElement('section');
  plots.className='sc-analysis-plots';plots.append(scan,budgetCard(r));container.append(plots);
  mountRoundScan(scan,r);
  container.insertAdjacentHTML('beforeend',parameterTable(r,previous));
  for(const btn of container.querySelectorAll('[data-down]'))btn.addEventListener('click',()=>download(r,btn.dataset.down));
  const local=document.createElement('section');container.append(local);mountLocalStudy(local,r);
}
