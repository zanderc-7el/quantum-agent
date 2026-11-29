/*!
 * qcircuit.js — 任意初态的单比特门电路（密度矩阵，支持混合态）
 * ---------------------------------------------------------------------------
 * 与 qchip.js 的纯态 state-vector 不同：这里用 2×2 密度矩阵，
 * 所以初态可以是任意 r = (x,y,z)、|r| ≤ 1，包括退相干后的混合态。
 *
 * 单位：角度用弧度；布洛赫矢量无量纲。
 * 浏览器 → globalThis.QCircuit；Node → require('./qcircuit.js')
 */
(function (root, factory) {
  "use strict";
  const Q = root.QMath || (typeof require === "function" ? require("./qmath.js") : null);
  const api = factory(Q);
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.QCircuit = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (Q) {
  "use strict";
  if (!Q) throw new Error("qcircuit.js 需要先加载 qmath.js");

  const { c, cmul, cscale, m2mul, m2dag, C0, C1, CI } = Q;

  /**
   * exp(−i θ/2 (nx X + ny Y + nz Z))
   * U00 = cos − i sin·nz
   * U01 = −sin·ny − i sin·nx
   * U10 = +sin·ny − i sin·nx
   * U11 = cos + i sin·nz
   */
  function rotateAxis(nx, ny, nz, theta) {
    const ct = Math.cos(theta / 2);
    const st = Math.sin(theta / 2);
    return [
      c(ct, -st * nz),
      c(-st * ny, -st * nx),
      c(st * ny, -st * nx),
      c(ct, st * nz),
    ];
  }

  const SQ = Math.SQRT1_2;
  const I2 = [C1, C0, C0, C1];

  /** 门元数据与默认参数。angle=true 的门在电路里带一个可编辑角度。 */
  const GATES = {
    x:     { label: "X",   group: "Pauli",    angle: false, tip: "比特翻转" },
    y:     { label: "Y",   group: "Pauli",    angle: false, tip: "比特 + 相位翻转" },
    z:     { label: "Z",   group: "Pauli",    angle: false, tip: "相位翻转" },
    h:     { label: "H",   group: "Clifford", angle: false, tip: "制备 |+⟩ / |−⟩" },
    sx:    { label: "√X",  group: "Clifford", angle: false, tip: "半程比特翻转" },
    sy:    { label: "√Y",  group: "Clifford", angle: false, tip: "半程 Y 旋转" },
    s:     { label: "S",   group: "相位",     angle: false, tip: "π/2 相位门" },
    sdg:   { label: "S†",  group: "相位",     angle: false, tip: "−π/2 相位门" },
    t:     { label: "T",   group: "相位",     angle: false, tip: "π/4 相位门" },
    tdg:   { label: "T†",  group: "相位",     angle: false, tip: "−π/4 相位门" },
    rx:    { label: "RX",  group: "旋转",     angle: true, defaultAngle: 90, tip: "绕 x 轴旋转" },
    ry:    { label: "RY",  group: "旋转",     angle: true, defaultAngle: 90, tip: "绕 y 轴旋转" },
    rz:    { label: "RZ",  group: "旋转",     angle: true, defaultAngle: 90, tip: "绕 z 轴旋转" },
    id:    { label: "I",   group: "其他",     angle: false, tip: "恒等" },
    t1:    { label: "T₁",  group: "弛豫",     relax: "t1", duration: true, defaultDuration: 10, tip: "能量弛豫：布居向 |0⟩ 恢复" },
    t2:    { label: "T₂",  group: "弛豫",     relax: "t2", duration: true, defaultDuration: 10, tip: "纯退相位：只衰减横向相干" },
    dep:   { label: "去极化", group: "噪声",   noise: "depolarizing", prob: true, defaultProb: 5, tip: "以 p 的概率把态替换为完全混合态" },
    bf:    { label: "X 翻转", group: "噪声",   noise: "bitflip", prob: true, defaultProb: 5, tip: "以 p 的概率施加比特翻转" },
    pf:    { label: "Z 翻转", group: "噪声",   noise: "phaseflip", prob: true, defaultProb: 5, tip: "以 p 的概率施加相位翻转" },
    bpf:   { label: "Y 翻转", group: "噪声",   noise: "bitphase", prob: true, defaultProb: 5, tip: "以 p 的概率施加比特-相位翻转" },
  };

  /** 门矩阵。angleDeg 只对 RX/RY/RZ 生效。 */
  function gateMatrix(id, angleDeg) {
    const a = (Number(angleDeg) || 0) * Math.PI / 180;
    switch (id) {
      case "x": return rotateAxis(1, 0, 0, Math.PI);
      case "y": return rotateAxis(0, 1, 0, Math.PI);
      case "z": return rotateAxis(0, 0, 1, Math.PI);
      case "h": return rotateAxis(SQ, 0, SQ, Math.PI);
      case "sx": return rotateAxis(1, 0, 0, Math.PI / 2);
      case "sy": return rotateAxis(0, 1, 0, Math.PI / 2);
      case "s": return [C1, C0, C0, CI];
      case "sdg": return [C1, C0, C0, c(0, -1)];
      case "t": return [C1, C0, C0, c(Math.cos(Math.PI / 4), Math.sin(Math.PI / 4))];
      case "tdg": return [C1, C0, C0, c(Math.cos(Math.PI / 4), -Math.sin(Math.PI / 4))];
      case "rx": return rotateAxis(1, 0, 0, a);
      case "ry": return rotateAxis(0, 1, 0, a);
      case "rz": return rotateAxis(0, 0, 1, a);
      case "id": return I2;
      default: throw new Error("未知门: " + id);
    }
  }

  /** ρ' = U ρ U† */
  function applyGate(rho, U) {
    return m2mul(m2mul(U, rho), m2dag(U));
  }

  /** 初始态：布洛赫球坐标 → 密度矩阵。r 可以是 0..1 的相干长度。 */
  function densityFromBloch(thetaRad, phiRad, blochLength) {
    const r = Math.max(0, Math.min(1, blochLength));
    return Q.rhoFromBloch({
      x: r * Math.sin(thetaRad) * Math.cos(phiRad),
      y: r * Math.sin(thetaRad) * Math.sin(phiRad),
      z: r * Math.cos(thetaRad),
    });
  }

  /** 内置预设。theta/phi 用度，方便 UI。 */
  const PRESETS = [
    { id: "0", label: "|0⟩", theta: 0, phi: 0, blochLength: 1 },
    { id: "1", label: "|1⟩", theta: 180, phi: 0, blochLength: 1 },
    { id: "plus", label: "|+⟩", theta: 90, phi: 0, blochLength: 1 },
    { id: "minus", label: "|−⟩", theta: 90, phi: 180, blochLength: 1 },
    { id: "plusi", label: "|+i⟩", theta: 90, phi: 90, blochLength: 1 },
    { id: "minusi", label: "|−i⟩", theta: 90, phi: 270, blochLength: 1 },
    { id: "mixed", label: "混合 |0⟩", theta: 0, phi: 0, blochLength: 0.45 },
  ];

  /**
   * 弛豫段的密度矩阵演化（零温平衡态 |0⟩）。
   * T₁：ρ11 → ρ11 e^{−τ/T₁}，横向按 e^{−τ/(2T₁)} 衰减。
   * T₂：只做纯退相位，ρ01 → ρ01 e^{−τ/Tφ}，其中 1/Tφ = 1/T₂ − 1/(2T₁)。
   * 两个模块叠加时横向总衰减恰好是 1/T₂。时长与 T₁/T₂ 都用 μs。
   */
  function relaxRho(rho, kind, durationUs, params) {
    const p = params || { t1: 75, t2: 42.9 };
    const t1 = Math.max(1e-9, Number(p.t1) || 75);
    const t2 = Math.max(1e-9, Number(p.t2) || 42.9);
    const dt = Math.max(0, Number(durationUs) || 0);
    if (kind === "t1") {
      const e1 = Math.exp(-dt / t1);
      const p11 = rho[3].re * e1;
      const p00 = 1 - p11;
      const coh = Math.exp(-dt / (2 * t1));
      return [
        c(p00, 0),
        c(rho[1].re * coh, rho[1].im * coh),
        c(rho[2].re * coh, rho[2].im * coh),
        c(p11, 0),
      ];
    }
    const invTphi = 1 / t2 - 1 / (2 * t1);
    const gammaPhi = invTphi > 0 ? invTphi : 0;
    const e2 = Math.exp(-dt * gammaPhi);
    return [
      c(rho[0].re, rho[0].im),
      c(rho[1].re * e2, rho[1].im * e2),
      c(rho[2].re * e2, rho[2].im * e2),
      c(rho[3].re, rho[3].im),
    ];
  }

  /**
   * 常见的单比特噪声信道（作用一次，参数 p 为百分比）。
   * 去极化：(1−p)ρ + p·I/2，p=100% 得到完全混合态。
   * Pauli 翻转：(1−p)ρ + p·PρP，P 取 X / Z / Y。
   */
  function noiseRho(rho, kind, probPercent) {
    const p = Math.max(0, Math.min(1, (Number(probPercent) || 0) / 100));
    if (kind === "depolarizing") {
      const half = p / 2;
      return [
        c(rho[0].re * (1 - p) + half, rho[0].im * (1 - p)),
        c(rho[1].re * (1 - p), rho[1].im * (1 - p)),
        c(rho[2].re * (1 - p), rho[2].im * (1 - p)),
        c(rho[3].re * (1 - p) + half, rho[3].im * (1 - p)),
      ];
    }
    const P = kind === "bitflip" ? [C0, C1, C1, C0]
      : kind === "phaseflip" ? [C1, C0, C0, c(-1, 0)]
      : [C0, CI, c(0, -1), C0];
    const flipped = applyGate(rho, P);
    return rho.map(function (v, i) {
      return c(v.re * (1 - p) + flipped[i].re * p, v.im * (1 - p) + flipped[i].im * p);
    });
  }

  function fmtPercent(v) {
    const n = Math.max(0, Math.min(100, Number(v) || 0));
    return Math.abs(n - Math.round(n)) < 1e-9 ? String(Math.round(n)) : n.toFixed(1);
  }

  function fmtDuration(v) {
    const n = Math.max(0, Number(v) || 0);
    return Math.abs(n - Math.round(n)) < 1e-9 ? String(Math.round(n)) : n.toFixed(1);
  }

  /**
   * 依次执行电路，返回每一步的结果。
   * @param {{theta:number,phi:number,blochLength:number}} initial 角度用度
   * @param {{id:string,angle?:number,duration?:number}[]} gates
   * @param {{t1:number,t2:number}} [params] T₁/T₂（μs），弛豫模块使用
   */
  function runCircuit(initial, gates, params) {
    const relax = params || { t1: 75, t2: 42.9 };
    let rho = densityFromBloch(
      initial.theta * Math.PI / 180,
      initial.phi * Math.PI / 180,
      initial.blochLength);
    const steps = [snapshot("初态", "init", rho)];
    for (const g of gates) {
      const meta = GATES[g.id];
      if (!meta) throw new Error("未知门: " + g.id);
      if (meta.relax) {
        rho = relaxRho(rho, meta.relax, g.duration, relax);
        steps.push(snapshot(meta.label + " · " + fmtDuration(g.duration) + "μs", g.id, rho, g.duration));
      } else if (meta.noise) {
        rho = noiseRho(rho, meta.noise, g.prob);
        steps.push(snapshot(meta.label + " · " + fmtPercent(g.prob) + "%", g.id, rho, null, g.prob));
      } else {
        rho = applyGate(rho, gateMatrix(g.id, meta.angle ? g.angle : 0));
        steps.push(snapshot(meta.label + (meta.angle ? "(" + fmtAngle(g.angle) + "°)" : ""), g.id, rho));
      }
    }
    return steps;
  }

  function fmtAngle(a) {
    const v = Number(a);
    return Number.isFinite(v) ? (Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v.toFixed(1)) : "0";
  }

  function snapshot(label, gateId, rho, duration, prob) {
    const bloch = Q.blochFromRho(rho);
    const purity = Q.purity(rho);
    return {
      label,
      gateId,
      duration: duration == null ? null : duration,
      prob: prob == null ? null : prob,
      rho,
      bloch,
      p1: (1 - bloch.z) / 2,
      purity,
      blochLength: Math.hypot(bloch.x, bloch.y, bloch.z),
      coherence: Q.cabs(rho[1]),
    };
  }

  const AXIS = {
    x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1], h: [SQ, 0, SQ],
    sx: [1, 0, 0], sy: [0, 1, 0],
    s: [0, 0, 1], sdg: [0, 0, 1], t: [0, 0, 1], tdg: [0, 0, 1],
    rx: [1, 0, 0], ry: [0, 1, 0], rz: [0, 0, 1], id: [0, 0, 1],
  };

  function gateAngle(id, angleDeg) {
    if (id === "rx" || id === "ry" || id === "rz") {
      return (Number(angleDeg) || 0) * Math.PI / 180;
    }
    const fixed = { x: Math.PI, y: Math.PI, z: Math.PI, h: Math.PI, sx: Math.PI / 2, sy: Math.PI / 2, s: Math.PI / 2, sdg: -Math.PI / 2, t: Math.PI / 4, tdg: -Math.PI / 4, id: 0 };
    return fixed[id] || 0;
  }

  /**
   * 用门自己的旋转轴插值，保证 X/Y/H 这类 π 旋转画成圆弧而不是穿过球心。
   * 混合态的 |r| 在旋转下不变，所以逐点旋转是精确的。
   */
  function trajectory(initialBloch, gates, upTo, params) {
    const relax = params || { t1: 75, t2: 42.9 };
    const end = Math.max(0, Math.min(gates.length, upTo));
    let r = { x: initialBloch.x, y: initialBloch.y, z: initialBloch.z };
    const out = [{ t: 0, x: r.x, y: r.y, z: r.z }];
    for (let i = 0; i < end; i++) {
      const g = gates[i];
      const meta = GATES[g.id];
      if (meta && (meta.relax || meta.noise)) {
        const destRho = meta.relax
          ? relaxRho(Q.rhoFromBloch(r), meta.relax, g.duration, relax)
          : noiseRho(Q.rhoFromBloch(r), meta.noise, g.prob);
        const dest = Q.blochFromRho(destRho);
        for (let k = 1; k <= 32; k++) {
          const f = k / 32;
          out.push({
            t: i + f,
            x: r.x + (dest.x - r.x) * f,
            y: r.y + (dest.y - r.y) * f,
            z: r.z + (dest.z - r.z) * f,
          });
        }
        r = dest;
        continue;
      }
      const axis = AXIS[g.id] || [0, 0, 1];
      const ang = gateAngle(g.id, g.angle);
      for (let k = 1; k <= 32; k++) {
        const rk = Q.rotateBloch(r, ang * k / 32, axis[0], axis[1], axis[2]);
        out.push({ t: i + k / 32, x: rk.x, y: rk.y, z: rk.z });
      }
      r = Q.rotateBloch(r, ang, axis[0], axis[1], axis[2]);
    }
    return out;
  }

  /** 门的旋转轴与总角，供"部分演化"动画使用。 */
  function gateRotation(id, angleDeg) {
    const axis = AXIS[id] || [0, 0, 1];
    return { nx: axis[0], ny: axis[1], nz: axis[2], theta: gateAngle(id, angleDeg) };
  }

  /** 门演化到 frac ∈ [0,1] 时的矩阵，用于球上连续转动。 */
  function partialMatrix(id, angleDeg, frac) {
    const r = gateRotation(id, angleDeg);
    return rotateAxis(r.nx, r.ny, r.nz, r.theta * Math.max(0, Math.min(1, frac)));
  }

  /** 两步之间在球面上插值（备用；对跖点会退化，优先用 trajectory）。 */
  function slerpBloch(a, b, t) {
    const na = Math.hypot(a.x, a.y, a.z);
    const nb = Math.hypot(b.x, b.y, b.z);
    if (na < 1e-9 || nb < 1e-9) {
      return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t };
    }
    const dot = (a.x * b.x + a.y * b.y + a.z * b.z) / (na * nb);
    const ang = Math.acos(Math.max(-1, Math.min(1, dot)));
    if (ang < 1e-6 || Math.abs(Math.sin(ang)) < 1e-9) {
      return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t };
    }
    const s = Math.sin(ang);
    const wa = Math.sin((1 - t) * ang) / s;
    const wb = Math.sin(t * ang) / s;
    return { x: a.x * wa + b.x * wb, y: a.y * wa + b.y * wb, z: a.z * wa + b.z * wb };
  }

  return {
    GATES, PRESETS, gateMatrix, applyGate,
    densityFromBloch, runCircuit, trajectory, slerpBloch, fmtAngle,
    gateRotation, partialMatrix, relaxRho, noiseRho,
  };
});







