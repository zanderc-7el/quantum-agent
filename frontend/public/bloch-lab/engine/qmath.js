/*!
 * qmath.js — Bloch Lab 数值底座
 * ---------------------------------------------------------------------------
 * 纯计算层：复数、2x2 密度矩阵、4x4 复矩阵、线性最小二乘、随机数。
 * 不依赖 DOM、不依赖任何第三方库，可直接搬到 TypeScript / Python。
 *
 * 单位约定（整个工程统一）：
 *   时间   秒 (s)
 *   频率   赫兹 (Hz)，角频率在内部乘 2π
 *   角度   弧度 (rad)
 *   概率   0..1
 *
 * 状态约定：
 *   ρ = [[ρ00, ρ01], [ρ10, ρ11]]，迹为 1。
 *   Bloch 矢量 r = (x, y, z)，ρ = (I + xσx + yσy + zσz) / 2。
 *     x = 2·Re(ρ01),  y = −2·Im(ρ01),  z = ρ00 − ρ11
 *   P(|1⟩) = ρ11 = (1 − z) / 2。
 *
 * 浏览器：<script src="engine/qmath.js"></script> → globalThis.QMath
 * Node：  const QMath = require('./qmath.js')
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.QMath = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const TAU = Math.PI * 2;

  /* ---------------------------------------------------------------- 复数 */

  function c(re, im) {
    return { re: re || 0, im: im || 0 };
  }
  function cadd(a, b) { return { re: a.re + b.re, im: a.im + b.im }; }
  function csub(a, b) { return { re: a.re - b.re, im: a.im - b.im }; }
  function cmul(a, b) {
    return { re: a.re * b.re - a.im * b.im, im: a.re * b.im + a.im * b.re };
  }
  function cscale(a, s) { return { re: a.re * s, im: a.im * s }; }
  function cconj(a) { return { re: a.re, im: -a.im }; }
  function cabs2(a) { return a.re * a.re + a.im * a.im; }
  function cabs(a) { return Math.sqrt(cabs2(a)); }
  function cexp(a) {
    const m = Math.exp(a.re);
    return { re: m * Math.cos(a.im), im: m * Math.sin(a.im) };
  }
  const C0 = c(0, 0);
  const C1 = c(1, 0);
  const CI = c(0, 1);

  /* ------------------------------------------------------- 2x2 复数矩阵 */
  /* 行主序 4 元素：[a00, a01, a10, a11] */

  function m2(entries) { return entries; }
  function m2mul(A, B) {
    const a00 = cmul(A[0], B[0]);
    const a01 = cmul(A[0], B[2]);
    return [
      cadd(cmul(A[0], B[0]), cmul(A[1], B[2])),
      cadd(cmul(A[0], B[1]), cmul(A[1], B[3])),
      cadd(cmul(A[2], B[0]), cmul(A[3], B[2])),
      cadd(cmul(A[2], B[1]), cmul(A[3], B[3])),
    ];
  }
  function m2add(A, B) {
    return [cadd(A[0], B[0]), cadd(A[1], B[1]), cadd(A[2], B[2]), cadd(A[3], B[3])];
  }
  function m2scale(A, s) {
    return [cscale(A[0], s), cscale(A[1], s), cscale(A[2], s), cscale(A[3], s)];
  }
  function m2dag(A) {
    return [cconj(A[0]), cconj(A[2]), cconj(A[1]), cconj(A[3])];
  }

  const SIGMA_X = [C0, C1, C1, C0];
  const SIGMA_Y = [C0, CI, c(0, -1), C0];
  const SIGMA_Z = [C1, C0, C0, c(-1, 0)];
  const SIGMA_MINUS = [C0, C1, C0, C0]; // |0><1|
  const SIGMA_PLUS = [C0, C0, C1, C0];  // |1><0|
  const ID2 = [C1, C0, C0, C0];

  /* ------------------------------------------------- 密度矩阵 ↔ Bloch */

  function rhoFromBloch(r) {
    return [
      c((1 + r.z) / 2, 0),
      c(r.x / 2, -r.y / 2),
      c(r.x / 2, r.y / 2),
      c((1 - r.z) / 2, 0),
    ];
  }
  function blochFromRho(rho) {
    return {
      x: 2 * rho[1].re,
      y: -2 * rho[1].im,
      z: rho[0].re - rho[3].re,
    };
  }
  function purity(rho) {
    // Tr(ρ²)
    const r2 = m2mul(rho, rho);
    return r2[0].re + r2[3].re;
  }

  /* ------------------------------------------------------- 4x4 复矩阵 */
  /* 行主序 16 元素。作用在 vec(ρ) = [ρ00, ρ01, ρ10, ρ11] 上。 */

  function m4(m) {
    if (m) return m.slice();
    const out = new Array(16);
    for (let i = 0; i < 16; i++) out[i] = C0;
    return out;
  }
  function m4identity() {
    const out = m4();
    out[0] = C1; out[5] = C1; out[10] = C1; out[15] = C1;
    return out;
  }
  function m4mul(A, B) {
    const out = new Array(16);
    for (let i = 0; i < 4; i++) {
      for (let j = 0; j < 4; j++) {
        let s = c(0, 0);
        for (let k = 0; k < 4; k++) s = cadd(s, cmul(A[i * 4 + k], B[k * 4 + j]));
        out[i * 4 + j] = s;
      }
    }
    return out;
  }
  function m4add(A, B) {
    const out = new Array(16);
    for (let i = 0; i < 16; i++) out[i] = cadd(A[i], B[i]);
    return out;
  }
  function m4scale(A, s) {
    const out = new Array(16);
    for (let i = 0; i < 16; i++) out[i] = cscale(A[i], s);
    return out;
  }
  function m4apply(M, v) {
    const out = new Array(4);
    for (let i = 0; i < 4; i++) {
      let s = c(0, 0);
      for (let k = 0; k < 4; k++) s = cadd(s, cmul(M[i * 4 + k], v[k]));
      out[i] = s;
    }
    return out;
  }
  /** 四阶 Runge–Kutta 积分 dρ/dt = L ρ，返回传播子 expm(L·t) 的数值近似。 */
  function m4propagator(L, t, steps) {
    const n = Math.max(2, steps || 60);
    const h = t / n;
    let M = m4identity();
    for (let i = 0; i < n; i++) {
      const k1 = m4mul(L, M);
      const k2 = m4mul(L, m4add(M, m4scale(k1, h / 2)));
      const k3 = m4mul(L, m4add(M, m4scale(k2, h / 2)));
      const k4 = m4mul(L, m4add(M, m4scale(k3, h)));
      M = m4add(M, m4scale(
        m4add(m4add(k1, m4scale(k2, 2)), m4add(m4scale(k3, 2), k4)), h / 6));
    }
    return M;
  }

  /* --------------------------------------------------------- 线性代数 */

  /** 解 A x = b（n×n 实矩阵，部分主元高斯消元）。返回 null 表示奇异。 */
  function solve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.slice().concat([b[i]]));
    for (let col = 0; col < n; col++) {
      let piv = col;
      for (let r = col + 1; r < n; r++) {
        if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
      }
      if (Math.abs(M[piv][col]) < 1e-14) return null;
      if (piv !== col) { const t = M[piv]; M[piv] = M[col]; M[col] = t; }
      const d = M[col][col];
      for (let r = col + 1; r < n; r++) {
        const f = M[r][col] / d;
        if (f === 0) continue;
        for (let k = col; k <= n; k++) M[r][k] -= f * M[col][k];
      }
    }
    const x = new Array(n).fill(0);
    for (let r = n - 1; r >= 0; r--) {
      let s = M[r][n];
      for (let k = r + 1; k < n; k++) s -= M[r][k] * x[k];
      x[r] = s / M[r][r];
    }
    return x;
  }

  /**
   * 线性最小二乘 y ≈ Xβ，X 为 m×n。
   * 返回 { beta, rss, dof, sigma2 }，奇异时返回 null。
   */
  function lstsq(X, y) {
    const m = X.length;
    const n = X[0].length;
    const XtX = Array.from({ length: n }, () => new Array(n).fill(0));
    const Xty = new Array(n).fill(0);
    for (let i = 0; i < m; i++) {
      for (let a = 0; a < n; a++) {
        const xa = X[i][a];
        Xty[a] += xa * y[i];
        for (let b = 0; b < n; b++) XtX[a][b] += xa * X[i][b];
      }
    }
    const beta = solve(XtX, Xty);
    if (!beta) return null;
    let rss = 0;
    for (let i = 0; i < m; i++) {
      let fit = 0;
      for (let a = 0; a < n; a++) fit += X[i][a] * beta[a];
      const e = y[i] - fit;
      rss += e * e;
    }
    return { beta, rss, dof: Math.max(1, m - n), sigma2: rss / Math.max(1, m - n) };
  }

  /* -------------------------------------------------------------- 统计 */

  function mean(arr) {
    let s = 0;
    for (const v of arr) s += v;
    return arr.length ? s / arr.length : 0;
  }
  function rms(arr) {
    let s = 0;
    for (const v of arr) s += v * v;
    return arr.length ? Math.sqrt(s / arr.length) : 0;
  }
  function stdev(arr) {
    if (arr.length < 2) return 0;
    const m = mean(arr);
    let s = 0;
    for (const v of arr) s += (v - m) * (v - m);
    return Math.sqrt(s / (arr.length - 1));
  }
  /** 决定系数 R²。 */
  function rSquared(y, fit) {
    const m = mean(y);
    let ssTot = 0, ssRes = 0;
    for (let i = 0; i < y.length; i++) {
      ssTot += (y[i] - m) * (y[i] - m);
      ssRes += (y[i] - fit[i]) * (y[i] - fit[i]);
    }
    return ssTot <= 1e-30 ? 1 : 1 - ssRes / ssTot;
  }

  /* -------------------------------------------------------------- 随机 */

  /** mulberry32：确定性 PRNG，便于复现抽样。 */
  function mulberry32(seed) {
    let a = (seed >>> 0) || 0x9e3779b9;
    return function () {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function gaussian(rng) {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(TAU * v);
  }
  /** 二项分布正态近似抽样（n 个 shot，成功概率 p），结果落在 [0,1]。 */
  function binomialFraction(rng, n, p) {
    if (n <= 0) return clamp(p, 0, 1);
    const q = clamp(p, 0, 1);
    const sigma = Math.sqrt(Math.max(q * (1 - q), 0) / n);
    if (sigma < 1e-9) return q;
    return clamp(q + sigma * gaussian(rng), 0, 1);
  }

  /* -------------------------------------------------------------- 工具 */

  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function linspace(a, b, n) {
    if (n <= 1) return [a];
    const out = new Array(n);
    for (let i = 0; i < n; i++) out[i] = a + (b - a) * i / (n - 1);
    return out;
  }
  function logspace(a, b, n) {
    const la = Math.log(a), lb = Math.log(b);
    const out = new Array(n);
    for (let i = 0; i < n; i++) out[i] = Math.exp(la + (lb - la) * i / (n - 1));
    return out;
  }
  function fmt(v, digits) {
    if (!Number.isFinite(v)) return "—";
    const d = digits === undefined ? 3 : digits;
    if (v !== 0 && (Math.abs(v) >= 1e5 || Math.abs(v) < 1e-4)) return v.toExponential(2);
    return v.toFixed(d);
  }

  /**
   * 绕单位轴 n 旋转 Bloch 矢量 θ（右手定则）。
   * 与 R_n(θ) = exp(−i θ n·σ / 2) 对 ρ 的作用一致。
   */
  function rotateBloch(r, theta, nx, ny, nz) {
    const ct = Math.cos(theta), st = Math.sin(theta);
    const dot = r.x * nx + r.y * ny + r.z * nz;
    const cx = ny * r.z - nz * r.y;
    const cy = nz * r.x - nx * r.z;
    const cz = nx * r.y - ny * r.x;
    return {
      x: r.x * ct + cx * st + nx * dot * (1 - ct),
      y: r.y * ct + cy * st + ny * dot * (1 - ct),
      z: r.z * ct + cz * st + nz * dot * (1 - ct),
    };
  }

  return {
    TAU, C0, C1, CI,
    c, cadd, csub, cmul, cscale, cconj, cabs, cabs2, cexp,
    m2, m2mul, m2add, m2scale, m2dag,
    SIGMA_X, SIGMA_Y, SIGMA_Z, SIGMA_MINUS, SIGMA_PLUS, ID2,
    rhoFromBloch, blochFromRho, purity,
    m4, m4identity, m4mul, m4add, m4scale, m4apply, m4propagator,
    solve, lstsq,
    mean, rms, stdev, rSquared,
    mulberry32, gaussian, binomialFraction,
    clamp, lerp, linspace, logspace, fmt, rotateBloch,
  };
});
