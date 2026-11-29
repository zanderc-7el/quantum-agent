/*!
 * ui/circuit.js — 单比特电路积木
 * 点击门库 = 预览单门（不进电路）；拖动门库 = 加入电路。
 * 初始态（θ/φ/|r|）→ 拖拽电路 → 逐步密度矩阵结果 + 球面轨迹
 */
(function () {
  "use strict";

  var Q = window.QMath;
  var C = window.QCircuit;
  var $ = function (id) { return document.getElementById(id); };

  var state = {
    initial: { theta: 0, phi: 0, blochLength: 1 },
    relax: { t1: 75, t2: 42.9 },
    demo: { mode: "t1", t: 0, playing: false },
    tau: 50,
    gates: [],
    preview: null,     // {id, angle} 单门预览，不改电路
    selected: 0,
    playing: false,
    anim: null,        // {step, t} 门内连续动画
  };
  var steps = [];
  var ball = null;
  var relaxBall = null;
  var dial = null;
  var dialCtx = null;
  var dialPx = 184;
  var dragPayload = null;
  var dropIndex = null;
  var timer = null;
  var animRaf = null;
  var toastTimer = null;

  /* ------------------------------------------------------------ 工具 */

  function toast(msg) {
    var el = $("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 2000);
  }

  function fmt(v, d) {
    if (!Number.isFinite(v)) return "—";
    var t = Math.abs(v) < 5e-4 ? 0 : v;
    return t.toFixed(d == null ? 3 : d);
  }

  function angleOf(b) {
    var r = Math.hypot(b.x, b.y, b.z);
    if (r < 1e-6) return { theta: null, phi: null };
    var theta = Math.acos(Math.max(-1, Math.min(1, b.z / r))) * 180 / Math.PI;
    var phi = (Math.atan2(b.y, b.x) * 180 / Math.PI + 360) % 360;
    return { theta: theta, phi: phi };
  }

  /* ------------------------------------------------------------ 计算 */

  function compute() {
    var gates = state.preview ? [state.preview] : state.gates;
    steps = C.runCircuit(state.initial, gates, state.relax);
    if (state.selected >= steps.length) state.selected = steps.length - 1;
    if (state.selected < 0) state.selected = 0;
  }

  function currentStep() { return steps[state.selected] || steps[0]; }

  /** 动画中的实时态；动画结束后就是该步的末态。 */
  function activeState() {
    var s = currentStep();
    var anim = state.anim;
    if (!anim || anim.t >= 1 || anim.step !== state.selected || state.selected === 0) return s;
    var gate = state.preview || state.gates[state.selected - 1];
    if (!gate) return s;
    var meta = C.GATES[gate.id];
    var prev = steps[state.selected - 1];
    var rho;
    if (meta && meta.relax) {
      rho = C.relaxRho(prev.rho, meta.relax, (Number(gate.duration) || 0) * anim.t, state.relax);
    } else if (meta && meta.noise) {
      var dest = Q.blochFromRho(C.noiseRho(prev.rho, meta.noise, gate.prob));
      var pb = prev.bloch;
      rho = Q.rhoFromBloch({
        x: pb.x + (dest.x - pb.x) * anim.t,
        y: pb.y + (dest.y - pb.y) * anim.t,
        z: pb.z + (dest.z - pb.z) * anim.t,
      });
    } else {
      rho = C.applyGate(prev.rho, C.partialMatrix(gate.id, gate.angle, anim.t));
    }
    var b = Q.blochFromRho(rho);
    return {
      label: "演化中",
      rho: rho,
      bloch: b,
      p1: (1 - b.z) / 2,
      purity: Q.purity(rho),
      blochLength: Math.hypot(b.x, b.y, b.z),
      coherence: Q.cabs(rho[1]),
    };
  }

  /* ------------------------------------------------------------ 渲染 */

  function render() {
    compute();
    renderBall();
    renderCircuit();
    renderSteps();
    renderReadout();
    renderRelaxLab();
  }

  function renderFrame() {
    compute();
    renderBall();
    renderReadout();
  }

  function renderBall() {
    if (!ball) return;
    if (state.demo.active) return;
    var s = activeState();
    var gates = state.preview ? [state.preview] : state.gates;
    var traj = C.trajectory(steps[0].bloch, gates, state.selected, state.relax);
    ball.setState({
      trajectory: traj,
      sampleTrajectory: [],
      current: s.bloch,
      start: steps[0].bloch,
      idealEnd: null,
      idealLabel: "",
      measuredZ: null,
      tomog: null,
      showSample: false,
      modelDemo: false,
      t: state.selected,
    });
    ball.draw();
  }

  function renderReadout() {
    if (state.demo.active) return;
    var s = activeState();
    var a = angleOf(s.bloch);
    $("ball-step").textContent = state.preview
      ? "预览 · " + C.GATES[state.preview.id].label
      : "步 " + state.selected + " · " + s.label;
    $("ball-readout").innerHTML =
      '<span>θ <b>' + (a.theta == null ? "—" : a.theta.toFixed(1) + "°") + "</b></span>" +
      '<span>φ <b>' + (a.phi == null ? "—" : a.phi.toFixed(1) + "°") + "</b></span>" +
      '<span>P(|1⟩) <b class="accent">' + (s.p1 * 100).toFixed(1) + "%</b></span>" +
      '<span>|r| <b>' + s.blochLength.toFixed(3) + "</b></span>" +
      '<span>相干 |ρ₀₁| <b>' + s.coherence.toFixed(3) + "</b></span>" +
      '<span>纯度 <b>' + s.purity.toFixed(3) + "</b></span>";
  }

  /* ------------------------------------------------------------ 弛豫实验台 */

  var RELAX_TMAX = 500;

  function relaxIdle() {
    var t1 = 0, t2 = 0;
    state.gates.forEach(function (g) {
      if (g.id === "t1") t1 += Number(g.duration) || 0;
      if (g.id === "t2") t2 += Number(g.duration) || 0;
    });
    return { t1: t1, t2: t2 };
  }

  function demoMax() {
    return Math.min(RELAX_TMAX, Math.max(5 * state.relax.t1, 5 * state.relax.t2));
  }

  /** 当前演示时刻的密度矩阵：T1 从 |1⟩ 出发，T2 从 |+⟩ 出发并叠加 T1。 */
  function demoDensity(t) {
    if (state.demo.mode === "t1") {
      return C.relaxRho(Q.rhoFromBloch({ x: 0, y: 0, z: -1 }), "t1", t, state.relax);
    }
    var rho = C.relaxRho(Q.rhoFromBloch({ x: 1, y: 0, z: 0 }), "t1", t, state.relax);
    return C.relaxRho(rho, "t2", t, state.relax);
  }

  function fmtC(z) {
    var re = Math.abs(z.re) < 5e-4 ? 0 : z.re;
    var im = Math.abs(z.im) < 5e-4 ? 0 : z.im;
    if (Math.abs(im) < 5e-4) return re.toFixed(3);
    return re.toFixed(3) + (im >= 0 ? " + " : " − ") + Math.abs(im).toFixed(3) + "i";
  }

  function matrixHTML(rho) {
    return '<div class="mx-title">密度矩阵 ρ</div><div class="matrix-grid">' +
      "<span>ρ₀₀ " + fmtC(rho[0]) + "</span>" +
      "<span>ρ₀₁ " + fmtC(rho[1]) + "</span>" +
      "<span>ρ₁₀ " + fmtC(rho[2]) + "</span>" +
      "<span>ρ₁₁ " + fmtC(rho[3]) + "</span></div>";
  }

  function stateHTML(rho) {
    var b = Q.blochFromRho(rho);
    var r = Math.hypot(b.x, b.y, b.z);
    if (r > 0.9995) {
      var theta = Math.acos(Math.max(-1, Math.min(1, b.z)));
      var phi = Math.atan2(b.y, b.x);
      var cp = Math.cos(theta / 2), sp = Math.sin(theta / 2);
      return '<span class="lbl">纯态</span><br>|ψ⟩ = ' + fmtC({ re: cp, im: 0 }) +
        " |0⟩ + " + fmtC({ re: sp * Math.cos(phi), im: sp * Math.sin(phi) }) + " |1⟩<br>" +
        '<span class="lbl">ρ = |ψ⟩⟨ψ|</span>';
    }
    if (r < 5e-4) {
      return '<span class="lbl">混合态</span><br>ρ = ½ I<br>' +
        '<span class="lbl">完全混合，没有单态矢表示</span>';
    }
    var th = Math.acos(Math.max(-1, Math.min(1, b.z / r)));
    var ph = Math.atan2(b.y, b.x);
    var c = Math.cos(th / 2), s = Math.sin(th / 2);
    var lp = (1 + r) / 2, lm = (1 - r) / 2;
    return '<span class="lbl">混合态 · 谱分解</span><br>' +
      "ρ = <b>" + lp.toFixed(3) + "</b> |ψ₊⟩⟨ψ₊| + <b>" + lm.toFixed(3) + "</b> |ψ₋⟩⟨ψ₋|<br>" +
      "|ψ₊⟩ = " + fmtC({ re: c, im: 0 }) + " |0⟩ + " +
      fmtC({ re: s * Math.cos(ph), im: s * Math.sin(ph) }) + " |1⟩<br>" +
      "|ψ₋⟩ = " + fmtC({ re: s, im: 0 }) + " |0⟩ + " +
      fmtC({ re: -c * Math.cos(ph), im: -c * Math.sin(ph) }) + " |1⟩";
  }

  function relaxReportHTML() {
    var t1 = state.relax.t1;
    var t2 = state.relax.t2;
    var inv = 1 / t2 - 1 / (2 * t1);
    var tphi = inv > 0 ? 1 / inv : Infinity;
    var idle = relaxIdle();
    var t = state.demo.t;
    var p1 = Math.exp(-t / t1);
    var coh = Math.exp(-t / t2);
    var rows = function (pairs) {
      return pairs.map(function (p) {
        return "<dt>" + p[0] + "</dt><dd>" + p[1] + "</dd>";
      }).join("");
    };
    var html = "";
    html += "<h3>参数与派生</h3><dl>" + rows([
      ["T₁", t1.toFixed(1) + " μs"],
      ["T₂", t2.toFixed(1) + " μs"],
      ["Tφ", (Number.isFinite(tphi) ? tphi.toFixed(1) : "∞") + " μs"],
      ["2T₁ 上限", (2 * t1).toFixed(1) + " μs"],
    ]) + "</dl>";
    html += "<h3>特征时间</h3><dl>" + rows([
      ["半衰 T₁ln2", (t1 * Math.LN2).toFixed(1) + " μs"],
      ["半衰 T₂ln2", (t2 * Math.LN2).toFixed(1) + " μs"],
      ["1/e 点", t1.toFixed(1) + " / " + t2.toFixed(1) + " μs"],
      ["95% 衰减", (3 * t1).toFixed(1) + " μs"],
    ]) + "</dl>";
    var db = Q.blochFromRho(demoDensity(t));
    var dr = Math.hypot(db.x, db.y, db.z);
    html += "<h3>当前演示</h3><dl>" + rows([
      ["对象", state.demo.mode === "t1" ? "|1⟩ → T₁" : "|+⟩ → T₂"],
      ["时刻 t", t.toFixed(1) + " μs"],
      ["P₁ 剩余", (p1 * 100).toFixed(1) + "%"],
      ["相干剩余", (coh * 100).toFixed(1) + "%"],
      ["|r|", dr.toFixed(3)],
      ["纯度", ((1 + dr * dr) / 2).toFixed(3)],
    ]) + "</dl>";
    html += "<h3>电路与一致性</h3><dl>" + rows([
      ["T₁ 模块累计", idle.t1.toFixed(0) + " μs"],
      ["T₂ 模块累计", idle.t2.toFixed(0) + " μs"],
      ["T₂ ≤ 2T₁", t2 <= 2 * t1 + 1e-9 ? '<span class="ok">✓</span>' : '<span class="warn">✕</span>'],
      ["T₂ / 2T₁", (t2 / (2 * t1)).toFixed(3)],
    ]) + "</dl>";
    html += '<p class="note">曲线固定从 |1⟩ / |+⟩ 出发；T₂ 模式叠加了 T₁ 与纯退相位两部分，所以相干按 e^{−t/T₂} 衰减。加入电路时使用上面的等待 τ。</p>';
    return html;
  }

  function drawRelaxCurve() {
    var canvas = $("relax-curve");
    if (!canvas) return;
    var rect = canvas.getBoundingClientRect();
    if (rect.width < 40 || rect.height < 40) return;
    var ctx = canvas.getContext("2d");
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var w = Math.round(rect.width);
    var h = Math.round(rect.height);
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    var t1 = state.relax.t1;
    var t2 = state.relax.t2;
    var tmax = RELAX_TMAX;
    var pad = { l: 46, r: 14, t: 16, b: 28 };
    var X = function (t) { return pad.l + (w - pad.l - pad.r) * t / tmax; };
    var Y = function (p) { return h - pad.b - (h - pad.t - pad.b) * p; };

    ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = "#7f92b0";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (var i = 0; i <= 4; i++) {
      var v = i / 4;
      var y = Y(v);
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(w - pad.r, y);
      ctx.strokeStyle = "rgba(96,132,178,0.14)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillText(v.toFixed(2), pad.l - 6, y);
    }
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (var j = 0; j <= 5; j++) {
      var tt = tmax * j / 5;
      var x = X(tt);
      ctx.beginPath();
      ctx.moveTo(x, h - pad.b);
      ctx.lineTo(x, h - pad.b + 3);
      ctx.stroke();
      ctx.fillText(tt.toFixed(0), x, h - pad.b + 6);
    }
    ctx.textAlign = "left";
    ctx.fillStyle = "rgba(127,146,176,0.75)";
    ctx.fillText("τ (μs) · 固定 0–500", w - pad.r - 92, h - pad.b + 15);
    ctx.save();
    ctx.translate(12, pad.t + (h - pad.t - pad.b) / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("P₁ / 相干", 0, 0);
    ctx.restore();

    ctx.beginPath();
    ctx.moveTo(pad.l, Y(Math.exp(-1)));
    ctx.lineTo(w - pad.r, Y(Math.exp(-1)));
    ctx.strokeStyle = "rgba(255,181,69,0.4)";
    ctx.setLineDash([4, 4]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "rgba(255,181,69,0.8)";
    ctx.textAlign = "right";
    ctx.textBaseline = "bottom";
    ctx.fillText("1/e", w - pad.r, Y(Math.exp(-1)) - 2);

    var curve = function (color, tau, active) {
      ctx.beginPath();
      for (var k = 0; k <= 180; k++) {
        var xx = tmax * k / 180;
        var yy = Math.exp(-xx / tau);
        if (k === 0) ctx.moveTo(X(xx), Y(yy)); else ctx.lineTo(X(xx), Y(yy));
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = active ? 2.3 : 1.4;
      ctx.globalAlpha = active ? 1 : 0.5;
      ctx.stroke();
      ctx.globalAlpha = 1;
    };
    curve("#3be0cf", t1, state.demo.mode === "t1");
    curve("#a78bfa", t2, state.demo.mode === "t2");

    var vline = function (tau, color, label) {
      var x = X(tau);
      ctx.beginPath();
      ctx.moveTo(x, pad.t);
      ctx.lineTo(x, h - pad.b);
      ctx.strokeStyle = color;
      ctx.setLineDash([3, 4]);
      ctx.globalAlpha = 0.45;
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.setLineDash([]);
      ctx.fillStyle = color;
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.fillText(label, x + 3, pad.t + 2);
    };
    vline(t1, "#3be0cf", "T₁");
    vline(t2, "#a78bfa", "T₂");

    // 加入电路的等待 τ
    if (state.tau > 0) {
      var xt = X(state.tau);
      ctx.beginPath();
      ctx.moveTo(xt, pad.t);
      ctx.lineTo(xt, h - pad.b);
      ctx.strokeStyle = "#ffb545";
      ctx.setLineDash([5, 4]);
      ctx.globalAlpha = 0.7;
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.setLineDash([]);
      ctx.fillStyle = "#ffb545";
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.fillText("τ " + state.tau.toFixed(0), xt + 3, pad.t + 14);
    }

    // 播放游标
    var t = state.demo.t;
    var xd = X(t);
    ctx.beginPath();
    ctx.moveTo(xd, pad.t);
    ctx.lineTo(xd, h - pad.b);
    ctx.strokeStyle = "rgba(233,240,255,0.85)";
    ctx.lineWidth = 1;
    ctx.stroke();
    var yv = state.demo.mode === "t1" ? Math.exp(-t / t1) : Math.exp(-t / t2);
    ctx.beginPath();
    ctx.arc(xd, Y(yv), 4.6, 0, Math.PI * 2);
    ctx.fillStyle = "#e9f0ff";
    ctx.fill();
    ctx.strokeStyle = "#0b1322";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = "#e9f0ff";
    ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
    ctx.textAlign = xd > w - 90 ? "right" : "left";
    ctx.textBaseline = "top";
    ctx.fillText("t=" + t.toFixed(1), xd + (xd > w - 90 ? -5 : 5), pad.t + 2);

    ctx.font = "9.5px 'Segoe UI', 'Microsoft YaHei', sans-serif";
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    var lx = w - 190;
    var ly = pad.t + 8;
    ctx.strokeStyle = "#3be0cf";
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(lx + 14, ly); ctx.stroke();
    ctx.fillStyle = "#9fb2c8";
    ctx.fillText("T₁ 布居", lx + 19, ly);
    ctx.strokeStyle = "#a78bfa";
    ctx.beginPath(); ctx.moveTo(lx + 64, ly); ctx.lineTo(lx + 78, ly); ctx.stroke();
    ctx.fillText("T₂ 相干", lx + 83, ly);
  }

  function renderRelaxLab() {
    drawRelaxCurve();
    var rho = demoDensity(state.demo.t);
    var cur = Q.blochFromRho(rho);
    var start = state.demo.mode === "t1" ? { x: 0, y: 0, z: -1 } : { x: 1, y: 0, z: 0 };
    var traj = [];
    for (var k = 0; k <= 32; k++) {
      var f = k / 32;
      traj.push({
        t: f,
        x: start.x + (cur.x - start.x) * f,
        y: start.y + (cur.y - start.y) * f,
        z: start.z + (cur.z - start.z) * f,
      });
    }
    if (relaxBall) {
      relaxBall.setState({
        trajectory: traj, sampleTrajectory: [], current: cur, start: start,
        idealEnd: null, idealLabel: "", measuredZ: null, tomog: null,
        showSample: false, modelDemo: false, t: 1,
      });
      relaxBall.draw();
    }
    var m = $("relax-matrix");
    var s = $("relax-state");
    if (m) m.innerHTML = matrixHTML(rho);
    if (s) s.innerHTML = stateHTML(rho);
    if (state.demo.active) renderDemoMainBall(cur, start, traj);
    var host = $("relax-report");
    if (host) host.innerHTML = relaxReportHTML();
  }

  function renderDemoMainBall(cur, start, traj) {
    if (!ball) return;
    ball.setState({
      trajectory: traj, sampleTrajectory: [], current: cur, start: start,
      idealEnd: null, idealLabel: "", measuredZ: null, tomog: null,
      showSample: false, modelDemo: false, t: 1,
    });
    ball.draw();
    var a = angleOf(cur);
    var r = Math.hypot(cur.x, cur.y, cur.z);
    $("ball-step").textContent = "弛豫演示 · " + state.demo.t.toFixed(1) + " μs";
    $("ball-readout").innerHTML =
      '<span>θ <b>' + (a.theta == null ? "—" : a.theta.toFixed(1) + "°") + "</b></span>" +
      '<span>φ <b>' + (a.phi == null ? "—" : a.phi.toFixed(1) + "°") + "</b></span>" +
      '<span>P(|1⟩) <b class="accent">' + ((1 - cur.z) / 2 * 100).toFixed(1) + "%</b></span>" +
      '<span>|r| <b>' + r.toFixed(3) + "</b></span>" +
      '<span>纯度 <b>' + ((1 + r * r) / 2).toFixed(3) + "</b></span>";
  }

  function gateLabel(g) {
    var meta = C.GATES[g.id];
    if (!meta) return g.id;
    return meta.label + (meta.angle ? "(" + C.fmtAngle(g.angle) + "°)" : "");
  }

  function renderCircuit() {
    var host = $("circuit");
    host.replaceChildren();
    host.classList.toggle("empty", state.gates.length === 0);
    var idle = state.gates.reduce(function (a, g) {
      var m = C.GATES[g.id];
      return a + (m && m.relax ? Number(g.duration) || 0 : 0);
    }, 0);
    $("circuit-count").textContent = state.gates.length + " 门" + (idle > 0 ? " · 空闲 " + idle.toFixed(0) + " μs" : "");

    if (!state.gates.length) {
      var ph = document.createElement("div");
      ph.className = "circuit-placeholder";
      ph.textContent = "把门拖到这里；点击门库只预览单门";
      host.append(ph);
      return;
    }

    state.gates.forEach(function (g, i) {
      var node = document.createElement("div");
      node.className = "circuit-node";
      if (i > 0) {
        var arrow = document.createElement("span");
        arrow.className = "wire-arrow";
        arrow.textContent = "→";
        node.append(arrow);
      }
      node.append(gateCard(g, i));
      host.append(node);
    });

    var tail = document.createElement("span");
    tail.className = "wire-arrow";
    tail.textContent = "→";
    host.append(tail);
    var out = document.createElement("div");
    out.className = "gate-card";
    out.style.cursor = "default";
    out.style.borderStyle = "dashed";
    out.innerHTML = '<span class="g-name" style="font-size:12px;color:#7f92b0">读出</span>' +
      '<span class="s-vals" style="font-size:9.5px">P₁ ' +
      ((state.preview ? steps[steps.length - 1] : currentStep()).p1 * 100).toFixed(1) + '%</span>';
    host.append(out);
  }

  function gateCard(g, i) {
    var meta = C.GATES[g.id];
    var el = document.createElement("div");
    el.className = "gate-card" + (meta.relax ? " relax" : meta.noise ? " noise" : "") +
      (!state.preview && state.selected === i + 1 ? " selected" : "");
    el.draggable = true;
    el.dataset.index = String(i);

    var idx = document.createElement("span");
    idx.className = "g-index";
    idx.textContent = String(i + 1);
    el.append(idx);

    var rm = document.createElement("button");
    rm.className = "remove";
    rm.title = "移除";
    rm.textContent = "×";
    rm.addEventListener("click", function (e) {
      e.stopPropagation();
      removeGate(i);
    });
    el.append(rm);

    var name = document.createElement("span");
    name.className = "g-name";
    name.textContent = meta.label;
    el.append(name);

    if (meta.angle) {
      var inp = document.createElement("input");
      inp.type = "number";
      inp.min = "-360";
      inp.max = "360";
      inp.step = "1";
      inp.value = String(g.angle);
      inp.title = "旋转角度（度）";
      inp.addEventListener("click", function (e) { e.stopPropagation(); });
      inp.addEventListener("change", function () {
        g.angle = Math.max(-360, Math.min(360, Number(inp.value) || 0));
        inp.value = String(g.angle);
        exitPreview(false);
        render();
      });
      el.append(inp);
    } else if (meta.relax) {
      var dur = document.createElement("input");
      dur.type = "number";
      dur.min = "0";
      dur.max = "500";
      dur.step = "1";
      dur.value = String(g.duration);
      dur.title = "弛豫时长（μs）";
      dur.addEventListener("click", function (e) { e.stopPropagation(); });
      dur.addEventListener("change", function () {
        g.duration = Math.max(0, Math.min(Number(dur.max) || 500, Number(dur.value) || 0));
        dur.value = String(g.duration);
        exitPreview(false);
        render();
      });
      el.append(dur);
      var unit = document.createElement("span");
      unit.className = "g-unit";
      unit.textContent = "μs";
      el.append(unit);
    } else if (meta.prob) {
      var pr = document.createElement("input");
      pr.type = "number";
      pr.min = "0";
      pr.max = "100";
      pr.step = "1";
      pr.value = String(g.prob);
      pr.title = "错误概率（%）";
      pr.addEventListener("click", function (e) { e.stopPropagation(); });
      pr.addEventListener("change", function () {
        g.prob = Math.max(0, Math.min(100, Number(pr.value) || 0));
        exitPreview(false);
        render();
      });
      el.append(pr);
      var pct = document.createElement("span");
      pct.className = "g-unit";
      pct.textContent = "%";
      el.append(pct);
    }

    el.addEventListener("click", function () {
      state.demo.active = false;
      if (state.preview) exitPreview(false);
      state.anim = null;
      state.selected = i + 1;
      render();
    });
    el.addEventListener("dragstart", function (e) {
      dragPayload = { type: "move", from: i };
      el.classList.add("dragging");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", "move:" + i);
    });
    el.addEventListener("dragend", function () {
      el.classList.remove("dragging");
      dragPayload = null;
      dropIndex = null;
    });
    return el;
  }

  function renderSteps() {
    var host = $("steps");
    host.replaceChildren();
    $("steps-title").textContent = state.preview ? "预览结果" : "每一步的结果";
    steps.forEach(function (s, i) {
      var card = document.createElement("button");
      card.className = "step-card" + (i === state.selected ? " active" : "");
      var prev = steps[i - 1];
      var same = prev && Math.hypot(
        s.bloch.x - prev.bloch.x, s.bloch.y - prev.bloch.y, s.bloch.z - prev.bloch.z) < 1e-9;
      var relaxGate = s.gateId === "t1" || s.gateId === "t2";
      var noiseGate = C.GATES[s.gateId] && C.GATES[s.gateId].noise;
      var note = !same ? "" : relaxGate
        ? '<span class="s-note">这个态在弛豫模块下不变</span>'
        : noiseGate
          ? '<span class="s-note">这个态在该噪声信道下不变</span>'
          : '<span class="s-note">球面位置未变（相位门 · 全局相位不可见）</span>';
      card.innerHTML =
        '<span class="s-head"><span class="s-idx">步 ' + i + '</span>' +
        '<span class="s-name">' + s.label + "</span></span>" +
        '<span class="s-vals">x <b>' + fmt(s.bloch.x) + "</b> · y <b>" + fmt(s.bloch.y) +
        "</b> · z <b>" + fmt(s.bloch.z) + "</b><br>" +
        "P₁ <b>" + (s.p1 * 100).toFixed(1) + "%</b> · |r| <b>" + s.blochLength.toFixed(3) +
        "</b> · 相干 <b>" + s.coherence.toFixed(3) + "</b><br>纯度 <b>" + s.purity.toFixed(3) + "</b></span>" +
        note;
      card.addEventListener("click", function () {
        clearTimeout(timer);
        state.playing = false;
        $("btn-play").textContent = "播放";
        state.anim = { step: i, t: 1 };
        state.selected = i;
        render();
      });
      host.append(card);
    });
  }

  /* ------------------------------------------------------------ 门库 */

  function buildLibrary() {
    var host = $("library");
    var groups = ["Pauli", "Clifford", "相位", "旋转", "噪声", "其他"];
    groups.forEach(function (group) {
      var ids = Object.keys(C.GATES).filter(function (id) { return C.GATES[id].group === group; });
      if (!ids.length) return;
      var row = document.createElement("div");
      row.className = "gate-group";
      var label = document.createElement("span");
      label.textContent = group;
      row.append(label);
      ids.forEach(function (id) {
        var meta = C.GATES[id];
        var chip = document.createElement("button");
        chip.className = "gate-chip";
        chip.draggable = true;
        chip.dataset.gate = id;
        chip.title = meta.tip + " · 点击预览 / 拖入电路";
        chip.innerHTML = meta.label + (meta.angle ? '<span class="g-sub">' + meta.defaultAngle + "°</span>" : "");
        chip.addEventListener("dragstart", function (e) {
          dragPayload = { type: "add", id: id };
          e.dataTransfer.effectAllowed = "copy";
          e.dataTransfer.setData("text/plain", "add:" + id);
        });
        chip.addEventListener("click", function () {
          previewGate(id);
        });
        row.append(chip);
      });
      host.append(row);
    });
  }

  function highlightLibrary(id) {
    Array.prototype.forEach.call(document.querySelectorAll(".gate-chip"), function (b) {
      b.classList.toggle("active", id != null && b.dataset.gate === id);
    });
  }

  function previewGate(id) {
    stopPlay();
    cancelAnimationFrame(animRaf);
    state.demo.active = false;
    var meta = C.GATES[id];
    if (!meta) return;
    state.preview = {
      id: id,
      angle: meta.angle ? meta.defaultAngle : 0,
      duration: meta.relax ? meta.defaultDuration : 0,
      prob: meta.noise ? meta.defaultProb : 0,
    };
    state.selected = 1;
    state.anim = null;
    highlightLibrary(id);
    exitPreviewUI(true);
    animateStep(1, 520);
  }

  function exitPreview(doRender) {
    cancelAnimationFrame(animRaf);
    state.preview = null;
    state.anim = null;
    highlightLibrary(null);
    exitPreviewUI(false);
    if (doRender !== false) render();
  }

  function exitPreviewUI(show) {
    $("btn-exit-preview").hidden = !show;
    $("btn-add-preview").hidden = !show;
    $("hint-library").textContent = show
      ? "预览中：点击其他门切换，拖到电路才加入"
      : "点击预览单门，拖入电路才加入";
  }

  /* ------------------------------------------------------------ 门操作 */

  function addGate(id, at, duration) {
    var meta = C.GATES[id];
    if (!meta) return;
    if (state.gates.length >= 256) { toast("单条电路最多 256 步"); return; }
    state.demo.active = false;
    exitPreview(false);
    var gate = { id: id, angle: meta.angle ? meta.defaultAngle : 0 };
    if (meta.relax) gate.duration = duration != null ? Math.max(0, Number(duration) || 0) : meta.defaultDuration;
    if (meta.noise) gate.prob = meta.defaultProb;
    if (at == null || at >= state.gates.length) {
      state.gates.push(gate);
      state.selected = state.gates.length;
    } else {
      state.gates.splice(at, 0, gate);
      state.selected = at + 1;
    }
    animateStep(state.selected, 480);
    toast("已加入 " + meta.label);
  }

  function removeGate(i) {
    exitPreview(false);
    state.gates.splice(i, 1);
    state.selected = Math.min(state.selected, state.gates.length);
    if (state.selected < 0) state.selected = 0;
    render();
  }

  /* ------------------------------------------------------------ 动画 */

  function animateStep(step, duration) {
    cancelAnimationFrame(animRaf);
    state.anim = { step: step, t: 0 };
    var t0 = performance.now();
    render();
    function tick(now) {
      var t = Math.min(1, (now - t0) / (duration || 460));
      state.anim = { step: step, t: t };
      renderFrame();
      if (t < 1) animRaf = requestAnimationFrame(tick);
    }
    animRaf = requestAnimationFrame(tick);
  }

  /* ------------------------------------------------------------ 拖放 */

  function bindDrop() {
    var host = $("circuit");
    host.addEventListener("dragover", function (e) {
      if (!dragPayload) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = dragPayload.type === "add" ? "copy" : "move";
      var card = e.target.closest ? e.target.closest(".gate-card") : null;
      if (card && card.dataset.index != null) {
        var rect = card.getBoundingClientRect();
        var i = Number(card.dataset.index);
        dropIndex = e.clientX < rect.left + rect.width / 2 ? i : i + 1;
      } else {
        dropIndex = state.gates.length;
      }
      markDrop();
    });
    host.addEventListener("dragleave", function (e) {
      if (!host.contains(e.relatedTarget)) clearDrop();
    });
    host.addEventListener("drop", function (e) {
      if (!dragPayload) return;
      e.preventDefault();
      applyDrop();
    });
  }

  function markDrop() {
    Array.prototype.forEach.call(document.querySelectorAll(".gate-card"), function (el) {
      el.style.outline = "";
    });
    if (dropIndex == null || dropIndex >= state.gates.length) return;
    var target = document.querySelector('.gate-card[data-index="' + dropIndex + '"]');
    if (target) target.style.outline = "2px solid #ffb545";
  }

  function clearDrop() {
    dropIndex = null;
    Array.prototype.forEach.call(document.querySelectorAll(".gate-card"), function (el) {
      el.style.outline = "";
    });
  }

  function applyDrop() {
    var at = dropIndex == null ? state.gates.length : dropIndex;
    if (dragPayload.type === "add") {
      var id = dragPayload.id;
      dragPayload = null;
      dropIndex = null;
      addGate(id, at);
      return;
    }
    exitPreview(false);
    var from = dragPayload.from;
    var item = state.gates.splice(from, 1)[0];
    if (from < at) at -= 1;
    state.gates.splice(Math.max(0, Math.min(state.gates.length, at)), 0, item);
    state.selected = Math.min(at + 1, state.gates.length);
    dragPayload = null;
    dropIndex = null;
    render();
  }

  /* ------------------------------------------------------------ 拨盘 */

  function initDial() {
    dial = $("dial");
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    dial.width = Math.round(dialPx * dpr);
    dial.height = Math.round(dialPx * dpr);
    dial.style.width = dialPx + "px";
    dial.style.height = dialPx + "px";
    dialCtx = dial.getContext("2d");
    dialCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawDial();
    var dragging = false;
    function update(e) {
      var rect = dial.getBoundingClientRect();
      var cx = rect.left + rect.width / 2;
      var cy = rect.top + rect.height / 2;
      var R = rect.width / 2 - 16;
      var dx = e.clientX - cx;
      var dy = e.clientY - cy;
      var dist = Math.min(1, Math.hypot(dx, dy) / R);
      var theta = Math.round(dist * 180);
      var phi = state.initial.phi;
      if (dist > 0.02) phi = Math.round((Math.atan2(-dy, dx) * 180 / Math.PI + 360) % 360);
      setInitial(theta, phi, state.initial.blochLength, true);
    }
    dial.addEventListener("pointerdown", function (e) {
      dragging = true;
      try { dial.setPointerCapture(e.pointerId); } catch (err) { /* 合成事件没有活动指针 */ }
      update(e);
    });
    dial.addEventListener("pointermove", function (e) {
      if (dragging) update(e);
    });
    function up(e) {
      dragging = false;
      try { dial.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
    }
    dial.addEventListener("pointerup", up);
    dial.addEventListener("pointercancel", up);
  }

  function drawDial() {
    if (!dialCtx) return;
    var S = dialPx, cx = S / 2, cy = S / 2, R = S / 2 - 16;
    var ctx = dialCtx;
    ctx.clearRect(0, 0, S, S);

    var g = ctx.createRadialGradient(cx - R * 0.4, cy - R * 0.4, R * 0.1, cx, cy, R * 1.1);
    g.addColorStop(0, "rgba(30, 56, 92, 0.55)");
    g.addColorStop(1, "rgba(6, 12, 22, 0.75)");
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.fillStyle = g;
    ctx.fill();
    ctx.strokeStyle = "rgba(120, 170, 220, 0.35)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(cx, cy, R / 2, 0, Math.PI * 2);
    ctx.setLineDash([3, 4]);
    ctx.strokeStyle = "rgba(120, 170, 220, 0.25)";
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.strokeStyle = "rgba(120, 170, 220, 0.18)";
    ctx.beginPath();
    ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy);
    ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R);
    ctx.stroke();

    ctx.font = "9px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = "rgba(127, 146, 176, 0.8)";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("|0⟩", cx, cy - R - 7);
    ctx.fillText("|1⟩", cx, cy + R + 7);
    ctx.fillText("φ=0", cx + R + 11, cy);
    ctx.fillText("φ=180", cx - R - 14, cy);
    ctx.fillText("φ=90", cx, cy - R / 2 - 6);
    ctx.fillText("φ=270", cx, cy + R / 2 + 6);

    var theta = state.initial.theta * Math.PI / 180;
    var phi = state.initial.phi * Math.PI / 180;
    var rr = (theta / Math.PI) * R;
    var px = cx + rr * Math.cos(phi);
    var py = cy - rr * Math.sin(phi);

    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(px, py);
    ctx.strokeStyle = "rgba(59, 224, 207, 0.5)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(px, py, 6.5, 0, Math.PI * 2);
    ctx.fillStyle = "#3be0cf";
    ctx.fill();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = "#06212a";
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(cx, cy, 2.5, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(180, 200, 225, 0.7)";
    ctx.fill();

    ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = "rgba(190, 210, 235, 0.8)";
    ctx.textAlign = "left";
    ctx.fillText("θ=" + Math.round(state.initial.theta) + "°  φ=" + Math.round(state.initial.phi) + "°", 8, S - 8);
  }

  /* ------------------------------------------------------------ 初态 */

  function setInitial(theta, phi, blochLength, fromDial) {
    cancelAnimationFrame(animRaf);
    state.demo.active = false;
    state.initial.theta = Math.max(0, Math.min(180, theta));
    state.initial.phi = ((phi % 360) + 360) % 360;
    state.initial.blochLength = Math.max(0, Math.min(1, blochLength));
    $("in-theta").value = String(Math.round(state.initial.theta));
    $("in-phi").value = String(Math.round(state.initial.phi));
    $("in-r").value = String(state.initial.blochLength);
    $("out-theta").textContent = Math.round(state.initial.theta) + "°";
    $("out-phi").textContent = Math.round(state.initial.phi) + "°";
    $("out-r").textContent = state.initial.blochLength.toFixed(2);
    if (state.preview) {
      state.selected = 1;
      state.anim = { step: 1, t: 1 };
    } else {
      state.selected = 0;
      state.anim = null;
    }
    render();
    drawDial();
    updatePresetHighlight();
  }

  function updatePresetHighlight() {
    var cur = state.initial;
    Array.prototype.forEach.call(document.querySelectorAll(".preset-row button"), function (b) {
      var p = C.PRESETS.find(function (x) { return x.id === b.dataset.preset; });
      var active = p && Math.abs(p.theta - cur.theta) < 0.5
        && Math.abs(((p.phi - cur.phi) % 360 + 360) % 360) < 0.5
        && Math.abs(p.blochLength - cur.blochLength) < 0.01;
      b.classList.toggle("active", !!active);
    });
  }

  function buildPresets() {
    var host = $("presets");
    C.PRESETS.forEach(function (p) {
      var b = document.createElement("button");
      b.dataset.preset = p.id;
      b.textContent = p.label;
      b.addEventListener("click", function () {
        setInitial(p.theta, p.phi, p.blochLength);
        toast("已设为 " + p.label);
      });
      host.append(b);
    });
  }

  /* ------------------------------------------------------------ 播放 */

  function play() {
    if (state.playing) { stopPlay(); return; }
    if (state.preview) { animateStep(1, 700); return; }
    if (steps.length < 2) { toast("先把门拖进电路"); return; }
    state.playing = true;
    $("btn-play").textContent = "暂停";
    state.selected = 0;
    state.anim = null;
    render();
    var i = 0;
    clearInterval(timer);
    timer = setInterval(function () {
      i += 1;
      if (i >= steps.length) { stopPlay(); return; }
      state.selected = i;
      animateStep(i, 430);
    }, 540);
  }

  function stopPlay() {
    state.playing = false;
    clearInterval(timer);
    $("btn-play").textContent = "播放";
  }

  /* ------------------------------------------------------------ 冻结布局 */

  function readRelaxParams(source) {
    var t1 = Math.max(10, Math.min(200, Math.round(Number($("rl-t1").value) || 75)));
    var t2 = Math.max(5, Math.min(150, Number($("rl-t2").value) || 42.9));
    if (source === "t1") {
      t1 = Math.max(Math.ceil(t2 / 2), t1);
    } else if (source === "t2") {
      t2 = Math.min(2 * t1, t2);
    } else {
      t1 = Math.max(Math.ceil(t2 / 2), t1);
      t2 = Math.min(2 * t1, t2);
    }
    state.relax.t1 = t1;
    state.relax.t2 = t2;
    $("rl-t1").value = String(t1);
    $("rl-t1-range").value = String(t1);
    $("rl-t2").value = t2.toFixed(1);
    $("rl-t2-range").value = t2.toFixed(1);
    state.demo.t = Math.min(state.demo.t, demoMax());
    renderRelaxLab();
  }

  function readTau() {
    var v = Math.max(0, Math.min(500, Number($("rl-tau").value) || 0));
    state.tau = v;
    $("rl-tau").value = v.toFixed(0);
    $("rl-tau-range").value = v.toFixed(0);
    drawRelaxCurve();
  }

  var relaxRaf = null;
  function toggleRelaxDemo() {
    if (state.demo.playing) { stopRelaxDemo(); return; }
    state.demo.playing = true;
    state.demo.active = true;
    state.demo.t = 0;
    $("rl-play").textContent = "暂停";
    var t0 = performance.now();
    var total = 4500;
    var max = demoMax();
    function tick() {
      var f = Math.min(1, (performance.now() - t0) / total);
      state.demo.t = max * f;
      renderRelaxLab();
      if (f < 1) {
        relaxRaf = requestAnimationFrame(tick);
      } else {
        stopRelaxDemo();
      }
    }
    relaxRaf = requestAnimationFrame(tick);
  }

  function stopRelaxDemo() {
    state.demo.playing = false;
    cancelAnimationFrame(relaxRaf);
    $("rl-play").textContent = "播放";
  }

  function updatePinPosition() {
    if (!document.body.classList.contains("pinned")) return;
    var shell = document.querySelector(".cq-shell");
    if (!shell) return;
    var rect = shell.getBoundingClientRect();
    var pad = parseFloat(getComputedStyle(shell).paddingLeft) || 0;
    var side = document.querySelector(".cq-side");
    if (side) side.style.setProperty("--pin-left", (rect.left + pad) + "px");
  }

  function togglePin() {
    var on = document.body.classList.toggle("pinned");
    var btn = $("btn-pin");
    btn.classList.toggle("active", on);
    btn.textContent = on ? "取消冻结" : "冻结球与初始态";
    if (on) updatePinPosition();
    requestAnimationFrame(function () {
      if (ball) ball.draw();
      drawDial();
    });
  }

  /* ------------------------------------------------------------ 绑定 */

  function bind() {
    $("in-theta").addEventListener("input", function () {
      setInitial(Number(this.value), state.initial.phi, state.initial.blochLength);
    });
    $("in-phi").addEventListener("input", function () {
      setInitial(state.initial.theta, Number(this.value), state.initial.blochLength);
    });
    $("in-r").addEventListener("input", function () {
      setInitial(state.initial.theta, state.initial.phi, Number(this.value));
    });
    $("btn-play").addEventListener("click", play);
    $("btn-clear").addEventListener("click", function () {
      stopPlay();
      cancelAnimationFrame(animRaf);
      exitPreview(false);
      state.gates = [];
      state.selected = 0;
      state.anim = null;
      render();
      toast("电路已清空");
    });
    $("btn-exit-preview").addEventListener("click", function () {
      exitPreview(true);
    });
    $("btn-pin").addEventListener("click", togglePin);
    $("rl-t1").addEventListener("input", function () { $("rl-t1-range").value = this.value; readRelaxParams("t1"); });
    $("rl-t1-range").addEventListener("input", function () { $("rl-t1").value = this.value; readRelaxParams("t1"); });
    $("rl-t2").addEventListener("input", function () { $("rl-t2-range").value = this.value; readRelaxParams("t2"); });
    $("rl-t2-range").addEventListener("input", function () { $("rl-t2").value = this.value; readRelaxParams("t2"); });
    $("rl-tau").addEventListener("input", function () { $("rl-tau-range").value = this.value; readTau(); });
    $("rl-tau-range").addEventListener("input", function () { $("rl-tau").value = this.value; readTau(); });
    $("rl-play").addEventListener("click", toggleRelaxDemo);
    $("rl-add-t1").addEventListener("click", function () { addGate("t1", null, state.tau); });
    $("rl-add-t2").addEventListener("click", function () { addGate("t2", null, state.tau); });
    $("relax-tabs").addEventListener("click", function (e) {
      var b = e.target.closest("button[data-demo]");
      if (!b) return;
      state.demo.mode = b.dataset.demo;
      Array.prototype.forEach.call(this.querySelectorAll("button"), function (x) {
        x.classList.toggle("active", x === b);
      });
      state.demo.t = Math.min(state.demo.t, demoMax());
      renderRelaxLab();
    });
    window.addEventListener("resize", function () {
      updatePinPosition();
      if (ball) { ball.resize(); ball.draw(); }
      drawDial();
      renderRelaxLab();
    });
  }

  function restoreCircuit(saved) {
    if (saved.page !== 'circuit' || saved.scene !== 'circuit' || !Array.isArray(saved.circuit) || saved.circuit.length > 256)
      throw Error('无效的电路快照');
    const p = saved.parameters, pos = saved.cursor || {};
    function value(n, lo, hi) {
      if (!Number.isFinite(n) || n < lo || n > hi) throw Error('电路快照参数超出范围');
      return n;
    }
    const theta=value(p.initial.theta,0,180), phi=value(p.initial.phi,0,360), length=value(p.initial.blochLength,0,1);
    const t1=value(p.relax.t1,10,200), t2=value(p.relax.t2,5,Math.min(150,2*t1)), tau=value(p.tau,0,500);
    function gate(g) {
      if (!g || !Object.hasOwn(C.GATES,g.id)) throw Error('电路包含未知门');
      const meta=C.GATES[g.id], clean={id:g.id,angle:meta.angle ? value(g.angle,-360,360) : 0};
      if (meta.relax) clean.duration=value(g.duration,0,500);
      if (meta.noise) clean.prob=value(g.prob,0,100);
      return clean;
    }
    const gates=saved.circuit.map(gate), preview=p.preview ? gate(p.preview) : null;
    const index=value(pos.selected ?? 0,0,preview ? 1 : gates.length);
    const frac=value(pos.fraction ?? 1,0,1), demoMode=p.demoMode || 't1';
    if (!Number.isInteger(index) || !['t1','t2'].includes(demoMode)) throw Error('电路游标无效');
    const demoTime=value(pos.demoTime ?? 0,0,500);
    stopPlay(); stopRelaxDemo(); exitPreview(false);
    state.gates=gates; state.demo.mode=demoMode; state.demo.t=demoTime;
    $("rl-t1").value=String(t1); $("rl-t2").value=String(t2); readRelaxParams();
    $("rl-tau").value=String(tau); readTau(); setInitial(theta,phi,length);
    state.preview=preview; state.selected=index; state.anim={step:index,t:frac};
    state.demo.active=Boolean(pos.demoActive);
    document.querySelectorAll('#relax-tabs [data-demo]').forEach(b=>b.classList.toggle('active',b.dataset.demo===demoMode));
    highlightLibrary(preview ? preview.id : null); exitPreviewUI(Boolean(preview)); render();
  }

  window.CircuitBench = {
    snapshot() {
      return {page:'circuit',scene:'circuit',parameters:{initial:{...state.initial},relax:{...state.relax},tau:state.tau,
        preview:state.preview ? {...state.preview}:null,demoMode:state.demo.mode},
        circuit:state.gates.map(g=>({...g})),cursor:{selected:state.selected,
          fraction:state.anim && state.anim.step===state.selected ? state.anim.t : 1,
          demoTime:state.demo.t,demoActive:Boolean(state.demo.active)}};
    },
    restore:restoreCircuit
  };

  function init() {
    $("btn-add-preview").addEventListener("click", function () {
      if (state.preview) addGate(state.preview.id);
    });
    buildPresets();
    buildLibrary();
    initDial();
    bind();
    bindDrop();
    ball = window.BlochView.create($("ball"));
    relaxBall = window.BlochView.create($("relax-ball"));
    state.gates = [{ id: "x", angle: 0 }, { id: "h", angle: 0 }];
    state.selected = 2;
    render();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();



















