/*!
 * ui/bloch.js — 布洛赫球渲染器（Canvas 2D，无第三方依赖）
 * 只负责画：球体网格、模型轨迹、实测投影、态重建点、理想门终点。
 * 视角可拖拽；状态由 app.js 注入。
 */
(function (root) {
  "use strict";

  var COLORS = {
    grid: "rgba(96, 132, 178, 0.16)",
    gridBack: "rgba(96, 132, 178, 0.07)",
    equator: "rgba(120, 170, 220, 0.38)",
    axis: "rgba(120, 150, 190, 0.5)",
    axisBack: "rgba(120, 150, 190, 0.2)",
    model: "rgba(59, 224, 207, 0.95)",
    modelDim: "rgba(59, 224, 207, 0.28)",
    modelFaint: "rgba(59, 224, 207, 0.06)",
    sample: "rgba(150, 172, 205, 0.55)",
    ideal: "#ffb545",
    meas: "#ff6b9d",
    tomo: "#a78bfa",
    start: "rgba(180, 196, 220, 0.7)",
    text: "#dbe6f6",
    dim: "#7f92b0",
  };

  function create(canvas) {
    var ctx = canvas.getContext("2d");
    var W = 0, H = 0, R = 1, CX = 0, CY = 0, DPR = 1;
    var yaw = -0.62, pitch = 0.36;
    var drag = null;
    var listeners = new AbortController();

    var state = {
      trajectory: [],
      sampleTrajectory: [],
      current: null,
      start: null,
      idealEnd: null,
      idealLabel: "",
      measuredZ: null,
      tomog: null,
      modelDemo: false,
      tauUs: 0,
      t: 0,
      showSample: true,
    };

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
      R = Math.min(w, h) * 0.355;
      CX = w / 2;
      CY = h / 2 + 4;
    }

    function project(v) {
      var cy = Math.cos(yaw), sy = Math.sin(yaw);
      var x1 = v.x * cy - v.y * sy;
      var y1 = v.x * sy + v.y * cy;
      var cp = Math.cos(pitch), sp = Math.sin(pitch);
      // 屏幕向上 = 水平分量随俯仰压缩 + z 分量
      var y2 = y1 * sp + v.z * cp;
      var z2 = y1 * cp - v.z * sp;
      return { x: CX + x1 * R, y: CY - y2 * R, depth: z2 };
    }

    function line(a, b, color, width, dash) {
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = color;
      ctx.lineWidth = width || 1;
      ctx.setLineDash(dash || []);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    function drawSphere() {
      // 球体填充
      var g = ctx.createRadialGradient(CX - R * 0.45, CY - R * 0.5, R * 0.1, CX, CY, R * 1.25);
      g.addColorStop(0, "rgba(30, 56, 92, 0.5)");
      g.addColorStop(0.55, "rgba(12, 24, 44, 0.32)");
      g.addColorStop(1, "rgba(4, 8, 15, 0.55)");
      ctx.beginPath();
      ctx.arc(CX, CY, R, 0, Math.PI * 2);
      ctx.fillStyle = g;
      ctx.fill();

      // 网格：纬线（5 条，避免极点附近糊成一团）
      var lat, lon, i, pts, p;
      for (var li = 0; li < 5; li++) {
        lat = (-60 + li * 30) * Math.PI / 180;
        var z = Math.sin(lat);
        var r = Math.cos(lat);
        pts = [];
        for (i = 0; i <= 96; i++) {
          lon = i / 96 * Math.PI * 2;
          p = project({ x: r * Math.cos(lon), y: r * Math.sin(lon), z: z });
          pts.push(p);
        }
        drawPathSplit(pts, li === 2 ? COLORS.equator : COLORS.grid, li === 2 ? 1.15 : 0.8);
      }
      // 经线
      for (var mi = 0; mi < 6; mi++) {
        var phi = mi * Math.PI / 6;
        pts = [];
        for (i = 0; i <= 96; i++) {
          var t = i / 96 * Math.PI * 2;
          // 以 z 轴为极轴、过 phi 平面的大圆
          p = project({
            x: Math.cos(t) * Math.cos(phi),
            y: Math.cos(t) * Math.sin(phi),
            z: Math.sin(t),
          });
          pts.push(p);
        }
        drawPathSplit(pts, COLORS.grid, 0.8);
      }

      // 外轮廓
      ctx.beginPath();
      ctx.arc(CX, CY, R, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(120, 170, 220, 0.28)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    function drawPathSplit(pts, color, width) {
      // 背面虚线、正面实线
      var i = 0;
      while (i < pts.length - 1) {
        var back = pts[i].depth < 0;
        var j = i;
        while (j < pts.length - 1 && (pts[j].depth < 0) === back) j++;
        ctx.beginPath();
        ctx.moveTo(pts[i].x, pts[i].y);
        for (var k = i + 1; k <= j; k++) ctx.lineTo(pts[k].x, pts[k].y);
        ctx.strokeStyle = back ? COLORS.gridBack : color;
        ctx.lineWidth = back ? Math.max(0.5, width - 0.2) : width;
        ctx.setLineDash(back ? [2, 3] : []);
        ctx.stroke();
        ctx.setLineDash([]);
        i = j;
      }
    }

    function drawAxes() {
      var axes = [
        { v: { x: 1, y: 0, z: 0 }, label: "|+⟩", color: "rgba(140, 170, 210, 0.55)" },
        { v: { x: 0, y: 1, z: 0 }, label: "|+i⟩", color: "rgba(140, 170, 210, 0.4)" },
        { v: { x: 0, y: 0, z: 1 }, label: "|0⟩", color: "rgba(160, 200, 240, 0.72)" },
      ];
      for (var i = 0; i < axes.length; i++) {
        var a = axes[i];
        var p0 = project({ x: -a.v.x * 1.13, y: -a.v.y * 1.13, z: -a.v.z * 1.13 });
        var p1 = project({ x: a.v.x * 1.13, y: a.v.y * 1.13, z: a.v.z * 1.13 });
        var mid = project({ x: 0, y: 0, z: 0 });
        line(p0, mid, COLORS.axisBack, 1, [3, 4]);
        line(mid, p1, a.color, 1.1);
        // 箭头
        var ang = Math.atan2(p1.y - mid.y, p1.x - mid.x);
        ctx.beginPath();
        ctx.moveTo(p1.x, p1.y);
        ctx.lineTo(p1.x - 6 * Math.cos(ang - 0.38), p1.y - 6 * Math.sin(ang - 0.38));
        ctx.lineTo(p1.x - 6 * Math.cos(ang + 0.38), p1.y - 6 * Math.sin(ang + 0.38));
        ctx.closePath();
        ctx.fillStyle = a.color;
        ctx.fill();
        // 标签
        var lp = project({ x: a.v.x * 1.24, y: a.v.y * 1.24, z: a.v.z * 1.24 });
        ctx.font = "11px 'Segoe UI', 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = COLORS.dim;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(a.label, lp.x, lp.y);
      }
      // |1⟩ 标签（z 负端）
      var p1 = project({ x: 0, y: 0, z: -1.24 });
      ctx.font = "11px 'Segoe UI', 'Microsoft YaHei', sans-serif";
      ctx.fillStyle = COLORS.dim;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("|1⟩", p1.x, p1.y);
    }

    function drawTrajectory(frames, color, width, dash) {
      if (!frames || frames.length < 2) return;
      ctx.beginPath();
      var started = false;
      for (var i = 0; i < frames.length; i++) {
        var f = frames[i];
        var p = project(f);
        if (!started) { ctx.moveTo(p.x, p.y); started = true; }
        else ctx.lineTo(p.x, p.y);
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.setLineDash(dash || []);
      ctx.lineJoin = "round";
      ctx.stroke();
      ctx.setLineDash([]);
    }

    /** 按球面前后分段画轨迹：转到背面的段落降低不透明度，避免"穿模"。 */
    function drawTrailDepth(frames, color, width) {
      if (!frames || frames.length < 2) return;
      var projs = new Array(frames.length);
      for (var i = 0; i < frames.length; i++) projs[i] = project(frames[i]);
      var i = 0;
      while (i < frames.length - 1) {
        var back = projs[i].depth < 0;
        var j = i;
        while (j < frames.length - 1 && (projs[j].depth < 0) === back) j++;
        ctx.beginPath();
        ctx.moveTo(projs[i].x, projs[i].y);
        for (var k = i + 1; k <= j; k++) ctx.lineTo(projs[k].x, projs[k].y);
        ctx.globalAlpha = back ? 0.4 : 1;
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.lineJoin = "round";
        ctx.stroke();
        ctx.globalAlpha = 1;
        i = j;
      }
    }

    /** 按时间把轨迹切成"已走过"和"尚未走到"两段，避免整条网线糊在球上。 */
    function splitTrail(frames, t) {
      if (!frames || !frames.length) return { past: [], future: [] };
      var i = 0;
      while (i < frames.length && frames[i].t <= t) i++;
      var past = frames.slice(0, Math.max(1, i));
      // 只保留未来方向的一小段（最多 5 帧），不再把整条未来轨迹铺满球面
      var future = frames.slice(Math.max(0, i - 1), Math.min(frames.length, i + 5));
      return { past: past, future: future };
    }

    function marker(p, kind, color, size) {
      var s = size || 5;
      ctx.save();
      ctx.translate(p.x, p.y);
      ctx.lineWidth = 1.4;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      if (kind === "square") {
        ctx.strokeRect(-s, -s, s * 2, s * 2);
      } else if (kind === "diamond") {
        ctx.beginPath();
        ctx.moveTo(0, -s * 1.15); ctx.lineTo(s * 1.15, 0);
        ctx.lineTo(0, s * 1.15); ctx.lineTo(-s * 1.15, 0);
        ctx.closePath(); ctx.fill();
      } else if (kind === "triangle") {
        ctx.beginPath();
        ctx.moveTo(0, -s * 1.1); ctx.lineTo(s, s * 0.8);
        ctx.lineTo(-s, s * 0.8); ctx.closePath(); ctx.fill();
      } else if (kind === "ring") {
        ctx.beginPath(); ctx.arc(0, 0, s, 0, Math.PI * 2); ctx.stroke();
      } else {
        ctx.beginPath(); ctx.arc(0, 0, s, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
    }

    // Receiver phase is a screen-space instrument dial. It does not share
    // the sphere's state coordinates or rotate when the camera is dragged.
    function drawReadoutDial() {
      if (!state.readoutDial) return;
      var radius = Math.min(R * 1.31, Math.min(W, H) / 2 - 9);
      if (radius <= 0) return;
      ctx.save();
      ctx.strokeStyle = "rgba(243, 185, 93, 0.37)";
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(CX, CY, radius, 0, Math.PI * 2); ctx.stroke();
      for (var k = 0; k < 12; k++) {
        var a = k * Math.PI / 6;
        var dx = Math.cos(a), dy = -Math.sin(a);
        var size = k % 3 === 0 ? 5 : 2;
        line({x:CX+dx*radius,y:CY+dy*radius},{x:CX+dx*(radius+size),y:CY+dy*(radius+size)},
             "rgba(243, 185, 93, 0.49)", 1);
      }
      var history = state.readoutHistory || [];
      history.forEach(function (angle, i) {
        if (!Number.isFinite(angle)) return;
        var opacity = (0.12 + 0.39 * (i + 1) / history.length).toFixed(2);
        marker({x:CX+radius*Math.cos(angle),y:CY-radius*Math.sin(angle)}, "dot", "rgba(255,195,107,"+opacity+")", 2);
      });
      if (Number.isFinite(state.readoutPhaseRad)) {
        var cx = Math.cos(state.readoutPhaseRad), cy = -Math.sin(state.readoutPhaseRad);
        var mark = {x:CX+radius*cx,y:CY+radius*cy};
        ctx.shadowBlur = 9; ctx.shadowColor = "#ffc36b";
        marker(mark, "dot", "#ffc36b", 4.5);
      }
      ctx.restore();
    }

    // The equator here is an instrument-phase scale. It does not carry a qubit z value.
    function drawReadoutOnEquator() {
      if (!state.readoutOnEquator) return;
      var phase = state.readoutPhaseRad;
      if (!Number.isFinite(phase)) {
        delete canvas.dataset.readoutX;
        delete canvas.dataset.readoutY;
        return;
      }
      function onEquator(angle) {
        return project({x:Math.cos(angle), y:Math.sin(angle), z:0});
      }
      ctx.save();
      ctx.beginPath();
      for (var i = 0; i <= 96; i++) {
        var p = onEquator(2*Math.PI*i/96);
        if (i === 0) ctx.moveTo(p.x,p.y); else ctx.lineTo(p.x,p.y);
      }
      ctx.lineWidth = 1; ctx.strokeStyle = "rgba(255,195,107,0.36)"; ctx.stroke();
      var past = state.readoutHistory || [];
      past.forEach(function (angle, idx) {
        if (Number.isFinite(angle)) marker(onEquator(angle), "dot",
          "rgba(255,195,107,"+(0.20+0.35*(idx+1)/past.length).toFixed(2)+")", 2.6);
      });
      var active = onEquator(phase);
      canvas.dataset.readoutX = String(active.x);
      canvas.dataset.readoutY = String(active.y);
      var ideal = state.current && project(state.current);
      if (ideal && Math.hypot(ideal.x-active.x,ideal.y-active.y)<8) {
        marker(active, "ring", "#392915", 9);
        marker(active, "ring", "#ffc36b", 8);
      } else {
        marker(active, "dot", "#392915", 8.2);
        marker(active, "dot", "#ffc36b", 6.4);
        marker(active, "ring", "#fff0cd", 6.4);
      }
      ctx.font = "600 10px 'Segoe UI', sans-serif";
      ctx.textAlign = "left"; ctx.textBaseline = "middle";
      ctx.lineWidth = 3; ctx.strokeStyle = "#0c1827"; ctx.fillStyle = "#ffe5ad";
      ctx.strokeText("I/Q",active.x+10,active.y-8);
      ctx.fillText("I/Q",active.x+10,active.y-8);
      ctx.restore();
    }

    function draw() {
      resize();
      ctx.clearRect(0, 0, W, H);
      drawSphere();
      drawAxes();
      drawReadoutDial();

      // 单发样本轨迹（球面细线）：同样只画到当前时刻
      if (state.showSample && state.sampleTrajectory && state.sampleTrajectory.length > 1) {
        var sampleTrail = splitTrail(state.sampleTrajectory, state.t);
        drawTrajectory(sampleTrail.past, COLORS.sample, 0.9, [2, 3]);
      }
      // 模型轨迹（系综平均）：只画已走过的亮线 + 未来方向的一小段淡影
      var trail = splitTrail(state.trajectory, state.t);
      drawTrajectory(trail.future, COLORS.modelFaint, 1.0, [2, 4]);
      drawTrailDepth(trail.past, COLORS.model, 1.5);

      // 起点
      if (state.start) marker(project(state.start), "ring", COLORS.start, 4);

      // 理想门终点
      if (state.idealEnd) {
        var pi = project(state.idealEnd);
        marker(pi, "square", COLORS.ideal, 5.5);
        ctx.font = "10px 'Segoe UI', 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = "rgba(255, 181, 69, 0.85)";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(state.idealLabel || "理想门", pi.x + 9, pi.y - 2);
      }

      // 实测投影（只在单轴读出时存在）
      if (state.measuredZ != null && state.current) {
        var cur = project(state.current);
        var proj = project({ x: 0, y: 0, z: state.measuredZ });
        line(cur, proj, "rgba(255, 107, 157, 0.45)", 1, [3, 3]);
        marker(proj, "triangle", COLORS.meas, 4.5);
        ctx.font = "10px 'Segoe UI', 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = "rgba(255, 107, 157, 0.85)";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(state.projectionLabel || "实测投影 z", proj.x + 9, proj.y + 9);
      }

      // 态重建点
      if (state.tomog) {
        var tp = project(state.tomog);
        marker(tp, "diamond", COLORS.tomo, 4.5);
      }

      // 当前点
      if (state.current) {
        var p = project(state.current);
        if (state.showVector) line(project({x:0,y:0,z:0}), p, COLORS.model, 2);
        var glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, 14);
        glow.addColorStop(0, "rgba(59, 224, 207, 0.55)");
        glow.addColorStop(1, "rgba(59, 224, 207, 0)");
        ctx.beginPath(); ctx.arc(p.x, p.y, 14, 0, Math.PI * 2);
        ctx.fillStyle = glow; ctx.fill();
        ctx.beginPath(); ctx.arc(p.x, p.y, 4.6, 0, Math.PI * 2);
        ctx.fillStyle = "#3be0cf"; ctx.fill();
        ctx.lineWidth = 1.2; ctx.strokeStyle = "#06212a"; ctx.stroke();
      }
      drawReadoutOnEquator();
    }

    /* ---------------------------------------------------- 拖拽旋转 */
    canvas.addEventListener("pointerdown", function (e) {
      drag = { x: e.clientX, y: e.clientY, yaw: yaw, pitch: pitch };
      canvas.setPointerCapture(e.pointerId);
      canvas.style.cursor = "grabbing";
    }, {signal:listeners.signal});
    canvas.addEventListener("pointermove", function (e) {
      if (!drag) return;
      var dx = e.clientX - drag.x;
      var dy = e.clientY - drag.y;
      yaw = drag.yaw + dx * 0.008;
      pitch = Math.max(-1.1, Math.min(1.1, drag.pitch + dy * 0.006));
      draw();
    }, {signal:listeners.signal});
    function endDrag(e) {
      if (!drag) return;
      drag = null;
      canvas.style.cursor = "grab";
      try { canvas.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
    }
    canvas.addEventListener("pointerup", endDrag, {signal:listeners.signal});
    canvas.addEventListener("pointercancel", endDrag, {signal:listeners.signal});

    return {
      setState: function (patch) {
        for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) state[k] = patch[k];
      },
      getState: function () { return state; },
      resize: resize,
      draw: draw,
      resetView: function () { yaw = -0.62; pitch = 0.36; draw(); },
      dispose: function () { listeners.abort(); drag = null; },
    };
  }

  root.BlochView = { create: create };
})(typeof window !== "undefined" ? window : this);
