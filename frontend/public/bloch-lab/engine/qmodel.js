/*!
 * qmodel.js — 单比特开放系统模型（Lindblad 主方程）
 * ---------------------------------------------------------------------------
 * 物理内容：
 *   1. 驱动：H(t) = (Ω/2)(cosφ σx + sinφ σy) + (Δ/2) σz
 *      θ = Ω·τ_p 为绕 (cosφ, sinφ) 轴的旋转角。
 *   2. 能量弛豫：L₁ = √γ₁ σ₋，γ₁ = 1/T₁，平衡态 |0⟩。
 *   3. 纯退相位：L_φ = √(γφ/2) σz，γφ = 1/Tφ。
 *      由此 1/T₂ = γ₁/2 + γφ。
 *   4. 低频（准静态 / 1/f）失谐噪声：多正弦谱合成，按系综平均，
 *      被 Hahn echo / CPMG 重聚焦的部分由序列自身决定，不做人工修正。
 *
 * 数值方法：
 *   - 自由演化用 Lindblad 方程的解析解（x,y 复指数衰减，z 指数弛豫）。
 *   - 脉冲段构造 4×4 Liouvillian，再用 RK4 积分出传播子并按参数缓存；
 *     对整条序列只需 4×4 × 4 复数乘法，扫描 60 个点也不慢。
 *
 * 状态：ρ 用 4 元素复数组 [ρ00, ρ01, ρ10, ρ11]。
 * 浏览器 → globalThis.QModel；Node → require('./qmodel.js')
 */
