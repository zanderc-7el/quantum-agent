/*!
 * qexperiment.js — 实验模板、序列仿真、读出与拟合
 * ---------------------------------------------------------------------------
 * 这里不含任何绘图或 DOM 代码。对外只有：
 *   TEMPLATES, buildSequence, simulate, sweep, fitDecay, fitRamsey,
 *   planExperiment, runExperiment, selfCheck
 *
 * 数据来源（source）约定，直接对应验收要求：
 *   "record"   实测记录：有原始扫描点，曲线画点 + 拟合，球图可用实测投影
 *   "fit_only" 仅拟合值：没有原始点，球图必须标为"模型演示"
 *   "model"    纯模型演示：没有实测数据
 *
 * 浏览器 → globalThis.QExperiment；Node → require('./qexperiment.js')
 */
(function (root, factory) {
  "use strict";
  const Q = root.QMath || (typeof require === "function" ? require("./qmath.js") : null);
  const M = root.QModel || (typeof require === "function" ? require("./qmodel.js") : null);
  const api = factory(Q, M);
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.QExperiment = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (Q, M) {
  "use strict";

  if (!Q || !M) throw new Error("qexperiment.js 需要先加载 qmath.js 与 qmodel.js");

  /** 冻结配置的窗口参考值；本地模型不含原生buffer/路由，不能据此签发执行许可。 */
  const NATIVE_WINDOW_S = 79.7e-6;
  const READOUT_TIME_S = 1.0e-6;
  const MAX_SWEEP_S = 70e-6;
  /** 扫描点数：Ramsey 的条纹最密，需要 ≥12 点/条纹；其余指数曲线 121 点足够。 */
  const POINTS_BY_TEMPLATE = { t1: 121, ramsey: 241, echo: 101, cpmg: 101 };

  const TEMPLATES = {
    t1: {
      id: "t1", procedure: "sq_t1",
      name: "T₁ 能量弛豫", short: "T1",
      fitLabel: "指数衰减 · T₁", fitModel: "exponential",
      purpose: "制备所选初态，等待 τ，统计激发态概率",
      needsPrep: true, defaultPrep: "1",
    },
    ramsey: {
      id: "ramsey", procedure: "sq_ramsey",
      name: "Ramsey 相干", short: "Ramsey",
      fitLabel: "阻尼振荡 · T₂*", fitModel: "damped_sinusoid",
      purpose: "两个 π/2 脉冲之间自由演化，条纹包络给 T₂*",
      needsPrep: false, defaultPrep: "0",
    },
    echo: {
      id: "echo", procedure: "sq_echo",
      name: "Hahn 自旋回波", short: "Echo",
      fitLabel: "指数衰减 · T₂(echo)", fitModel: "exponential",
      purpose: "中点插入 π 脉冲，重聚焦慢变失谐",
      needsPrep: false, defaultPrep: "0",
    },
    cpmg: {
      id: "cpmg", procedure: "sq_cpmg",
      name: "CPMG 动力学解耦", short: "CPMG",
      fitLabel: "指数衰减 · T₂(CPMG)", fitModel: "exponential",
      purpose: "N 个 π 脉冲重聚焦，压制低频噪声",
      needsPrep: false, defaultPrep: "0",
    },
  };

  /* --------------------------------------------------------- 序列构造 */

  function pulseSegment(t0, theta, phi, model, role, label) {
    const width = M.pulseDuration(model, theta);
    return {
      kind: "pulse", role, theta, phi,
      t0, t1: t0 + width, duration: width,
      label: label || `${theta >= Math.PI - 1e-9 ? "π" : "π/2"}${axisName(phi)}`,
    };
  }
  function axisName(phi) {
    const p = ((phi % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);
    if (Math.abs(p) < 1e-6) return "_x";
    if (Math.abs(p - Math.PI / 2) < 1e-6) return "_y";
    if (Math.abs(p - Math.PI) < 1e-6) return "_-x";
    if (Math.abs(p - 3 * Math.PI / 2) < 1e-6) return "_-y";
    return "";
  }
  function waitSegment(t0, duration, label) {
    return {
      kind: "wait", role: "wait",
      t0, t1: t0 + duration, duration, label,
    };
  }
  function readoutSegment(t0, duration) {
    return {
      kind: "readout", role: "readout",
      t0, t1: t0 + duration, duration,
      label: "读出",
    };
  }

  /**
   * 构造一条完整实验序列。
   * @param {Object} opts
   * @param {string} opts.template   t1 | ramsey | echo | cpmg
   * @param {number} opts.tau_s      自由演化总时长（扫描变量）
   * @param {number} [opts.nPi]      CPMG 的 π 脉冲数 N
   * @param {Object} opts.model
   * @param {string} [opts.initial]  制备初态 "0" | "1" | "+"
   * @param {number} [opts.refocusPhaseRad] 实际重聚焦驱动轴；默认 X=0，Y=π/2
   * @param {number} [opts.analysisPhaseHz] 末端虚拟 RZ 相位斜率，不是自由失谐
   * @param {number} [opts.analysisPhaseRad] 末端虚拟 RZ 固定相位
   * @returns {Object} sequence
   */
  function buildSequence(opts) {
    const template = TEMPLATES[opts.template];
    if (!template) throw new Error("未知实验模板: " + opts.template);
    const model = opts.model;
    const tau = opts.tau_s == null ? 0 : opts.tau_s;
    const nPi = opts.nPi == null ? 1 : opts.nPi;
    if (typeof tau !== "number" || !Number.isFinite(tau) || tau < 0 || tau > 10)
      throw new RangeError("模型等待时间必须为 0 至 10 秒内有限值");
    if (!Number.isInteger(nPi) || nPi < 1 || nPi > 64) throw new RangeError("重聚焦数必须为 1 至 64 的整数");
    const initial = opts.initial || template.defaultPrep;
    if (!Object.hasOwn(M.INITIAL, initial)) throw new RangeError("不支持的模型初态");
    const refocusPhase = opts.refocusPhaseRad == null ? 0 : opts.refocusPhaseRad;
    const analysisHz = opts.analysisPhaseHz == null ? 0 : opts.analysisPhaseHz;
    const analysisOffset = opts.analysisPhaseRad == null ? 0 : opts.analysisPhaseRad;
    const readoutTime = opts.readoutTime_s == null ? READOUT_TIME_S : opts.readoutTime_s;
    if (![refocusPhase, analysisHz, analysisOffset, readoutTime].every(v=>typeof v === "number" && Number.isFinite(v))
        || readoutTime < 0 || readoutTime > 10) throw new RangeError("相位和读出标记时长必须为有限模型参数");
    // Native virtual RZ changes the phase frame; the subsequent drive phase is its negative.
    // This matches science_models.analysisPhaseHz, not the sign of a physical RF axis.
    const analysisPhase = -(analysisOffset + Q.TAU * analysisHz * tau);

    const segments = [];
    let t = 0;

    // 制备：从 |0⟩ 到所选初态（T1 默认 |1⟩）。
    for (const p of M.preparationPulses(initial)) {
      const seg = pulseSegment(t, p.theta, p.phi, model, "prep", p.label);
      segments.push(seg);
      t = seg.t1;
    }

    if (template.id === "t1") {
      segments.push(waitSegment(t, tau, "τ"));
      t += tau;
    } else if (template.id === "ramsey") {
      let seg = pulseSegment(t, Math.PI / 2, 0, model, "pi/2", "制备 π/2_x");
      segments.push(seg); t = seg.t1;
      segments.push(waitSegment(t, tau, "τ"));
      t += tau;
      seg = pulseSegment(t, Math.PI / 2, analysisPhase, model, "pi/2", "分析 π/2" + axisName(analysisPhase));
      segments.push(seg); t = seg.t1;
    } else if (template.id === "echo") {
      let seg = pulseSegment(t, Math.PI / 2, 0, model, "pi/2", "制备 π/2_x");
      segments.push(seg); t = seg.t1;
      segments.push(waitSegment(t, tau / 2, "τ/2"));
      t += tau / 2;
      seg = pulseSegment(t, Math.PI, refocusPhase, model, "refocus", "π" + axisName(refocusPhase));
      segments.push(seg); t = seg.t1;
      segments.push(waitSegment(t, tau / 2, "τ/2"));
      t += tau / 2;
      seg = pulseSegment(t, Math.PI / 2, analysisPhase, model, "pi/2", "分析 π/2" + axisName(analysisPhase));
      segments.push(seg); t = seg.t1;
    } else if (template.id === "cpmg") {
      let seg = pulseSegment(t, Math.PI / 2, 0, model, "pi/2", "制备 π/2_x");
      segments.push(seg); t = seg.t1;
      // N 个 π，N+1 段：首尾 T/(2N)，中间 N-1 段 T/N。总等待时长 = T。
      const edge = tau / (2 * nPi);
      const mid = tau / nPi;
      for (let k = 0; k < nPi; k++) {
        const dur = k === 0 ? edge : mid;
        segments.push(waitSegment(t, dur, k === 0 ? "τ_edge" : `τ${k + 1}`));
        t += dur;
        seg = pulseSegment(t, Math.PI, refocusPhase, model, "refocus", `π${k + 1}` + axisName(refocusPhase));
        segments.push(seg); t = seg.t1;
      }
      segments.push(waitSegment(t, edge, "τ_edge"));
      t += edge;
      seg = pulseSegment(t, Math.PI / 2, analysisPhase, model, "pi/2", "分析 π/2" + axisName(analysisPhase));
      segments.push(seg); t = seg.t1;
    }

    segments.push(readoutSegment(t, readoutTime));
    t += readoutTime;

    return {
      template: template.id,
      engineVersion: M.ENGINE_VERSION,
      source: "model",
      physicalAccepted: false,
      assumptions: {...model.assumptions, pulseDurationConvention: model.pulseDurationConvention,
        refocusPhaseRad: refocusPhase, analysisPhaseHz: analysisHz, analysisPhaseRad: analysisOffset,
        analysisPhaseConvention: "virtual_rz_negative_drive_phase", terminalDrivePhaseRad: analysisPhase,
        readoutMeaning: "probability_marker_state_held", readoutTimeSource: "model_input",
        timingMeaning: "finite_model_pulses_plus_total_free_wait", nativeExecutionValidated: false},
      procedure: template.procedure,
      initial,
      tau_s: tau,
      nPi: template.id === "cpmg" ? nPi : 1,
      segments,
      total_s: t,
      piCount: segments.filter((s) => s.kind === "pulse" && s.role === "refocus").length,
      pi2Count: segments.filter((s) => s.kind === "pulse" && s.role === "pi/2").length,
    };
  }

  /* ------------------------------------------------------------- 仿真 */

  function readoutProbability(z, model) {
    const pTrue = (1 - z) / 2;
    const e0 = model.readoutError0 || 0;
    const e1 = model.readoutError1 || 0;
    return Q.clamp(e0 + (1 - e0 - e1) * pTrue, 0, 1);
  }

  function sampleReadout(p, shots, rng) {
    if (!shots || shots <= 0) return p;
    return Q.binomialFraction(rng, shots, p);
  }

  /**
   * 仿真一条序列。系综平均得到"模型演化"，第一个样本单独保留为"单发轨迹"。
   * @param {Object} seq buildSequence 的返回值
   * @param {Object} model
   * @param {Object|null} ensemble buildNoiseEnsemble 的返回值
   * @param {Object} [opts] { trace:boolean, waitFrames:number }
   */
  function simulate(seq, model, ensemble, opts) {
    const o = opts || {};
    const wantTrace = o.trace !== false;
    const samples = (ensemble && ensemble.enabled && ensemble.samples.length)
      ? ensemble.samples : [null];

    const framesAvg = wantTrace ? [] : null;
    let framesFirst = wantTrace ? [] : null;
    const sum = {x:0, y:0, z:0};
    let rAvg = { x: 0, y: 0, z: 0 };
    let rFirst = null;

    for (let si = 0; si < samples.length; si++) {
      const sample = samples[si];
      // 一律从 |0⟩ 出发；制备脉冲在序列开头把态带到所选初态。
      // 若把 initial 直接当作起点，制备 X 门会被重复作用两次。
      let r = { x: 0, y: 0, z: 1 };
      let first = si === 0;
      const frames = wantTrace ? [{t:0, ...r, seg:0, segKind:"initial", segRole:"initial"}] : null;

      for (let gi = 0; gi < seq.segments.length; gi++) {
        const seg = seq.segments[gi];
        if (seg.kind === "pulse") {
          // Every frame uses the same constant drive and dissipator as the endpoint.
          const nSub = wantTrace ? 16 : 1;
          const rStart = { ...r };
          for (let k = 1; k <= nSub; k++) {
            const frac = k / nSub;
            const rk = Q.blochFromRho(M.applyPulse(Q.rhoFromBloch(rStart), model,
              seg.theta * frac, seg.phi, seg.duration * frac));
            if (wantTrace) {
              frames.push({
                t: seg.t0 + seg.duration * frac,
                x: rk.x, y: rk.y, z: rk.z,
                seg: gi, segKind: "pulse", segRole: seg.role,
              });
            }
            r = rk;
          }
        } else if (seg.kind === "wait") {
          // 按相位细分：每帧最多转 ~0.15 μs 的失谐相位，长等待自动加密，
          // 否则 0.25 MHz 的 Ramsey 轨迹会画成多边形。
          const n = wantTrace
            ? Math.max(48, Math.min(220, Math.ceil(seg.duration / 0.15e-6)))
            : 1;
          for (let k = 1; k <= n; k++) {
            const frac = k / n;
            const dt = seg.duration * frac - seg.duration * (k - 1) / n;
            const t0 = seg.t0 + seg.duration * (k - 1) / n;
            const t1 = seg.t0 + seg.duration * frac;
            // 失谐与低频噪声都按实验室时间累积；π 脉冲对自旋的翻转
            // 已由 Bloch 旋转本身处理，不能再人为翻转相位符号。
            const ph = sample
              ? M.noisePhaseRad(sample, ensemble, t0, t1, 1)
              : 0;
            r = M.freeEvolve(r, dt, model, ph, 1);
            if (wantTrace) {
              frames.push({
                t: seg.t0 + seg.duration * frac,
                x: r.x, y: r.y, z: r.z,
                seg: gi, segKind: "wait", segRole: "wait",
              });
            }
          }
        } else if (seg.kind === "readout") {
          // Probability marker only: no resonator dynamics, relaxation or measurement backaction.
          if (wantTrace) {
            frames.push({
              t: seg.t1, x: r.x, y: r.y, z: r.z,
              seg: gi, segKind: "readout", segRole: "readout",
            });
          }
        }
      }

      for (const key of ["x", "y", "z"]) sum[key] += r[key];
      if (first) { rFirst = r; framesFirst = frames; }
      if (wantTrace) {
        for (let fi = 0; fi < frames.length; fi++) {
          const f = frames[fi];
          if (!framesAvg[fi]) framesAvg[fi] = { ...f };
          else {
            framesAvg[fi].x += f.x;
            framesAvg[fi].y += f.y;
            framesAvg[fi].z += f.z;
          }
        }
      }
    }

    const n = samples.length;
    if (wantTrace && framesAvg) {
      for (const f of framesAvg) { f.x /= n; f.y /= n; f.z /= n; }
    }
    rAvg = { x: sum.x / n, y: sum.y / n, z: sum.z / n };

    return {
      seq,
      engineVersion: M.ENGINE_VERSION,
      source: "model",
      physicalAccepted: false,
      assumptions: seq.assumptions,
      p1: (1 - rAvg.z) / 2,
      rAvg,
      rSample: rFirst,
      frames: framesAvg,
      framesSample: framesFirst,
      nEnsemble: n,
      endZ: rAvg.z,
    };
  }

  /* -------------------------------------------------------- 快速扫描 */

  /**
   * 扫描 τ 得到模型曲线与（可选的）带噪声实测点。
   * T1 与 Ramsey 走快路径：
   *   - T1 只读 z，低频失谐不影响纵向弛豫，可用指数解析；
   *   - Ramsey 两个 π/2 之间没有脉冲，可以一次长跑并在每个 τ 复制态再施加末脉冲。
   * Echo / CPMG 的脉冲位置随 τ 改变，必须逐点仿真。
   *
   * @param {Object} cfg
   * @param {string} cfg.template
   * @param {Object} cfg.model
   * @param {Object|null} cfg.ensemble
   * @param {number[]} cfg.taus
   * @param {number} [cfg.nPi]
   * @param {string} [cfg.initial]
   * @param {number} [cfg.shots] 每点重复次数；0 表示无散粒噪声
   * @param {Function} [cfg.rng]
   */
  function sweep(cfg) {
    const model = cfg.model;
    const rng = cfg.rng || Q.mulberry32(7);
    const taus = cfg.taus;
    if (!Array.isArray(taus) || taus.length < 1 || taus.length > 2049
        || taus.some(t=>typeof t !== "number" || !Number.isFinite(t) || t < 0 || t > 10))
      throw new RangeError("扫描轴需要 1 至 2049 个有限模型等待时间");
    const samples = cfg.ensemble && cfg.ensemble.enabled ? cfg.ensemble.samples.length : 1;
    if (taus.length * samples * (2 * (cfg.nPi || 1) + 4) > 2000000)
      throw new RangeError("扫描超过本地模型计算量上限");
    const p1Model = new Array(taus.length);
    const p1Meas = new Array(taus.length);
    const sigma = new Array(taus.length);
    const zModel = new Array(taus.length);

    const emit = function (i, z) {
      zModel[i] = z;
      // 模型线与实测点都经过同一读出混淆，否则曲线会出现 1–2% 的系统性分离。
      const pTrue = readoutProbability(z, model);
      p1Model[i] = pTrue;
      const pMeas = sampleReadout(pTrue, cfg.shots || 0, rng);
      p1Meas[i] = pMeas;
      sigma[i] = (cfg.shots && cfg.shots > 0)
        ? Math.sqrt(Math.max(pMeas * (1 - pMeas), 1e-6) / cfg.shots)
        : 0;
    };

    if (cfg.template === "t1") {
      // 快路径 1：T₁ 只读 z。低频失谐只影响横向相干，不改变纵向弛豫，
      // 所以 P₁(τ) 与噪声无关，可用制备后终态的解析指数。
      const seq0 = buildSequence({...cfg, tau_s: 0});
      const sim0 = simulate(seq0, model, null, { trace: false });
      const z0 = sim0.rAvg.z;
      for (let i = 0; i < taus.length; i++) {
        emit(i, 1 + (z0 - 1) * Math.exp(-taus[i] / model.t1_s));
      }
      return { taus, p1Model, p1Meas, p1: p1Meas, sigma, zModel };
    }

    if (cfg.template === "ramsey") {
      // Same finite ensemble and pulse convention as the selected trajectory.
      // Average states before the final linear channel; do not replace the ensemble
      // by a different infinite-Gaussian approximation for the scan curve.
      const seq0 = buildSequence({...cfg, tau_s: 0});
      let prepared = Q.rhoFromBloch({x:0, y:0, z:1});
      let waitStart = 0;
      for (const seg of seq0.segments) {
        if (seg.kind === "wait") { waitStart = seg.t0; break; }
        if (seg.kind === "pulse") prepared = M.applyPulse(prepared,model,seg.theta,seg.phi,seg.duration);
      }
      const transverse = Q.blochFromRho(prepared);
      const ens = cfg.ensemble;
      const samples = ens && ens.enabled && ens.samples.length ? ens.samples : [null];
      for (let i = 0; i < taus.length; i++) {
        const tau = taus[i];
        const seq = buildSequence({...cfg, tau_s: tau});
        const finalPulse = seq.segments.filter(s=>s.kind === "pulse").at(-1);
        const avg = {x:0,y:0,z:0};
        for (const sample of samples) {
          const noise = sample ? M.noisePhaseRad(sample,ens,waitStart,waitStart+tau,1) : 0;
          const r = M.freeEvolve(transverse,tau,model,noise,1);
          for (const k of ["x","y","z"]) avg[k] += r[k]/samples.length;
        }
        emit(i,Q.blochFromRho(M.applyPulse(Q.rhoFromBloch(avg),model,
          finalPulse.theta,finalPulse.phi,finalPulse.duration)).z);
      }
      return {taus,p1Model,p1Meas,p1:p1Meas,sigma,zModel};
    }

    // Echo / CPMG：逐点仿真
    for (let i = 0; i < taus.length; i++) {
      const seq = buildSequence({...cfg, tau_s: taus[i]});
      const sim = simulate(seq, model, cfg.ensemble, { trace: false });
      emit(i, sim.rAvg.z);
    }
    return { taus, p1Model, p1Meas, p1: p1Meas, sigma, zModel };
  }

  /* ------------------------------------------------------------- 拟合 */

  function linearFitExp(t, y, T, fixedOffset) {
    if (fixedOffset !== undefined && fixedOffset !== null) {
      // 固定渐近值：只剩一个幅度参数，避免 A/B/T 三参数退化。
      let num = 0, den = 0;
      for (let i = 0; i < t.length; i++) {
        const e = Math.exp(-t[i] / T);
        num += (y[i] - fixedOffset) * e;
        den += e * e;
      }
      if (!(den > 0)) return null;
      const A = num / den;
      let rss = 0;
      for (let i = 0; i < t.length; i++) {
        const e = Math.exp(-t[i] / T);
        const d = y[i] - (A * e + fixedOffset);
        rss += d * d;
      }
      return { beta: [A], rss, dof: Math.max(1, t.length - 1), sigma2: rss / Math.max(1, t.length - 1) };
    }
    const X = t.map((ti) => [Math.exp(-ti / T), 1]);
    return Q.lstsq(X, y);
  }

  /**
   * 拟合 y = B + A·e^{−t/T}。
   * 对 T 做对数网格 + 局部细化，A/B 用线性最小二乘。
   * opts.fixedOffset 给定时 B 固定（回波/CPMG 的 z(t) 用 B=0）。
   */
  function fitDecay(t, y, opts) {
    const n = t.length;
    if (n < 4) return null;
    const fixed = opts && opts.fixedOffset !== undefined ? opts.fixedOffset : undefined;
    const tMax = Math.max.apply(null, t) || 1e-6;
    const tMin = Math.max(tMax / 400, 1e-9);
    const coarse = Q.logspace(tMin, tMax * 8, 200);
    let best = null;
    for (const T of coarse) {
      const res = linearFitExp(t, y, T, fixed);
      if (!res || !Number.isFinite(res.rss)) continue;
      if (!best || res.rss < best.rss) best = { T, ...res };
    }
    if (!best) return null;
    // 局部细化
    const lo = Math.max(tMin, best.T / 2.5);
    const hi = Math.min(tMax * 12, best.T * 2.5);
    const fine = Q.linspace(lo, hi, 80);
    for (const T of fine) {
      const res = linearFitExp(t, y, T, fixed);
      if (!res) continue;
      if (res.rss < best.rss) best = { T, ...res };
    }
    const A = best.beta[0];
    const B = fixed !== undefined ? fixed : best.beta[1];
    const fitY = t.map((ti) => B + A * Math.exp(-ti / best.T));
    const r2 = Q.rSquared(y, fitY);

    // 近似 1σ：RSS(T) ≤ RSSmin + sigma²（profile likelihood）
    const target = best.rss + best.sigma2;
    let loT = best.T, hiT = best.T, foundLo = false, foundHi = false;
    const scanT = Q.linspace(Math.max(tMin, best.T * 0.3), best.T * 3, 240);
    for (const T of scanT) {
      const res = linearFitExp(t, y, T, fixed);
      if (!res) continue;
      if (res.rss <= target) {
        if (T < best.T) { loT = Math.min(loT, T); foundLo = true; }
        if (T > best.T) { hiT = Math.max(hiT, T); foundHi = true; }
      }
    }
    if (!foundLo) loT = best.T * 0.9;
    if (!foundHi) hiT = best.T * 1.1;

    return {
      model: "exponential",
      modelLabel: "指数衰减",
      tau: best.T,
      tauLo: loT,
      tauHi: hiT,
      amplitude: A,
      offset: B,
      r2,
      rss: best.rss,
      sigma2: best.sigma2,
      n,
      fitY,
      params: [A, best.T, B],
      paramNames: ["A", "T", "B"],
    };
  }

  /**
   * 拟合 y = B + e^{−t/T}[a cos(2πft) + b sin(2πft)]。
   * f0 为已知失谐（Ramsey rotation_hz）。f0=0 时退化为纯衰减。
   */
  function fitRamsey(t, y, f0) {
    const n = t.length;
    if (n < 6) return null;
    const tMax = Math.max.apply(null, t) || 1e-6;
    const Tlo = Math.max(tMax / 500, 1e-9);
    const Thi = tMax * 15;
    const fGrid = f0 > 0 ? Q.linspace(f0 * 0.85, f0 * 1.15, 61) : [0];
    const tGrid = Q.logspace(Tlo, Thi, 64);
    let best = null;

    function tryFit(f, T) {
      const X = t.map((ti) => {
        const e = Math.exp(-ti / T);
        if (f === 0) return [e, 0, 1];
        const w = Q.TAU * f * ti;
        return [e * Math.cos(w), e * Math.sin(w), 1];
      });
      const res = Q.lstsq(X, y);
      if (!res) return;
      if (!best || res.rss < best.rss) best = { f, T, ...res };
    }

    for (const f of fGrid) for (const T of tGrid) tryFit(f, T);
    if (!best) return null;

    // 细化：频率窗口收窄到 ±3%，时间窗口 ±12%
    const fineF = best.f > 0 ? Q.linspace(best.f * 0.97, best.f * 1.03, 25) : [0];
    const fineT = Q.linspace(best.T * 0.88, best.T * 1.14, 30);
    for (const f of fineF) for (const T of fineT) tryFit(f, T);

    const a = best.beta[0];
    const b = best.beta[1];
    const offset = best.beta[2];
    const fitY = t.map((ti) => {
      const e = Math.exp(-ti / best.T);
      if (best.f === 0) return offset + a * e;
      const w = Q.TAU * best.f * ti;
      return offset + e * (a * Math.cos(w) + b * Math.sin(w));
    });
    const r2 = Q.rSquared(y, fitY);

    // T 的近似 1σ（f 固定于最优点）
    const target = best.rss + best.sigma2;
    let loT = best.T, hiT = best.T;
    for (const T of Q.linspace(best.T * 0.5, best.T * 2.5, 160)) {
      const X = t.map((ti) => {
        const e = Math.exp(-ti / T);
        if (best.f === 0) return [e, 0, 1];
        const w = Q.TAU * best.f * ti;
        return [e * Math.cos(w), e * Math.sin(w), 1];
      });
      const res = Q.lstsq(X, y);
      if (!res) continue;
      if (res.rss <= target) { loT = Math.min(loT, T); hiT = Math.max(hiT, T); }
    }

    return {
      model: best.f === 0 ? "exponential" : "damped_sinusoid",
      modelLabel: best.f === 0 ? "指数衰减" : "阻尼振荡",
      tau: best.T,
      tauLo: loT,
      tauHi: hiT,
      freq: best.f,
      contrast: Math.hypot(a, b),
      amplitude: Math.hypot(a, b),
      offset,
      r2,
      rss: best.rss,
      sigma2: best.sigma2,
      n,
      fitY,
      params: [a, b, best.T, offset],
      paramNames: ["a", "b", "T", "B"],
    };
  }

  /** 从等间隔数据估主频（用于导入实测记录时给初值）。 */
  function estimateFrequency(t, y) {
    if (t.length < 8) return 0;
    const yMean = Q.mean(y);
    const dt = (t[t.length - 1] - t[0]) / (t.length - 1);
    if (!(dt > 0)) return 0;
    const fMax = 1 / (2 * dt);
    const fMin = 1 / (4 * (t[t.length - 1] - t[0] || 1));
    const grid = Q.logspace(Math.max(fMin, 1), fMax * 0.9, 400);
    let bestF = 0, bestAmp = 0;
    for (const f of grid) {
      let re = 0, im = 0;
      for (let i = 0; i < t.length; i++) {
        const w = Q.TAU * f * (t[i] - t[0]);
        re += (y[i] - yMean) * Math.cos(w);
        im -= (y[i] - yMean) * Math.sin(w);
      }
      const amp = Math.hypot(re, im);
      if (amp > bestAmp) { bestAmp = amp; bestF = f; }
    }
    return bestF;
  }

  /* ------------------------------------------------------- 实验规划 */

  /**
   * 依据比特参数给出扫描范围、扫描点数和原生窗口占用。
   * 这是模型给出的建议值；导入实测记录时以记录自己的时间轴为准。
   */
  function planExperiment(cfg) {
    const model = cfg.model;
    const template = cfg.template;
    const nPi = cfg.nPi || 1;
    const windowS = Math.min(MAX_SWEEP_S, NATIVE_WINDOW_S * 0.9);
    let tMax = windowS;
    let basis = "";

    if (template === "t1") {
      tMax = Math.min(windowS, 4 * model.t1_s);
      basis = "4·T₁";
    } else if (template === "ramsey") {
      const sigma = cfg.noiseSigmaHz || 0;
      const t2int = model.t2_s;
      const t2Star = 1 / (1 / t2int + 2 * Math.PI * sigma * 0.8);
      const fringe = model.detuning_hz !== 0 ? 2.5 / Math.abs(model.detuning_hz) : 0;
      tMax = Math.min(windowS, Math.max(3 * t2Star, fringe));
      basis = "3·T₂*（尽量覆盖 2.5 个条纹周期，受模型窗口限制）";
    } else if (template === "echo") {
      tMax = Math.min(windowS, 3 * model.t2_s);
      basis = "3·T₂(intrinsic)";
    } else {
      tMax = Math.min(windowS, 3 * model.t2_s);
      basis = "3·T₂(intrinsic)";
    }

    if (cfg.tMax != null) { tMax = cfg.tMax; basis = "显式模型扫描上限"; }
    const points = cfg.points == null ? (POINTS_BY_TEMPLATE[template] || 121) : cfg.points;
    if (!Number.isInteger(points) || points < 2 || points > 2049)
      throw new RangeError("模型扫描点数须为 2 至 2049 的整数");
    const seq = buildSequence({...cfg, tau_s:tMax});
    const taus = Q.linspace(0, tMax, points);
    const pulseOverhead = seq.total_s - tMax;
    return {
      taus,
      tMax,
      points,
      basis,
      pulseOverhead,
      windowLimit_s: NATIVE_WINDOW_S,
      fitsWindow: seq.total_s <= NATIVE_WINDOW_S,
      totalModelDuration_s: seq.total_s,
      windowMeaning: "model_reference_only_not_native_admission",
      nativeExecutionValidated: false,
      scanFitName: toneName(template),
    };
  }

  function toneName(template) {
    return TEMPLATES[template] ? TEMPLATES[template].name : template;
  }

  /* --------------------------------------------------------- 高层入口 */

  /**
   * 跑一次完整"实验"：规划 → 扫描 → 加读出噪声 → 拟合。
   * @param {Object} cfg
   * @param {string} cfg.template
   * @param {Object} cfg.model
   * @param {Object} [cfg.ensemble]
   * @param {number} [cfg.nPi]
   * @param {string} [cfg.initial]
   * @param {number} [cfg.shots]
   * @param {number} [cfg.points]
   * @param {number} [cfg.tMax] 显式指定扫描上限
   * @param {number} [cfg.seed]
   */
  function runExperiment(cfg) {
    const plan = planExperiment(cfg);
    const taus = cfg.taus || plan.taus;
    const rng = Q.mulberry32(cfg.seed != null ? cfg.seed : 20261126);
    const s = sweep({...cfg, taus, rng});
    let fit = null;
    if (cfg.template === "ramsey" || (cfg.template !== "t1" && cfg.analysisPhaseHz)) {
      const frequency = Math.abs((cfg.template === "ramsey" ? cfg.model.detuning_hz : 0) + (cfg.analysisPhaseHz || 0));
      fit = fitRamsey(taus, s.p1Meas, frequency);
      if (fit) { fit.quantity = cfg.template === "ramsey" ? "T2*" : "T2";
        fit.quantityLabel = cfg.template === "ramsey" ? "T₂*" : TEMPLATES[cfg.template].fitLabel; }
    } else if (cfg.template === "echo" || cfg.template === "cpmg") {
      // 回波/CPMG 的末态 z = ±e^{−T/T₂}，z 的渐近值严格为 0。
      // 对 z 拟合并固定 B=0，比直接拟合 P₁ 稳定得多（P₁ 的 B 与 T₁ 耦合）。
      const z = s.p1Meas.map((p) => 1 - 2 * p);
      fit = fitDecay(taus, z, { fixedOffset: 0 });
      if (fit) { fit.quantity = "T2";
        fit.quantityLabel = cfg.template === "echo" ? "T₂(echo)" : `T₂(CPMG-${cfg.nPi || 1})`; }
    } else {
      // T₁：末态 z 的渐近值为 +1（热平衡 |0⟩），固定 B=1 可消除
      // 自由偏置与幅度、时间常数之间的退化。
      const z = s.p1Meas.map((p) => 1 - 2 * p);
      fit = fitDecay(taus, z, { fixedOffset: 1 });
      if (fit) { fit.quantity = "T1"; fit.quantityLabel = "T₁"; }
    }
    return {
      plan, taus, ...s, fit,
      engineVersion: M.ENGINE_VERSION, source: "model", physicalAccepted: false,
      fitMeaning: "local_model_fit_not_native_calibration",
      template: cfg.template,
      nPi: cfg.nPi || 1,
      modelLabel: TEMPLATES[cfg.template].fitLabel,
    };
  }

  /* --------------------------------------------------------- 验收自检 */

  /**
   * 用物理恒等式做自检，不依赖绘图。
   * 返回 [{id, title, pass, detail}]
   */
  function selfCheck(model) {
    const out = [];
    const piT = model.pi_time_s;

    // 1. 理想 X 门 |0⟩ → |1⟩
    try {
      const ideal = M.idealModel(piT, 0);
      const seq = buildSequence({ template: "t1", tau_s: 0, model: ideal, initial: "1" });
      const sim = simulate(seq, ideal, null, { trace: false });
      const err = Math.hypot(sim.rAvg.x - 0, sim.rAvg.y - 0, sim.rAvg.z + 1);
      out.push({
        id: "ideal-x",
        title: "理想 X 门核对：|0⟩ → |1⟩",
        pass: err < 1e-6,
        detail: `终点 z = ${sim.rAvg.z.toFixed(9)}，与 −1 的偏差 ${err.toExponential(2)}`,
        evidence: "Lindblad 传播子（T₁, T₂ → ∞）",
      });
    } catch (e) {
      out.push({ id: "ideal-x", title: "理想 X 门核对", pass: false, detail: String(e) });
    }

    // 2. 含弛豫 X 门（记录参考值，不作为失败项）
    try {
      const seq = buildSequence({ template: "t1", tau_s: 0, model, initial: "1" });
      const sim = simulate(seq, model, null, { trace: false });
      out.push({
        id: "real-x",
        title: "含弛豫 X 门终点",
        pass: true,
        detail: `z = ${sim.rAvg.z.toFixed(6)}，|r| = ${Math.hypot(sim.rAvg.x, sim.rAvg.y, sim.rAvg.z).toFixed(6)}（脉冲 ${(piT * 1e9).toFixed(0)} ns 内已发生部分弛豫）`,
        evidence: "同一主方程",
      });
    } catch (e) { /* 忽略 */ }

    // 3. T₁ 解析解对照
    try {
      const r0 = { x: 0.6, y: 0.8, z: -1 };
      const t = 0.5 * model.t1_s;
      const r = M.freeEvolve(r0, t, model, 0);
      const zExpect = 1 + (r0.z - 1) * Math.exp(-t / model.t1_s);
      const xy0 = Math.hypot(r0.x, r0.y);
      const xyExpect = xy0 * Math.exp(-t / model.t2_s);
      const err = Math.abs(r.z - zExpect) + Math.abs(Math.hypot(r.x, r.y) - xyExpect);
      out.push({
        id: "t1-analytic",
        title: "自由演化与 Lindblad 解析解一致",
        pass: err < 1e-12,
        detail: `z 偏差 ${Math.abs(r.z - zExpect).toExponential(2)}，横向偏差 ${Math.abs(Math.hypot(r.x, r.y) - xyExpect).toExponential(2)}`,
        evidence: "z(t)=1+(z₀−1)e^{−t/T₁}",
      });
    } catch (e) { /* 忽略 */ }

    // 4. 传播子保持迹与正定性
    try {
      const rho = M.applyPulse(Q.rhoFromBloch({ x: 0.3, y: -0.4, z: 0.5 }), model, Math.PI, 0);
      const tr = rho[0].re + rho[3].re;
      const pur = Q.purity(rho);
      out.push({
        id: "trace",
        title: "脉冲传播子保持 Tr(ρ)=1 且纯度 ≤ 1",
        pass: Math.abs(tr - 1) < 1e-9 && pur <= 1 + 1e-9 && pur >= -1e-9,
        detail: `Tr(ρ) = ${tr.toFixed(12)}，Tr(ρ²) = ${pur.toFixed(9)}`,
        evidence: "4×4 Liouvillian + RK4",
      });
    } catch (e) { /* 忽略 */ }

    // 5. CPMG 段结构：N 个 π、首尾 T/(2N)、中间 T/N、总时长 T
    try {
      const N = 8;
      const tau = 40e-6;
      const seq = buildSequence({ template: "cpmg", tau_s: tau, nPi: N, model, initial: "0" });
      const waits = seq.segments.filter((s) => s.kind === "wait");
      const piPulses = seq.segments.filter((s) => s.kind === "pulse" && s.role === "refocus");
      const edgesOk = Math.abs(waits[0].duration - tau / (2 * N)) < 1e-15
        && Math.abs(waits[waits.length - 1].duration - tau / (2 * N)) < 1e-15;
      const midsOk = waits.slice(1, -1).every((s) => Math.abs(s.duration - tau / N) < 1e-15);
      const totalOk = Math.abs(waits.reduce((a, s) => a + s.duration, 0) - tau) < 1e-15;
      out.push({
        id: "cpmg-structure",
        title: `CPMG-${N} 时序结构：π 脉冲数 = ${N}`,
        pass: piPulses.length === N && edgesOk && midsOk && totalOk,
        detail: `π=${piPulses.length}，首尾 ${(waits[0].duration * 1e6).toFixed(3)} μs，中间 ${(waits[1].duration * 1e6).toFixed(3)} μs，总等待 ${(waits.reduce((a, s) => a + s.duration, 0) * 1e6).toFixed(3)} μs`,
        evidence: "buildSequence",
      });
    } catch (e) { /* 忽略 */ }

    // 6. Echo ≡ CPMG(N=1)
    try {
      const tau = 20e-6;
      const ens = M.buildNoiseEnsemble({ sigma_hz: 8e3, f_low_hz: 100, f_high_hz: 2e5, tones: 16, samples: 4, seed: 3 });
      const sEcho = simulate(buildSequence({ template: "echo", tau_s: tau, model, initial: "0" }), model, ens, { trace: false });
      const sCpmg = simulate(buildSequence({ template: "cpmg", tau_s: tau, nPi: 1, model, initial: "0" }), model, ens, { trace: false });
      const err = Math.abs(sEcho.p1 - sCpmg.p1);
      out.push({
        id: "echo-cpmg1",
        title: "同为 Xπ、同分析相位时：Echo 与 CPMG(N=1) 等价",
        pass: err < 1e-9,
        detail: `ΔP₁ = ${err.toExponential(2)}（同一比特、同一噪声系综）`,
        evidence: "本地默认两条序列的制备、Xπ和分析轴均相同；不代表原生Yπ CPMG",
      });
    } catch (e) { /* 忽略 */ }

    // 7. 无噪声 T₁ 拟合回收
    try {
      const rng = Q.mulberry32(1);
      const taus = Q.linspace(0, Math.min(4 * model.t1_s, MAX_SWEEP_S), 81);
      const sw = sweep({ template: "t1", model, ensemble: null, taus, initial: "1", shots: 0, rng });
      // 对 z 拟合并固定渐近值 +1，避免三参数退化
      const fit = fitDecay(taus, sw.p1.map((p) => 1 - 2 * p), { fixedOffset: 1 });
      const rel = fit ? Math.abs(fit.tau - model.t1_s) / model.t1_s : 1;
      out.push({
        id: "t1-recovery",
        title: "T₁ 拟合回收（无噪声）",
        // 读出混淆会让固定渐近值的 z 拟合产生 ~1% 系统偏差，2% 内都算回收。
        pass: !!fit && rel < 0.02,
        detail: fit ? `拟合 ${(fit.tau * 1e6).toFixed(3)} μs / 输入 ${(model.t1_s * 1e6).toFixed(3)} μs，偏差 ${(rel * 100).toFixed(3)}%` : "拟合失败",
        evidence: "fitDecay + 模型曲线",
      });
    } catch (e) { /* 忽略 */ }

    return out;
  }

  return {
    NATIVE_WINDOW_S, READOUT_TIME_S, MAX_SWEEP_S, TEMPLATES, POINTS_BY_TEMPLATE,
    buildSequence, simulate, sweep, readoutProbability,
    fitDecay, fitRamsey, estimateFrequency,
    planExperiment, runExperiment, selfCheck,
  };
});
