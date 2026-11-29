/*!
 * ui/trace.js — 读出曲线（Canvas 2D）
 * P(|1⟩) vs 等待时间 τ；同时画实测点（误差棒）、拟合曲线、模型曲线。
 */
(function (root) {
  "use strict";

  var C = {
    grid: "rgba(96, 132, 178, 0.13)",
    axis: "rgba(120, 150, 190, 0.4)",
    text: "#7f92b0",
    meas: "#ff6b9d",
    fit: "#ffb545",
    model: "#3be0cf",
    cursor: "#ffb545",
    band: "rgba(255, 181, 69, 0.06)",
  };

  function create(canvas, opts) {
    var ctx = canvas.getContext("2d");
    var W = 0, H = 0, DPR = 1;
    var drag = false;
    var state = {
      taus: [],
      p1Meas: [],
      p1Model: [],
      sigma: [],
      fit: null,
      fitY: null,
      yIsZ: false,
      cursorTau: 0,
      source: "model",
      quantity: "T1",
    };
    var pad = { l: 42, r: 12, t: 14, b: 30 };

    function resize() {
      var rect = canvas.getBoundingClientRect();
      var w = Math.max(1, Math.round(rect.width));
      var h = Math.max(1, Math.round(rect.height));
      DPR = Math.min(2, root.devicePixelRatio || 1);
      if (canvas.width !== w * DPR || canvas.height !== h * DPR) {
        canvas.width = w * DPR;
        canvas.height = h * DPR;
      }
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
      W = w; H = h;
    }

    function xScale(t) {
      var tMax = state.taus.length ? state.taus[state.taus.length - 1] : 1;
      return pad.l + (W - pad.l - pad.r) * (t / Math.max(tMax, 1e-12));
    }
    function yScale(p) {
      return pad.t + (H - pad.t - pad.b) * (1 - Math.max(0, Math.min(1, p)));
    }
    function xInv(x) {
      var tMax = state.taus.length ? state.taus[state.taus.length - 1] : 1;
      return (x - pad.l) / Math.max(1, W - pad.l - pad.r) * tMax;
    }

    function drawGrid() {
      var tMax = state.taus.length ? state.taus[state.taus.length - 1] : 1;
      ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
      ctx.fillStyle = C.text;
      ctx.textBaseline = "middle";
      ctx.textAlign = "right";
      for (var i = 0; i <= 4; i++) {
        var v = i / 4;
        var y = yScale(v);
        ctx.beginPath();
        ctx.moveTo(pad.l, y);
        ctx.lineTo(W - pad.r, y);
        ctx.strokeStyle = C.grid;
        ctx.lineWidth = 1;
        ctx.stroke();
        ctx.fillText(v.toFixed(2), pad.l - 6, y);
      }
      // 0.5 参考线
      ctx.beginPath();
      ctx.moveTo(pad.l, yScale(0.5));
      ctx.lineTo(W - pad.r, yScale(0.5));
      ctx.strokeStyle = "rgba(120, 150, 190, 0.22)";
      ctx.setLineDash([3, 4]);
      ctx.stroke();
      ctx.setLineDash([]);

      // x 轴
      ctx.beginPath();
      ctx.moveTo(pad.l, H - pad.b);
      ctx.lineTo(W - pad.r, H - pad.b);
      ctx.strokeStyle = C.axis;
      ctx.stroke();
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      for (var j = 0; j <= 4; j++) {
        var xx = pad.l + (W - pad.l - pad.r) * j / 4;
        var tt = tMax * j / 4;
        ctx.beginPath();
        ctx.moveTo(xx, H - pad.b);
        ctx.lineTo(xx, H - pad.b + 3);
        ctx.stroke();
        ctx.fillText((tt * 1e6).toFixed(tt * 1e6 >= 10 ? 0 : 1), xx, H - pad.b + 6);
      }
      ctx.textAlign = "left";
      ctx.fillStyle = "rgba(127, 146, 176, 0.75)";
      ctx.fillText("τ (μs)", W - pad.r - 36, H - pad.b + 17);
      // y 轴标题
      ctx.save();
      ctx.translate(11, pad.t + (H - pad.t - pad.b) / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("P(|1⟩)", 0, 0);
      ctx.restore();
    }

    function drawModelCurve() {
      if (!state.p1Model || state.p1Model.length < 2) return;
      ctx.beginPath();
      for (var i = 0; i < state.taus.length; i++) {
        var x = xScale(state.taus[i]);
        var y = yScale(state.p1Model[i]);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = C.model;
      ctx.lineWidth = 1.2;
      ctx.globalAlpha = state.source === "record" ? 0.5 : 0.9;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    function drawFitCurve() {
      if (!state.fit || !state.fitY) return;
      ctx.beginPath();
      for (var i = 0; i < state.fitY.length; i++) {
        var v = state.fitY[i];
        var p = state.yIsZ ? (1 - v) / 2 : v;
        var x = xScale(state.taus[i]);
        var y = yScale(p);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.strokeStyle = C.fit;
      ctx.lineWidth = 1.4;
      ctx.setLineDash([5, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    function drawPoints() {
      if (state.source === "fit_only") return;
      var n = state.taus.length;
      var showBars = n <= 120;
      for (var i = 0; i < n; i++) {
        var x = xScale(state.taus[i]);
        var p = state.p1Meas[i];
        var y = yScale(p);
        var sig = state.sigma[i] || 0;
        if (showBars && sig > 0) {
          var y1 = yScale(p + sig);
          var y2 = yScale(p - sig);
          ctx.beginPath();
          ctx.moveTo(x, y1);
          ctx.lineTo(x, y2);
          ctx.strokeStyle = "rgba(255, 107, 157, 0.35)";
          ctx.lineWidth = 1;
          ctx.stroke();
        }
        ctx.beginPath();
        ctx.arc(x, y, n > 120 ? 1.5 : n > 45 ? 1.8 : 2.4, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255, 107, 157, 0.85)";
        ctx.fill();
      }
    }

    function drawCursor() {
      if (!state.taus.length) return;
      var x = xScale(state.cursorTau);
      ctx.beginPath();
      ctx.moveTo(x, pad.t);
      ctx.lineTo(x, H - pad.b);
      ctx.strokeStyle = "rgba(255, 181, 69, 0.55)";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.stroke();
      ctx.setLineDash([]);
      // 高亮当前点
      var idx = nearestIndex(state.cursorTau);
      if (idx >= 0 && state.source !== "fit_only") {
        var y = yScale(state.p1Meas[idx]);
        ctx.beginPath();
        ctx.arc(x, y, 5.6, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255, 181, 69, 0.18)";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(x, y, 3.2, 0, Math.PI * 2);
        ctx.fillStyle = C.cursor;
        ctx.fill();
        ctx.strokeStyle = "#1a1204";
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }

    function nearestIndex(t) {
      if (!state.taus.length) return -1;
      var best = 0, bd = Infinity;
      for (var i = 0; i < state.taus.length; i++) {
        var d = Math.abs(state.taus[i] - t);
        if (d < bd) { bd = d; best = i; }
      }
      return best;
    }

    function draw() {
      resize();
      ctx.clearRect(0, 0, W, H);
      drawGrid();
      drawModelCurve();
      drawFitCurve();
      drawPoints();
      drawCursor();
      if (state.source === "fit_only") {
        ctx.font = "10px 'Segoe UI', 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = "rgba(255, 181, 69, 0.8)";
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillText("仅拟合值 · 无原始扫描点", W / 2, pad.t + 4);
      }
    }

    function onDown(e) {
      drag = true;
      canvas.setPointerCapture(e.pointerId);
      handle(e);
    }
    function onMove(e) {
      if (drag) handle(e);
    }
    function handle(e) {
      var rect = canvas.getBoundingClientRect();
      var t = xInv(e.clientX - rect.left);
      t = Math.max(0, Math.min(state.taus[state.taus.length - 1] || 0, t));
      if (opts && opts.onScrub) opts.onScrub(t);
    }
    function onUp(e) {
      if (!drag) return;
      drag = false;
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
    }
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);

    return {
      setState: function (patch) {
        for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) state[k] = patch[k];
      },
      draw: draw,
      nearestIndex: function (t) { return nearestIndex(t); },
      yScale: yScale,
    };
  }

  root.TraceView = { create: create };
})(typeof window !== "undefined" ? window : this);