(function (root, factory) {
  "use strict";
  const api = factory(root.QMath || (typeof require === "function" ? require("./qmath.js") : null));
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.QModel = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (Q) {
  "use strict";

  if (!Q) throw new Error("qmodel.js 需要先加载 qmath.js");

  const { TAU, c, cadd, csub, cmul, cscale, m4, m4propagator, m4apply } = Q;
  const ENGINE_VERSION = "bloch-lab-lindblad/2";

  function positive(value, name) {
    if (typeof value !== "number" || !(value > 0) || Number.isNaN(value))
      throw new RangeError(name + " 必须为正数；无耗散可用 Infinity");
    return value;
  }
  function finite(value, name) {
    if (typeof value !== "number" || !Number.isFinite(value)) throw new RangeError(name + " 必须为有限数值");
    return value;
  }

  /* ------------------------------------------------------------ 模型 */

  /** T₂ 与 T₁、Tφ 的关系：1/T₂ = 1/(2T₁) + 1/Tφ。 */
  function t2From(t1, tphi) {
    if (!(t1 > 0) || !(tphi > 0)) return Infinity;
    return 1 / (1 / (2 * t1) + 1 / tphi);
  }
  /** 由 T₂ 反推 Tφ（T₂ ≥ 2T₁ 时无解，返回 Infinity 表示纯 T₁ 极限）。 */
  function tphiFrom(t1, t2) {
    if (!(t1 > 0) || !(t2 > 0)) return Infinity;
    const inv = 1 / t2 - 1 / (2 * t1);
    return inv > 0 ? 1 / inv : Infinity;
  }

  /**
   * @param {Object} cfg
   * @param {number} cfg.t1_s        能量弛豫时间
   * @param {number} cfg.tphi_s      纯退相位时间
   * @param {number} cfg.detuning_hz 驱动失谐（Ramsey 条纹来源）
   * @param {number} cfg.pi_time_s   π 脉冲时长
   * @param {number} [cfg.readoutError0] 态 |0⟩ 被读成 1 的概率
   * @param {number} [cfg.readoutError1] 态 |1⟩ 被读成 0 的概率
   */
  function createModel(cfg) {
    const t1 = positive(cfg.t1_s, "T1");
    const tphi = positive(cfg.tphi_s, "Tphi");
    const piTime = positive(finite(cfg.pi_time_s, "π 脉冲时长"), "π 脉冲时长");
    const halfTime = cfg.half_pi_time_s == null ? piTime / 2
      : positive(finite(cfg.half_pi_time_s, "π/2 脉冲时长"), "π/2 脉冲时长");
    for (const key of ["readoutError0", "readoutError1"]) {
      if (cfg[key] != null && (finite(cfg[key], key) < 0 || cfg[key] > 1))
        throw new RangeError(key + " 必须在 [0,1] 内");
    }
    const model = {
      engineVersion: ENGINE_VERSION,
      t1_s: t1,
      tphi_s: tphi,
      t2_s: t2From(t1, tphi),
      detuning_hz: finite(cfg.detuning_hz == null ? 0 : cfg.detuning_hz, "等待段失谐"),
      pi_time_s: piTime,
      half_pi_time_s: halfTime,
      pulseDurationConvention: cfg.half_pi_time_s == null ? "constant_rabi_rate" : "explicit_half_duration",
      // These are model assumptions, not measured pulse or instrument properties.
      assumptions: {referenceFrame: "drive_rotating_frame", pulseDetuning: "resonant",
        waitDetuning: "explicit_model_input", noiseDuringPulses: false,
        equilibrium: "ground_state", measurementBackaction: false},
      readoutError0: cfg.readoutError0 != null ? cfg.readoutError0 : 0,
      readoutError1: cfg.readoutError1 != null ? cfg.readoutError1 : 0,
      gamma1: 1 / t1,
      gammaphi: Number.isFinite(tphi) ? 1 / tphi : 0,
      _gateCache: new Map(),
    };
    return model;
  }

  /** 建模用的"无退相干"模型，用于理想门核对。 */
  function idealModel(piTime, detuningHz) {
    return createModel({
      t1_s: 1e9, tphi_s: 1e9,
      detuning_hz: detuningHz || 0,
      pi_time_s: piTime,
    });
  }

  /* ----------------------------------------------------- Bloch 初态 */

  const INITIAL = {
    "0": { x: 0, y: 0, z: 1 },
    "1": { x: 0, y: 0, z: -1 },
    "+": { x: 1, y: 0, z: 0 },
    "-": { x: -1, y: 0, z: 0 },
    "+i": { x: 0, y: 1, z: 0 },
  };

  /** 从 |0⟩ 制备到目标初态所需脉冲（{theta, phi} 列表）。 */
  function preparationPulses(target) {
    switch (target) {
      case "1": return [{ theta: Math.PI, phi: 0, label: "X" }];
      case "+": return [{ theta: Math.PI / 2, phi: Math.PI / 2, label: "R_y(π/2)" }];
      case "-": return [{ theta: Math.PI / 2, phi: -Math.PI / 2, label: "R_y(−π/2)" }];
      case "+i": return [{ theta: -Math.PI / 2, phi: 0, label: "R_x(−π/2)" }];
      default: return [];
    }
  }

  /* ------------------------------------------------ 脉冲传播子（缓存） */

  /**
   * 单步 Liouvillian：dρ/dt = −i[H,ρ] + 耗散项。
   * 直接按 2×2 矩阵元计算，避免手写 4×4 矩阵时漏掉驱动对布居数的耦合。
   */
  function dRho(rho, H, g1, gm) {
    const a = rho[0], b = rho[1], cc = rho[2], d = rho[3];
    const H00 = H[0], H01 = H[1], H10 = H[2], H11 = H[3];
    const Hr0 = cadd(cmul(H00, a), cmul(H01, cc));
    const Hr1 = cadd(cmul(H00, b), cmul(H01, d));
    const Hr2 = cadd(cmul(H10, a), cmul(H11, cc));
    const Hr3 = cadd(cmul(H10, b), cmul(H11, d));
    const rH0 = cadd(cmul(a, H00), cmul(b, H10));
    const rH1 = cadd(cmul(a, H01), cmul(b, H11));
    const rH2 = cadd(cmul(cc, H00), cmul(d, H10));
    const rH3 = cadd(cmul(cc, H01), cmul(d, H11));
    // −i·comm：若 z = u+iv，则 −iz = v − iu
    const out = [
      c(Hr0.im - rH0.im, -(Hr0.re - rH0.re)),
      c(Hr1.im - rH1.im, -(Hr1.re - rH1.re)),
      c(Hr2.im - rH2.im, -(Hr2.re - rH2.re)),
      c(Hr3.im - rH3.im, -(Hr3.re - rH3.re)),
    ];
    // 能量弛豫：γ₁(σ₋ρσ₊ − ½{σ₊σ₋,ρ}) → ρ00 += γ₁ρ11, ρ11 −= γ₁ρ11,
    // ρ01/ρ10 额外 −γ₁/2
    out[0] = cadd(out[0], cmul(c(g1, 0), d));
    out[3] = csub(out[3], cmul(c(g1, 0), d));
    out[1] = cadd(out[1], cscale(b, -gm));
    out[2] = cadd(out[2], cscale(cc, -gm));
    return out;
  }

  /**
   * 构造 4×4 Liouvillian（vec(ρ) = [ρ00, ρ01, ρ10, ρ11]）：
   *   H = (Ω/2)(cosφ σx + sinφ σy) + (Δ/2) σz
   *   θ = Ω·τ_p 为绕 (cosφ, sinφ) 的旋转角。
   * 第 j 列 = d(e_j)/dt，e_j 为第 j 个单位基矢。
   */
  function liouvillian(model, theta, phi, piTime) {
    const omega = theta / piTime;         // 含符号：负 θ 即反向旋转
    const h = omega / 2;
    const g1 = model.gamma1;
    const gm = g1 / 2 + model.gammaphi;
    // 本地演示假设脉冲共振，失谐和低频噪声仅在等待段累积。
    // 原生 rotation_hz 是末端分析脉冲的虚拟相位，不能当作此模型的自由失谐。
    const det = 0;
    // H = [[det/2, h e^{−iφ}], [h e^{+iφ}, −det/2]]
    const H = [
      c(det / 2, 0),
      c(h * Math.cos(phi), -h * Math.sin(phi)),
      c(h * Math.cos(phi), h * Math.sin(phi)),
      c(-det / 2, 0),
    ];
    const L = m4();
    const basis = [
      [c(1, 0), c(0, 0), c(0, 0), c(0, 0)],
      [c(0, 0), c(1, 0), c(0, 0), c(0, 0)],
      [c(0, 0), c(0, 0), c(1, 0), c(0, 0)],
      [c(0, 0), c(0, 0), c(0, 0), c(1, 0)],
    ];
    for (let j = 0; j < 4; j++) {
      const col = dRho(basis[j], H, g1, gm);
      for (let i = 0; i < 4; i++) L[i * 4 + j] = col[i];
    }
    return L;
  }

  /**
   * 返回作用于 vec(ρ) 的脉冲传播子矩阵（含脉冲期间的弛豫）。
   * 缓存键包含所有影响结果的物理量，模型参数变化后不会串用。
   */
  function pulseDuration(model, theta) {
    return Math.abs(theta) === Math.PI / 2 ? model.half_pi_time_s
      : model.pi_time_s * Math.abs(theta) / Math.PI;
  }

  function pulsePropagator(model, theta, phi, duration_s) {
    finite(theta, "旋转角"); finite(phi, "脉冲相位");
    const width = duration_s == null ? pulseDuration(model, theta) : finite(duration_s, "脉冲时长");
    if (width < 0 || (width === 0 && theta !== 0)) throw new RangeError("非零旋转需要正的模型脉冲时长");
    if (width === 0) return Q.m4identity();
    const key = [
      theta, phi, width, model.gamma1, model.gammaphi,
    ].join("|");
    const cache = model._gateCache;
    let M = cache.get(key);
    if (!M) {
      const L = liouvillian(model, theta, phi, width);
      // Resolve both the rotation and decay rates. Reject an oversized model computation.
      const steps = Math.max(80, Math.ceil((Math.abs(theta) + width *
        (model.gamma1 + model.gammaphi)) / .03));
      if (steps > 8192) throw new RangeError("有限脉冲模型超出积分工作量上限");
      M = m4propagator(L, width, steps);
      if (cache.size >= 2048) cache.delete(cache.keys().next().value);
      cache.set(key, M);
    }
    return M;
  }

  /** 对密度矩阵施加脉冲，返回新的 vec(ρ)。 */
  function applyPulse(rho, model, theta, phi, duration_s) {
    return m4apply(pulsePropagator(model, theta, phi, duration_s), rho);
  }

  /* ------------------------------------------------------- 自由演化 */

  /**
   * Lindblad 自由演化的解析解：
   *   x+iy → (x+iy)·e^{i(sign·Δ·t + Φ_noise)}·e^{−t/T₂}
   *   z    → 1 + (z−1)·e^{−t/T₁}
   * 实际施加 π 旋转的序列始终用 sign=+1；否则会重复翻转相位。
   * @param {{x:number,y:number,z:number}} r
   * @param {number} dt 秒
   * @param {Object} model
   * @param {number} [phaseExtraRad] 低频噪声在 [t0,t1] 累积的相位（rad）
   * @param {number} [sign] +1 或 −1
   */
  function freeEvolve(r, dt, model, phaseExtraRad, sign) {
    if (dt <= 0) return { x: r.x, y: r.y, z: r.z };
    const phi = TAU * model.detuning_hz * dt * (sign || 1) + (phaseExtraRad || 0);
    const att = Math.exp(-dt / model.t2_s);
    const ct = Math.cos(phi), st = Math.sin(phi);
    return {
      x: (r.x * ct - r.y * st) * att,
      y: (r.x * st + r.y * ct) * att,
      z: 1 + (r.z - 1) * Math.exp(-dt / model.t1_s),
    };
  }

  /** 只做无耗散旋转（理想对照；不可替代含耗散脉冲的中间帧）。 */
  function rotatePulse(r, theta, phi) {
    return Q.rotateBloch(r, theta, Math.cos(phi), Math.sin(phi), 0);
  }

  /* ------------------------------------------------------ 低频噪声系综 */

  /**
   * 合成 1/f 型失谐噪声：S(f) = σ² / (f·ln(f_hi/f_lo))，
   * 在 [f_lo, f_hi] 上取对数间隔的若干正弦分量。
   * δ(t) = Σ A_k sin(2π f_k t + φ_k)，Σ A_k²/2 = σ²。
   *
   * 每个"样本"是一组随机相位；样本平均即系综退相干。
   * 同一份系综贯穿一次扫描的全部 τ 点，符合"同一比特的一次实验"。
   *
   * @param {Object} cfg { sigma_hz, f_low_hz, f_high_hz, tones, samples, seed }
   */
  function buildNoiseEnsemble(cfg) {
    const sigma = Math.max(0, cfg.sigma_hz || 0);
    const fLow = Math.max(1e-3, cfg.f_low_hz || 100);
    const fHigh = Math.max(fLow * 1.01, cfg.f_high_hz || 2e5);
    const nTones = Math.max(1, Math.round(cfg.tones || 24));
    const nSamples = Math.max(1, Math.round(cfg.samples || 12));
    if (!Number.isFinite(sigma) || !Number.isFinite(fLow) || !Number.isFinite(fHigh)
        || !Number.isFinite(nTones) || !Number.isFinite(nSamples) || nTones > 128 || nSamples > 256)
      throw new RangeError("噪声系综超出有限模型范围");
    const lnR = Math.log(fHigh / fLow);
    const rng = Q.mulberry32(cfg.seed != null ? cfg.seed : 20261126);

    const tones = [];
    for (let k = 0; k < nTones; k++) {
      const f = fLow * Math.exp(lnR * k / Math.max(1, nTones - 1));
      // 对数分箱宽度（首尾半宽）
      const df = f * (Math.exp(lnR / Math.max(1, nTones - 1)) - 1);
      const S = sigma * sigma / (f * lnR);
      const amp = Math.sqrt(2 * S * df);
      tones.push({ f, amp, omega: TAU * f });
    }
    // 离散化会引入少量偏差，按目标 σ 精确归一化。
    let variance = 0;
    for (const t of tones) variance += t.amp * t.amp / 2;
    if (variance > 0 && sigma > 0) {
      const norm = sigma / Math.sqrt(variance);
      for (const t of tones) t.amp *= norm;
    }

    const samples = [];
    for (let s = 0; s < nSamples; s++) {
      const phases = new Float64Array(nTones);
      for (let k = 0; k < nTones; k++) phases[k] = rng() * TAU;
      samples.push({ phases });
    }

    return {
      enabled: sigma > 0,
      sigma_hz: sigma,
      f_low_hz: fLow,
      f_high_hz: fHigh,
      tones,
      samples,
    };
  }

  /** 瞬时失谐 δ(t)，Hz。 */
  function noiseInstantHz(sample, ensemble, t) {
    if (!ensemble || !ensemble.enabled) return 0;
    const tones = ensemble.tones;
    const ph = sample.phases;
    let sum = 0;
    for (let k = 0; k < tones.length; k++) {
      sum += tones[k].amp * Math.sin(tones[k].omega * t + ph[k]);
    }
    return sum;
  }

  /**
   * 在 [t0, t1] 上累积的相位 Φ = 2π·sign·∫δ(t)dt（rad）。
   * ∫ sin(2πft+φ)dt = [cos(2πft₀+φ) − cos(2πft₁+φ)] / (2πf)，
   * 乘 2π 后即为 Σ A_k[cos(ωt₀+φ) − cos(ωt₁+φ)]/f_k。
   */
  function noisePhaseRad(sample, ensemble, t0, t1, sign) {
    if (!ensemble || !ensemble.enabled || t1 <= t0) return 0;
    const tones = ensemble.tones;
    const ph = sample.phases;
    let acc = 0;
    for (let k = 0; k < tones.length; k++) {
      const tn = tones[k];
      acc += tn.amp * (Math.cos(tn.omega * t0 + ph[k]) - Math.cos(tn.omega * t1 + ph[k])) / tn.f;
    }
    return (sign || 1) * acc;
  }

  return {
    ENGINE_VERSION, createModel, idealModel, t2From, tphiFrom,
    INITIAL, preparationPulses,
    liouvillian, pulseDuration, pulsePropagator, applyPulse,
    freeEvolve, rotatePulse,
    buildNoiseEnsemble, noiseInstantHz, noisePhaseRad,
  };
});
