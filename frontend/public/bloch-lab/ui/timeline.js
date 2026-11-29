/*!
 * ui/timeline.js — 脉冲时序图（Canvas 2D）
 * 段宽：等待段按真实时长比例，窄脉冲/读出给固定可视宽度。
 * 对外暴露 tToX / xToT，供"同一游标贯穿三视图"使用。
 */
(function (root) {
  "use strict";

  var C = {
    base: "rgba(110, 140, 180, 0.45)",
    wait: "rgba(90, 122, 165, 0.85)",
    label: "#7f92b0",
    labelHot: "#dbe6f6",
    cursor: "#ffb545",
    prep: "#ffb545",
    pi2: "#3be0cf",
    pi: "#a78bfa",
    readout: "#ff6b9d",
    window: "rgba(255, 181, 69, 0.14)",
  };

  function create(canvas, opts) {
    var ctx = canvas.getContext("2d");
    var W = 0, H = 0, DPR = 1;
    var state = {
      segments: [],
      total_s: 0,
      t: 0,
      scanTau: 0,
      window_s: 79.7e-6,
      playing: false,
    };
    var layout = [];
    var dragging = false;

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

    function buildLayout() {
      layout = [];
      var left = 14, right = W - 14;
      var pulses = 0, reads = 0, waitTotal = 0;
      var segs = state.segments;
      for (var i = 0; i < segs.length; i++) {
        if (segs[i].kind === "pulse") pulses++;
        else if (segs[i].kind === "readout") reads++;
        else waitTotal += segs[i].duration;
      }
      var pulsePx = pulses > 10 ? 10 : 14;
      var readPx = 30;
      var fixed = pulses * pulsePx + reads * readPx;
      var avail = Math.max(40, right - left - fixed);
      var x = left;
      for (var j = 0; j < segs.length; j++) {
        var s = segs[j];
        var wpx;
        if (s.kind === "pulse") wpx = pulsePx;
        else if (s.kind === "readout") wpx = readPx;
        else wpx = waitTotal > 0 ? avail * s.duration / waitTotal : 0;
        layout.push({ seg: s, x0: x, x1: x + wpx, w: wpx });
        x += wpx;
      }
      // 若总宽不足，按比例拉伸等待段
      if (x < right && waitTotal > 0) {
        var extra = right - x;
        for (var k = 0; k < layout.length; k++) {
          if (layout[k].seg.kind === "wait") {
            var add = extra * layout[k].seg.duration / waitTotal;
            layout[k].x1 += add;
          }
        }
      }
    }

    function tToX(t) {
      if (!layout.length) return 14;
      for (var i = 0; i < layout.length; i++) {
        var it = layout[i];
        if (t <= it.seg.t1 + 1e-12 || i === layout.length - 1) {
          var span = it.seg.t1 - it.seg.t0;
          var frac = span > 0 ? (t - it.seg.t0) / span : 1;
          frac = Math.max(0, Math.min(1, frac));
          return it.x0 + (it.x1 - it.x0) * frac;
        }
      }
      return layout[layout.length - 1].x1;
    }

    function xToT(x) {
      for (var i = 0; i < layout.length; i++) {
        var it = layout[i];
        if (x <= it.x1 || i === layout.length - 1) {
          var span = it.x1 - it.x0;
          var frac = span > 0 ? (x - it.x0) / span : 1;
          frac = Math.max(0, Math.min(1, frac));
          return it.seg.t0 + (it.seg.t1 - it.seg.t0) * frac;
        }
      }
      return state.total_s;
    }

    function pulseColor(seg) {
      if (seg.role === "prep") return C.prep;
      if (seg.theta > Math.PI * 0.75) return C.pi;
      return C.pi2;
    }

    function drawPulse(it, baseY) {
      var seg = it.seg;
      var cx = (it.x0 + it.x1) / 2;
      var amp = Math.min(1, Math.abs(seg.theta) / Math.PI);
      var hMax = 26;
      var h = Math.max(5, hMax * amp);
      var color = pulseColor(seg);
      var w = Math.max(4, Math.min(11, it.w - 2));

      // 包络（升余弦）
      ctx.beginPath();
      var steps = 18;
      for (var i = 0; i <= steps; i++) {
        var u = i / steps;
        var env = Math.pow(Math.sin(Math.PI * u), 1.4);
        var yy = baseY - h * env;
        var xx = cx - w / 2 + w * u;
        if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
      }
      ctx.lineTo(cx + w / 2, baseY);
      ctx.lineTo(cx - w / 2, baseY);
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.globalAlpha = 0.28;
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1;
      ctx.stroke();

      // 顶部标签（空间不足时省略）
      if (it.w >= 8 && state.segments.length <= 22) {
        ctx.font = "9px 'Segoe UI', 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = color;
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";
        ctx.fillText(seg.label, cx, baseY - h - 3);
      }
    }

    function drawReadout(it, baseY) {
      var cx = (it.x0 + it.x1) / 2;
      var w = it.w - 4;
      // 采集窗口
      ctx.fillStyle = "rgba(255, 107, 157, 0.12)";
      ctx.fillRect(it.x0 + 1, baseY - 30, it.w - 2, 34);
      // 读出包络
      ctx.beginPath();
      for (var i = 0; i <= 24; i++) {
        var u = i / 24;
        var env = Math.exp(-u * 2.2) * 0.9;
        var yy = baseY - 26 * env * Math.abs(Math.sin(u * Math.PI * 6));
        var xx = it.x0 + 2 + (w - 4) * u;
        if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
      }
      ctx.strokeStyle = C.readout;
      ctx.lineWidth = 1;
      ctx.globalAlpha = 0.85;
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.font = "9px 'Segoe UI', 'Microsoft YaHei', sans-serif";
      ctx.fillStyle = C.readout;
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillText("读出", cx, baseY - 32);
    }

    function draw() {
      resize();
      ctx.clearRect(0, 0, W, H);
      buildLayout();
      if (!layout.length) return;

      var baseY = H - 34;
      var topY = 14;

      // 原生窗口余量（右侧）
      var winX = tToX(Math.min(state.window_s, state.total_s));
      if (state.total_s < state.window_s) {
        ctx.fillStyle = C.window;
        ctx.fillRect(winX, topY, W - 12 - winX, baseY - topY);
        ctx.font = "9px 'Segoe UI', 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = "rgba(255, 181, 69, 0.55)";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText("原生窗口余量", winX + 6, topY + 10);
      }

      // 等待段：基线 + 双箭头
      for (var i = 0; i < layout.length; i++) {
        var it = layout[i];
        var seg = it.seg;
        if (seg.kind === "wait") {
          ctx.beginPath();
          ctx.moveTo(it.x0, baseY);
          ctx.lineTo(it.x1, baseY);
          ctx.strokeStyle = C.wait;
          ctx.lineWidth = 1.4;
          ctx.stroke();
          // 端点刻线
          ctx.beginPath();
          ctx.moveTo(it.x0, baseY - 4); ctx.lineTo(it.x0, baseY + 4);
          ctx.moveTo(it.x1, baseY - 4); ctx.lineTo(it.x1, baseY + 4);
          ctx.strokeStyle = "rgba(120, 155, 200, 0.5)";
          ctx.lineWidth = 1;
          ctx.stroke();
          // 时长标签
          if (it.w > 22) {
            var us = seg.duration * 1e6;
            var txt = us >= 10 ? us.toFixed(1) : us.toFixed(2);
            ctx.font = "9px 'Segoe UI', 'Microsoft YaHei', sans-serif";
            ctx.fillStyle = C.label;
            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.fillText(txt + " μs", (it.x0 + it.x1) / 2, baseY + 6);
            if (it.w > 40) {
              ctx.fillStyle = "rgba(127, 146, 176, 0.6)";
              ctx.fillText(seg.label, (it.x0 + it.x1) / 2, baseY + 18);
            }
          }
        } else if (seg.kind === "pulse") {
          drawPulse(it, baseY);
        } else if (seg.kind === "readout") {
          drawReadout(it, baseY);
        }
      }

      // 当前段高亮
      var cx = tToX(state.t);
      for (var k = 0; k < layout.length; k++) {
        var l = layout[k];
        if (state.t >= l.seg.t0 - 1e-15 && state.t <= l.seg.t1 + 1e-15) {
          ctx.fillStyle = "rgba(59, 224, 207, 0.06)";
          ctx.fillRect(l.x0, topY, Math.max(2, l.x1 - l.x0), baseY - topY + 8);
          break;
        }
      }

      // 游标
      ctx.beginPath();
      ctx.moveTo(cx, topY - 2);
      ctx.lineTo(cx, H - 18);
      ctx.strokeStyle = C.cursor;
      ctx.lineWidth = 1.2;
      ctx.setLineDash([4, 3]);
      ctx.stroke();
      ctx.setLineDash([]);
      // 游标三角
      ctx.beginPath();
      ctx.moveTo(cx - 5, topY - 8);
      ctx.lineTo(cx + 5, topY - 8);
      ctx.lineTo(cx, topY - 1);
      ctx.closePath();
      ctx.fillStyle = C.cursor;
      ctx.fill();
      // 时间标签
      ctx.font = "10px 'JetBrains Mono', Consolas, monospace";
      ctx.fillStyle = C.cursor;
      ctx.textAlign = cx > W - 70 ? "right" : "left";
      ctx.textBaseline = "top";
      ctx.fillText((state.t * 1e6).toFixed(2) + " μs", cx + (cx > W - 70 ? -7 : 7), 1);

      // 总时长
      ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
      ctx.fillStyle = C.label;
      ctx.textAlign = "right";
      ctx.textBaseline = "bottom";
      ctx.fillText("总时长 " + (state.total_s * 1e6).toFixed(2) + " μs  ·  N = " + countPi() + " π",
        W - 14, H - 4);

      // 扫描点 τ 标记（落在最后一个等待段末端）
      if (state.scanTau > 0) {
        var tauSeg = null;
        for (var m = 0; m < layout.length; m++) {
          if (layout[m].seg.kind === "wait") tauSeg = layout[m];
        }
        if (tauSeg) {
          var px = tToX(tauSeg.seg.t1);
          ctx.beginPath();
          ctx.moveTo(px, baseY + 30);
          ctx.lineTo(px, baseY + 38);
          ctx.strokeStyle = "rgba(59, 224, 207, 0.6)";
          ctx.lineWidth = 1;
          ctx.stroke();
        }
      }
    }

    function countPi() {
      var n = 0;
      for (var i = 0; i < state.segments.length; i++) {
        var s = state.segments[i];
        if (s.kind === "pulse" && s.role === "refocus") n++;
      }
      return n;
    }

    /* ---------------------------------------------------------- 拖拽 */
    function pointerT(e) {
      var rect = canvas.getBoundingClientRect();
      return xToT(e.clientX - rect.left);
    }
    canvas.addEventListener("pointerdown", function (e) {
      dragging = true;
      canvas.setPointerCapture(e.pointerId);
      if (opts && opts.onScrub) opts.onScrub(pointerT(e));
    });
    canvas.addEventListener("pointermove", function (e) {
      if (!dragging) return;
      if (opts && opts.onScrub) opts.onScrub(pointerT(e));
    });
    function up(e) {
      if (!dragging) return;
      dragging = false;
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
    }
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointercancel", up);

    return {
      setState: function (patch) {
        for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) state[k] = patch[k];
      },
      getState: function () { return state; },
      draw: draw,
      tToX: tToX,
    };
  }

  root.TimelineView = { create: create };
})(typeof window !== "undefined" ? window : this);
