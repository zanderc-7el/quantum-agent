/* Captions are shared by the coherence bench and gate/spectroscopy bench. */
(function(root){
'use strict';
const guides={
 x:['X 门','微波驱动的相位选定 X 轴，脉冲面积 π 使基态完全反转。','Rₓ(θ) = cos(θ/2) I − i sin(θ/2) X','从 |0⟩ 出发，半程位于 −Y 轴，门末 P₁ = 1。'],
 sx:['√X 门','将共振脉冲面积减半，制备相对相位为 −π/2 的等幅叠加。','Rₓ(π/2)|0⟩ = (|0⟩ − i|1⟩)/√2','门末 P₁ = 1/2。相位和 Y 分量给出了赤道上的具体位置。'],
 y:['Y 门','将驱动相位相对 X 轴移过 π/2，同样的脉冲面积会绕 Y 轴旋转。','Rᵧ(θ)|0⟩ = cos(θ/2)|0⟩ + sin(θ/2)|1⟩','从北极出发，半程经过 +X。比较 X 门和 Y 门的半程轨迹。'],
 h:['Hadamard 门','理想等效旋转轴平分 X 和 Z 两轴。硬件可用微波旋转与虚拟 Z 的组合实现。','H = (X + Z)/√2；  H|0⟩ = |+⟩','观察北极到 +X 的运动。图中理想旋转和 H 仅差整体相位。'],
 cx:['CNOT 条件翻转','Q0 为控制位。Q0 = 1 的分量驱动 Q1 翻转，Q0 = 0 的分量保持原值。','|a,b⟩ ↦ |a,b ⊕ a⟩','从 |+0⟩ 出发得到 (|00⟩+|11⟩)/√2。两个局部矢量都缩到球心，联合态仍是纯态。'],
 cz:['CZ 条件相位','受控相位只加在 |11⟩ 分量上。超导芯片的一种实现利用 |11⟩ 与 |02⟩ 的避免交叉来积累条件相位。','CZ(φ) = diag(1, 1, 1, exp(−iφ))','从 |++⟩ 出发，四个布居均保持 1/4。查看 |11⟩ 相对相位从 0 变为 ±180°，以及纠缠度的变化。'],
 iswap:['iSWAP 激发交换','共振交换耦合使一个激发在两个比特间相干转移。这里选取交换后获得 +i 的相位约定。','|10⟩ ↦ cos(θ)|10⟩ + i sin(θ)|01⟩','从 |10⟩ 出发，半程得到等幅纠缠态，门末在 |01⟩ 找到全部激发。'],
 rabi:['Rabi 时长扫描','每次从基态开始，固定微波幅度与频率，改变驱动时长，再做 Z 读出。共振时第一个峰给出 π 脉冲时长。','P₁(t) = (νᴿ²/νeff²) sin²(πνeff t)，νeff² = νᴿ² + Δf²','增加失谐，振荡加快而峰值降低。频率用 MHz 时，公式中的 t 用 μs。'],
 spec:['量子比特脉冲扫频','固定探测脉冲宽度，逐点扫描驱动频率并复位、激发、读出。这里用共振 π 面积的矩形脉冲。','Δf = f驱动 − f₀₁，νeff = √(νᴿ² + Δf²)；P₁ = (νᴿ/νeff)² sin²(πνeff tₚ)','中央主峰定位 f₀₁。旁瓣来自有限矩形脉冲。减小驱动强度会延长脉冲、使主峰变窄。'],
 t1:['能量弛豫','以 Xπ 从基态制备激发态，等待不同时间后读出。布居随能量流向环境而降低。','P₁(τ) = P₁(0) exp(−τ/T₁)','零温模型下，等待一个 T₁ 后，初始激发布居剩余约 36.8%。'],
 ramsey:['Ramsey 自由感应','第一个 Xπ/2 将基态转到赤道。自由进动积累相位，第二个同相脉冲把它映射为 Z 布居。','P₁(τ) ≈ [1 + V(τ) cos(2πΔf τ)]/2','从 |0⟩ 出发且两脉冲同相时，零等待处是峰。条纹周期给出 |Δf|，包络拟合给出 T₂*。'],
 echo:['Hahn 自旋回波','等待中点的 π 脉冲使前后两段的准静态失谐相位抵消。快速噪声及能量弛豫仍会损失回波幅度。','静态失谐下，φ残 = δω · τ/2 − δω · τ/2 = 0','扫描总等待 τ，回波幅度的衰减给出 T₂(echo)。'],
 cpmg:['多脉冲重聚焦','在总自由等待 τ 内交替翻转相位积累符号。脉冲间隔决定对噪声频谱的敏感频段。','tⱼ = (j − ½) τ/N，  j = 1,…,N','tⱼ 是自由等待坐标。读出时应同时记录 N 与 T₂(CPMG-N)。此版本沿用原模板的同轴 π 脉冲。']
};
function show(id,container) {
  const [name,process,formula,caption]=guides[id];
  const img=document.createElement('img');img.src='figures/'+id+'.svg';img.alt=name+'的序列和物理示意';
  const title=document.createElement('h3');title.textContent=name+'的物理过程';
  const eq=document.createElement('div');eq.className='chip-equation';eq.textContent=formula;
  const p=document.createElement('p');p.textContent=process;
  const note=document.createElement('p');note.textContent=caption;
  container.replaceChildren(title,img,p,eq,note);
}
root.PhysicsGuide={guides,show};
})(globalThis);
