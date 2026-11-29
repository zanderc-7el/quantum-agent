/*!
 * ui/app.js — 状态编排：参数 → 物理引擎 → 三视图共享游标
 */
(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var Q = window.QMath, M = window.QModel, X = window.QExperiment;

  /* ------------------------------------------------------------ 示例记录 */
  /* 现场记录示例：数值为演示生成，字段格式对齐平台导出，便于替换为真实数据。 */
  var SAMPLES = {
    t1: {
      qubit: "Q12", procedure: "sq_t1", template: "t1", source: "record",
      params: { t1_us: 78.4, tphi_us: 63, sigma_khz: 8, detune_mhz: 0.25, pi_ns: 24 },
      fit: { name: "指数衰减 · T₁", quantity: "T1", value_us: 78.4, r2: 0.9976 },
      note: "现场记录示例 · 61 点 · 4000 shots/点",
    },
    cpmg8: {
      qubit: "Q12", procedure: "sq_cpmg", template: "cpmg", source: "record", nPi: 8,
      params: { t1_us: 74.0, tphi_us: 58, sigma_khz: 8.5, detune_mhz: 0.25, pi_ns: 24 },
      fit: { name: "指数衰减 · T₂(CPMG-8)", quantity: "T2", value_us: 41.2, r2: 0.994 },
      note: "现场记录示例 · CPMG-8 · 61 点",
    },
    fitOnly: {
      qubit: "Q12", procedure: "sq_t1", template: "t1", source: "fit_only",
      params: { t1_us: 81.2, tphi_us: 60, sigma_khz: 8, detune_mhz: 0.25, pi_ns: 24 },
      fit: { name: "指数衰减 · T₁", quantity: "T1", value_us: 81.2, r2: 0.996 },
      points: null,
      note: "仅拟合值 · 无原始扫描点",
    },
  };

  /* ---------------------------------------------------------------- 状态 */
  var state = {
    qubit: "Q12",
    template: "t1",
    nPi: 8,
    initial: "1",
    params: {
      t1_us: 75, tphi_us: 60, sigma_khz: 8, detune_mhz: 0.25, pi_ns: 24,
      shots: 4000, readout_pct: 1.5,
    },
    source: "model",
    record: null,
    result: null,
    seq: null,
    trace: null,
    scanIndex: -1,
    cursorT: 0,
    playing: false,
    speed: 1,
    checkVisible: false,
  };

  var model = null, ensemble = null;
  var views = {};
  var anim = { seg: 0, frac: 0, last: 0 };
  var rebuildTimer = null;
  var active = false, frameId = 0, selectionVersion = 0;

  /* ------------------------------------------------------------ DOM 引用 */

  function setText(id, text) { var el = $(id); if (el) el.textContent = text; }
  function setHTML(id, html) { var el = $(id); if (el) el.innerHTML = html; }

  function fmtUs(v, digits) {
    if (!Number.isFinite(v)) return "—";
    var x = v * 1e6;
    var d = digits == null ? 1 : digits;
    return x >= 100 ? x.toFixed(0) : x.toFixed(d);
  }

  function toast(msg) {
    var el = $("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(el._t);
    el._t = setTimeout(function () { el.hidden = true; }, 2200);
  }

  /* ------------------------------------------------------------ 参数 → 模型 */

  function buildModel() {
    var p = state.params;
    return M.createModel({
      t1_s: p.t1_us * 1e-6,
      tphi_s: p.tphi_us * 1e-6,
      detuning_hz: p.detune_mhz * 1e6,
      pi_time_s: p.pi_ns * 1e-9,
      readoutError0: p.readout_pct / 100 / 2,
      readoutError1: p.readout_pct / 100,
    });
  }

  function buildEnsemble() {
    return M.buildNoiseEnsemble({
      sigma_hz: state.params.sigma_khz * 1e3,
      f_low_hz: 1e3,
      f_high_hz: 3e5,
      tones: 24,
      // 48 个样本足够让 Ramsey 拟合频率回到 0.25 MHz 附近，再多是浪费。
      samples: 48,
      seed: 20261126,
    });
  }

  /* ---------------------------------------------------------------- 重建 */

  function rebuild() {
    model = buildModel();
    ensemble = buildEnsemble();
    $("derived-t2").textContent =
      "T₂(intrinsic) = " + fmtUs(model.t2_s, 1) + " μs  ·  T₂ ≤ 2T₁ = " + fmtUs(2 * model.t1_s, 0) + " μs";

    var cfg = {
      template: state.template,
      model: model,
      ensemble: ensemble,
      nPi: state.template === "cpmg" ? state.nPi : 1,
      initial: state.initial,
      shots: state.params.shots,
      seed: 20261126,
    };

    var t0 = performance.now();
    var pts = state.source === "record" && state.record?.points;
    var ts = pts && pts.map(function(p){return p.t_us*1e-6;});
    // Run the native browser model on every actual waiting time. Do not interpolate a shorter grid.
    var res = ts ? {
      plan:X.planExperiment({...cfg,tMax:ts[ts.length-1]}),
      ...X.sweep({...cfg,taus:ts,shots:0}),template:state.template,physicalAccepted:false,
      engineVersion:M.ENGINE_VERSION,
    } : X.runExperiment(cfg);
    var ms = performance.now() - t0;

    // 实测记录：用记录覆盖扫描点与拟合
    if (state.source === "record" && state.record && state.record.points && state.record.points.length) {
      var p1 = pts.map(function(p){return p.p1;});
      res.p1Meas=p1; res.p1=p1; res.sigma=pts.map(function(p){return p.sigma;});
      res.fit = null;
      var minPoints = state.template==="ramsey" ? 6 : 4;
      if (!state.record.fit && pts.length >= minPoints && Math.max(...p1) - Math.min(...p1) > 1e-12 &&
          (state.template!=="ramsey" || pts.length<=256)) {
        var z=p1.map(function(v){return 1-2*v;});
        res.fit=state.template==="ramsey" ? X.fitRamsey(ts,p1,model.detuning_hz) :
          X.fitDecay(ts,z,{fixedOffset:state.template==="t1"?1:0});
        if (res.fit && (!Number.isFinite(res.fit.tau) || !Number.isFinite(res.fit.r2))) res.fit=null;
      }
    }
    if (state.record && state.record.fit) {
      var fit = state.record.fit;
      res.fit={tau:fit.value_us*1e-6,r2:fit.r2,quantity:fit.quantity,fitY:null,reported:true};
    }
    if (res.fit && state.source !== "model") {
      res.fit.quantityLabel=state.template==="t1"?"T₁":state.template==="ramsey"?"T₂*":state.template==="echo"?"T₂(echo)":"T₂(CPMG-"+state.nPi+")";
    }
    if (state.source==="fit_only") {
      res.p1Meas=[]; res.sigma=[]; res.p1=[];
    }
    if (state.record) {
      res.source=state.record.simulated ? "simulation_record" : "local_import";
      res.fitMeaning=res.fit ? (res.fit.reported ? "reported_record_fit" : "local_refit") : "no_fit";
    }
    res.computeMs = ms;
    state.result = res;
    state.trace = null;

    // 扫描点索引夹紧；负值表示"按新长度取中点"
    if (state.scanIndex < 0 || state.scanIndex >= res.taus.length) {
      state.scanIndex = Math.round((res.taus.length - 1) * 0.5);
    }

    rebuildSequence();
    rebuildTrace();

    updateHeader();
    updateFitPanel();
    if (state.checkVisible) renderChecks();
    render();
  }

  function nearestIndex(arr, t) {
    if (!arr || !arr.length) return 0;
    var best = 0, bd = Infinity;
    for (var i = 0; i < arr.length; i++) {
      var d = Math.abs(arr[i] - t);
      if (d < bd) { bd = d; best = i; }
    }
    return best;
  }

  function rebuildSequence() {
    var res = state.result;
    if (!res) return;
    var tau = res.taus[state.scanIndex];
    state.seq = X.buildSequence({
      template: state.template,
      tau_s: tau,
      nPi: state.template === "cpmg" ? state.nPi : 1,
      model: model,
      initial: state.initial,
    });
  }

  function rebuildTrace() {
    var res = state.result;
    if (!res || !state.seq) return;
    var sim = X.simulate(state.seq, model, ensemble, { trace: true, waitFrames: 72 });
    state.trace = sim;
    anim.seg = 0;
    anim.frac = 0;
    state.cursorT = 0;
  }


  /* ---------------------------------------------------------------- 渲染 */

  function segVisualDuration(seg) {
    if (seg.kind === "pulse") return 0.34;
    if (seg.kind === "readout") return 0.32;
    return 0.22 + 0.9 * Math.min(1, seg.duration / 40e-6);
  }

  function pointAtTime(t) {
    var frames = state.trace && state.trace.frames;
    if (!frames || !frames.length) return null;
    if (t <= frames[0].t) return frames[0];
    for (var i = 1; i < frames.length; i++) {
      if (frames[i].t >= t) {
        var a = frames[i - 1], b = frames[i];
        var span = b.t - a.t;
        var f = span > 1e-15 ? (t - a.t) / span : 1;
        return {
          x: a.x + (b.x - a.x) * f,
          y: a.y + (b.y - a.y) * f,
          z: a.z + (b.z - a.z) * f,
          t: t,
        };
      }
    }
    return frames[frames.length - 1];
  }

  function segmentAt(t) {
    var segs = state.seq ? state.seq.segments : [];
    for (var i = 0; i < segs.length; i++) {
      if (t >= segs[i].t0 - 1e-15 && t <= segs[i].t1 + 1e-15) return { seg: segs[i], index: i };
    }
    return segs.length ? { seg: segs[segs.length - 1], index: segs.length - 1 } : null;
  }

  function stageName(seg) {
    if (!seg) return "—";
    if (seg.kind === "wait") return "自由演化";
    if (seg.kind === "readout") return "读出";
    if (seg.role === "prep") return "制备";
    if (seg.role === "refocus") return "重聚焦 π";
    return "π/2 门";
  }

  function idealGatePoint() {
    // 取序列中第一个脉冲，用无退相干模型算它的理想终点。
    var seq = state.seq;
    if (!seq) return null;
    var ideal = M.idealModel(model.pi_time_s, 0);
    var first = null;
    for (var i = 0; i < seq.segments.length; i++) {
      if (seq.segments[i].kind === "pulse") { first = seq.segments[i]; break; }
    }
    if (!first) return null;
    var rho = Q.rhoFromBloch({ x: 0, y: 0, z: 1 });
    var out = M.applyPulse(rho, ideal, first.theta, first.phi);
    return Q.blochFromRho(out);
  }

  function tomographyDemoPoint() {
    // 演示：X 门后用三轴层析重建的终点（带一点读出误差）。
    if (state.template !== "t1" || state.initial !== "1") return null;
    return { x: 0.012, y: -0.021, z: -0.982 };
  }

  function render() {
    if (!state.result || !state.seq) return;
    var res = state.result;
    var t = state.cursorT;
    var cur = pointAtTime(t);
    if (!cur) cur = { x: 0, y: 0, z: 1 };
    var tau = res.taus[state.scanIndex];
    var p1Measured = state.source === "fit_only" ? null : res.p1Meas[state.scanIndex];
    $("scan").value = state.scanIndex;
    setText("scan-value", (tau*1e6).toFixed(2)+" μs");
    var sg0 = segmentAt(t);
    var isReadout = !!(sg0 && sg0.seg.kind === "readout");

    // ---- Bloch
    var ideal = idealGatePoint();
    views.bloch.setState({
      trajectory: state.trace ? state.trace.frames : [],
      sampleTrajectory: state.trace ? state.trace.framesSample : [],
      current: cur,
      start: { x: 0, y: 0, z: 1 },
      idealEnd: ideal,
      idealLabel: state.template === "t1" ? "理想 X 终点" : "理想 π/2",
      // 单轴读出只在读出窗口内给出投影，避免把"未来"的读数提前画出来。
      measuredZ: (p1Measured != null && isReadout) ? 1 - 2 * p1Measured : null,
      projectionLabel: isMeasurement() ? "导入投影 z" : "模拟投影 z",
      tomog: state.source === "model" ? tomographyDemoPoint() : null,
      modelDemo: state.source === "fit_only",
      // 单发轨迹在 Δf 较大时会绕赤道转十几圈，视觉上像乱麻；默认只显示系综平均。
      showSample: false,
      t: t,
    });
    views.bloch.draw();

    // ---- 时序
    views.timeline.setState({
      segments: state.seq.segments,
      total_s: state.seq.total_s,
      t: t,
      scanTau: tau,
      window_s: X.NATIVE_WINDOW_S,
      playing: state.playing,
    });
    views.timeline.draw();

    // ---- 曲线
    views.trace.setState({
      taus: res.taus,
      p1Meas: res.p1Meas,
      p1Model: res.p1Model,
      sigma: res.sigma,
      fit: res.fit,
      fitY: res.fit ? res.fit.fitY : null,
      yIsZ: state.template !== "ramsey",
      cursorTau: tau,
      source: state.source,
      quantity: res.fit ? res.fit.quantity : "T1",
    });
    views.trace.draw();

    // ---- HUD
    $("hud-p1").previousElementSibling.textContent="模型态 P(|1⟩)";
    setText("hud-p1", ((1 - cur.z) / 2).toFixed(3));
    setText("hud-r", Math.hypot(cur.x, cur.y, cur.z).toFixed(3));
    setText("hud-phi", (Math.atan2(cur.y, cur.x) * 180 / Math.PI).toFixed(0) + "°");
    var sg = segmentAt(t);
    setText("hud-stage", stageName(sg && sg.seg));
    setText("clock", (t * 1e6).toFixed(2) + " μs · " + stageName(sg && sg.seg));
    $("clock-input").value = Math.round(1000 * t / state.seq.total_s);
    setText("chip-phase", stageName(sg && sg.seg));

    // 阶段标签颜色
    var chip = $("chip-phase");
    chip.style.color = sg && sg.seg && sg.seg.role === "refocus" ? "#a78bfa"
      : sg && sg.seg && sg.seg.kind === "readout" ? "#ff6b9d" : "";

    // 水印
    $("bloch-watermark").hidden = state.source !== "fit_only";
    $("axis-label").textContent = "等待 τ (μs)";

    // 备注
    setHTML("bloch-notes", blochNote(cur));
  }

  function blochNote(cur) {
    var parts = [];
    parts.push("模型：Lindblad 主方程 + 1/f 低频失谐系综（" + (ensemble ? ensemble.samples.length : 1) + " 样本）");
    if (state.source === "fit_only") {
      parts.push('<span style="color:#ffb545">仅拟合值：球图为模型演示，不含原始扫描点。</span>');
    } else if (isMeasurement()) {
      parts.push('<span style="color:#4ade80">导入记录：粉色三角为该 τ 点的单轴读出投影 z = 1 − 2P₁。</span>');
    } else {
      parts.push("粉色三角为模拟读出投影。");
    }
    parts.push("球上概率取自模型量子态；扫描模型线包含读出误判率。");
    return parts.join(" · ");
  }

  /* ------------------------------------------------------------ 顶栏与拟合 */

  function updateHeader() {
    if (active) window.dispatchEvent(new CustomEvent("lab-record-scene", {detail:state.template}));
    var measured = isMeasurement();
    $("point-key").hidden = $("projection-key").hidden = state.source === "fit_only";
    $("tomography-key").hidden = state.source !== "model" || !tomographyDemoPoint();
    setText("projection-text", measured ? "导入 Z 投影" : "模拟 Z 投影");
    setText("point-text", measured ? "导入扫描点" : "模拟采样");
    var res = state.result;
    $("scan-row").hidden = false;
    setText("scan-name",state.source==="fit_only" ? "模型等待时间 τ" : "总等待时间 τ");
    Object.assign($("scan"), {min:0, max:res.taus.length-1, step:1});
    var badge = $("source-badge");
    badge.className = "source-badge";
    if (state.source === "fit_only") { badge.classList.add("fit-only"); badge.textContent = (state.record?.simulated ? "模拟记录" : "本地导入") + " · 仅拟合值"; }
    else if (state.source === "record") { badge.classList.add("record"); badge.textContent = measured ? "本地导入" : "模拟记录"; }
    else badge.textContent = "模型演示";

    var total = state.seq ? state.seq.total_s : 0;
    var fits = total <= X.NATIVE_WINDOW_S;
    setText("chip-window", fits ? "模型参考窗口内" : "超出模型参考窗口");
    $("chip-window").style.color = fits ? "" : "#f87171";
  }

  function updateFitPanel() {
    var res = state.result;
    if (!res || !res.fit) {
      setText("fit-label",X.TEMPLATES[state.template].fitLabel); setText("fit-r2","—");
      setText("fit-points",((state.record?.points || []).length)+" 点"); setText("fit-npi",state.template==="cpmg"?String(state.nPi):"—"); setText("chip-fitname","—");
      setText("fit-window",state.seq.total_s<=X.NATIVE_WINDOW_S?"所选等待时间在参考窗口内":"所选等待时间超出参考窗口"); setText("fit-compare",state.record?measurementDescription():"");
      setText("fit-value", "—");
      setText("fit-ci", state.template==="ramsey" && res?.taus.length>256 ? "完整扫描点已显示；本地 Ramsey 重拟合最多 256 点" : "当前扫描点缺少可用拟合");
      return;
    }
    var fit = res.fit;
    // 对 z 拟合时，曲线图例单位仍是 μs，值直接是时间常数
    setText("fit-label", fit.quantityLabel || "T₁");
    setText("fit-value", fmtUs(fit.tau, 1));
    setText("fit-ci", fit.reported ? "记录给出的拟合值" : "≈ " + fmtUs(fit.tauLo, 1) + " – " + fmtUs(fit.tauHi, 1) + " μs（本地拟合，近似 1σ）");
    setText("fit-r2", Number.isFinite(fit.r2) ? fit.r2.toFixed(4) : "—");
    setText("fit-points", state.source==="fit_only" ? ((state.record?.points?.length||0) ? "仅查看拟合值" : "0 点（文件无原始点）") : res.taus.length + " 点");
    setText("fit-npi", state.template === "cpmg" ? String(state.nPi) : "—");
    setText("fit-window", state.record ? "模型参考 79.7 μs" : res.plan && res.plan.fitsWindow ? "79.7 μs 内" : "超窗");

    var fitName = X.TEMPLATES[state.template].fitLabel;
    setText("chip-fitname", state.record?.fit?.name || fitName);

    // 与输入参数对比
    var html = [];
    if (fit.reported) {
      html.push("模型曲线按面板参数计算。");
    } else if (state.template === "t1") {
      var d = (fit.tau - model.t1_s) / model.t1_s * 100;
      html.push("输入 T₁ = " + fmtUs(model.t1_s, 1) + " μs，拟合偏差 " + (d >= 0 ? "+" : "") + d.toFixed(1) + "%");
    } else if (state.template === "echo" || state.template === "cpmg") {
      html.push("T₂ 极限（1/(1/2T₁+1/Tφ)）= " + fmtUs(model.t2_s, 1) + " μs");
      html.push("CPMG N = " + (state.template === "cpmg" ? state.nPi : "—") + "，N 增大时低频噪声被更强地重聚焦。");
    } else {
      html.push("条纹频率 Δf = " + state.params.detune_mhz.toFixed(2) + " MHz，拟合主频 " +
        (fit.freq ? (fit.freq / 1e6).toFixed(3) : "—") + " MHz");
    }
    if (state.source === "record") html.push(measurementDescription());
    if (state.source === "fit_only") html.push('<span style="color:#ffb545">仅有拟合值，球图与轨迹为模型演示。</span>');
    setHTML("fit-compare", html.join("<br>"));
  }

  /* ------------------------------------------------------------ 自检面板 */

  function renderChecks() {
    var checks = X.selfCheck(model);
    var html = "";
    for (var i = 0; i < checks.length; i++) {
      var c = checks[i];
      html += '<li><span class="ck ' + (c.pass ? "ok" : "bad") + '">' + (c.pass ? "✓" : "✕") + '</span><div><strong>' +
        c.title + "</strong><small>" + c.detail + "</small></div></li>";
    }
    setHTML("check-list", html);
  }

  /* ------------------------------------------------------------ 动画循环 */

  function advance(dtReal) {
    var seq = state.seq;
    if (!seq) return;
    var segs = seq.segments;
    if (!segs.length) return;
    if (anim.seg >= segs.length) {
      // 下一个扫描点
      nextScan();
      return;
    }
    var seg = segs[anim.seg];
    var vd = segVisualDuration(seg);
    anim.frac += dtReal * state.speed / vd;
    while (anim.frac >= 1 && anim.seg < segs.length) {
      anim.frac -= 1;
      anim.seg += 1;
      if (anim.seg >= segs.length) break;
      seg = segs[anim.seg];
      vd = segVisualDuration(seg);
    }
    if (anim.seg >= segs.length) {
      state.cursorT = seq.total_s;
      nextScan();
      return;
    }
    var s = segs[anim.seg];
    state.cursorT = s.t0 + (s.t1 - s.t0) * Math.max(0, Math.min(1, anim.frac));
  }

  function nextScan() {
    var res = state.result;
    if (!res) return;
    state.scanIndex = (state.scanIndex + 1) % res.taus.length;
    rebuildSequence();
    rebuildTrace();
    anim.seg = 0;
    anim.frac = 0;
    state.cursorT = 0;
  }

  function loop(now) {
    var dt = anim.last ? Math.min(0.05, (now - anim.last) / 1000) : 0;
    anim.last = now;
    if (state.playing) advance(dt);
    render();
    if (active) frameId = requestAnimationFrame(loop);
  }

  /* ------------------------------------------------------------ 事件绑定 */

  function refreshFromSliders() {
    setText("out-t1", String(state.params.t1_us));
    setText("out-tphi", String(state.params.tphi_us));
    setText("out-sigma", state.params.sigma_khz.toFixed(1));
    setText("out-detune", state.params.detune_mhz.toFixed(2));
    setText("out-pi", state.params.pi_ns.toFixed(0));
    setText("out-shots", String(state.params.shots));
    setText("out-readout", state.params.readout_pct.toFixed(1));
    setText("out-npi", String(state.nPi));
    $("hint-initial").textContent = state.template === "t1"
      ? (state.initial === "1" ? "T₁ 的标准做法：X 门制备 |1⟩，看 P₁ 回落。" : "初态不是 |1⟩ 时 T₁ 对比度会降低。")
      : "模板会从该初态继续执行 π/2 序列。";
  }

  function scheduleRebuild(delay) {
    clearTimeout(rebuildTimer);
    rebuildTimer = setTimeout(function () {
      rebuild();
    }, delay == null ? 120 : delay);
  }

  function bind() {
    $("scan").addEventListener("input", function(){
      if (!active) return;
      state.scanIndex = Number(this.value);
      rebuildSequence();
      rebuildTrace();
      seekTime(state.seq.total_s);
    });
    // 参数滑杆
    var map = [
      ["in-t1", "t1_us", "number"],
      ["in-tphi", "tphi_us", "number"],
      ["in-sigma", "sigma_khz", "number"],
      ["in-detune", "detune_mhz", "number"],
      ["in-pi", "pi_ns", "number"],
      ["in-shots", "shots", "number"],
      ["in-readout", "readout_pct", "number"],
    ];
    map.forEach(function (m) {
      var el = $(m[0]);
      el.addEventListener("input", function () {
        state.params[m[1]] = parseFloat(el.value);
        refreshFromSliders();
        scheduleRebuild();
      });
    });

    // CPMG N
    $("in-npi").addEventListener("input", function () {
      state.nPi = parseInt(this.value, 10);
      setText("out-npi", String(state.nPi));
      if (state.template === "cpmg") scheduleRebuild(40);
    });

    $("prep").addEventListener("change", function () {
      if (!active) return;
      state.initial = this.value;
      refreshFromSliders();
      scheduleRebuild(30);
    });

    // 数据来源
    document.querySelector(".source-list").addEventListener("click", function (e) {
      var b = e.target.closest("button[data-source]");
      if (!b) return;
      var src = b.dataset.source;
      if (src === "record") {
        // 按当前模板挑一条对应的示例记录：T1 记录给 T1，CPMG 记录给 CPMG-8。
        var sampleKey = state.template === "cpmg" ? "cpmg8" : "t1";
        state.record = makeSampleRecord(SAMPLES[sampleKey]);
        applyRecordParams(state.record);
        state.template = state.record.template || "t1";
        // 跨模板跳转时初态必须跟着模板走，否则 T₁ 会缺少 X 制备门。
        state.initial = state.template === "t1" ? "1" : "0";
        setTemplateUI();
        refreshFromSliders();
        state.source = "record";
        toast("已载入示例记录：" + state.record.note);
      } else if (src === "fit_only") {
        if (!state.record?.fit && (state.record || state.template !== "t1")) {
          toast("当前记录没有可显示的拟合值；可以导入含 fit 的记录"); return;
        }
        if (!state.record?.fit) {
          state.record = makeSampleRecord(SAMPLES.fitOnly);
          applyRecordParams(state.record);
          setTemplateUI(); refreshFromSliders();
        }
        state.source = "fit_only";
      } else {
        state.source = "model";
        state.record = null;
      }
      syncSourceButtons();
      state.scanIndex = -1;
      scheduleRebuild(30);
    });

    // 自检
    $("btn-check").addEventListener("click", function () {
      state.checkVisible = !state.checkVisible;
      $("check-panel").hidden = !state.checkVisible;
      if (state.checkVisible) renderChecks();
    });
    $("btn-close-check").addEventListener("click", function () {
      state.checkVisible = false;
      $("check-panel").hidden = true;
    });

    // 导出
    $("btn-export").addEventListener("click", exportTiming);

    // 窗口尺寸
    window.addEventListener("resize", function () {
      if (!active) return;
      views.bloch.resize();
      views.bloch.draw();
      views.trace.draw();
      views.timeline.draw();
    });

    // 键盘：空格播放/暂停，左右步进
    window.addEventListener("keydown", function (e) {
      if (!active || e.target.closest("input,select,button,a,summary,textarea")) return;
      if (e.code === "ArrowRight") {
        state.scanIndex = Math.min(state.result.taus.length - 1, state.scanIndex + 1);
        rebuildSequence(); rebuildTrace(); anim.seg = 0; anim.frac = 0;
      } else if (e.code === "ArrowLeft") {
        state.scanIndex = Math.max(0, state.scanIndex - 1);
        rebuildSequence(); rebuildTrace(); anim.seg = 0; anim.frac = 0;
      }
    });
  }

  /* ------------------------------------------------------------ UI 同步 */

  function setTemplateUI() {
    $("cpmg-row").hidden = state.template !== "cpmg";

    setText("in-npi", String(state.nPi));
    $("in-npi").value = String(state.nPi);

    syncInitialButtons();
  }

  function syncInitialButtons() {
    $("prep").replaceChildren(...Object.keys(M.INITIAL).map(function (v) { return new Option("|"+v+"⟩",v); }));
    $("prep").value = state.initial;
  }

  function isMeasurement() {
    return state.source === "record" && state.record && !state.record.simulated;
  }
  function measurementDescription() {
    if (state.record?.origin === "local_import") return state.record.simulated ? "文件声明为模拟记录。" : "扫描点和拟合值来自本地文件。";
    return "记录来自内置模拟示例。";
  }
  function syncSourceButtons() {
    Array.prototype.forEach.call(document.querySelectorAll(".source-list button"), function (b) {
      b.classList.toggle("active", b.dataset.source === state.source);
    });
    $("hint-source").textContent = state.source === "model"
      ? "由主方程现场生成，无实测数据。"
      : state.source === "fit_only"
        ? "只有拟合值：球图、轨迹均为模型演示，不冒充实测。"
        : measurementDescription();
    if (state.record?.filename) $("hint-source").textContent += " 文件：" + state.record.filename + (state.record.source ? " · 文件来源标记：" + state.record.source : "");
  }

  /* ------------------------------------------------------------ 记录处理 */

  function makeSampleRecord(sample) {
    var rec = JSON.parse(JSON.stringify(sample));
    rec.simulated = true;
    if (rec.source === "fit_only") return rec;
    // 用记录参数生成一份"实测"扫描点（带散粒噪声），格式与导入一致。
    var m = M.createModel({
      t1_s: rec.params.t1_us * 1e-6,
      tphi_s: rec.params.tphi_us * 1e-6,
      detuning_hz: rec.params.detune_mhz * 1e6,
      pi_time_s: rec.params.pi_ns * 1e-9,
      readoutError0: 0.0075, readoutError1: 0.015,
    });
    var ens = M.buildNoiseEnsemble({ sigma_hz: rec.params.sigma_khz * 1e3, f_low_hz: 1e3, f_high_hz: 3e5, tones: 40, samples: 36, seed: 20261126 });
    var r = X.runExperiment({
      template: rec.template, model: m, ensemble: ens,
      nPi: rec.nPi || 1, initial: rec.template === "t1" ? "1" : "0",
      shots: 4000, points: 61, seed: 99,
    });
    rec.points = r.taus.map(function (t, i) {
      return { t_us: t * 1e6, p1: +r.p1Meas[i].toFixed(4), sigma: +r.sigma[i].toFixed(4) };
    });
    rec.fit = {
      name: X.TEMPLATES[rec.template].fitLabel,
      quantity: r.fit.quantity,
      value_us: +(r.fit.tau * 1e6).toFixed(2),
      r2: +r.fit.r2.toFixed(4),
    };
    return rec;
  }

  var parameterControls = {
    t1_us:"in-t1", tphi_us:"in-tphi", sigma_khz:"in-sigma", detune_mhz:"in-detune",
    pi_ns:"in-pi", shots:"in-shots", readout_pct:"in-readout",
  };
  var maxImportBytes = 512 * 1024, maxImportPoints = 2049, importRequest = 0;

  function checkedNumber(v, title, lo, hi, integer) {
    if (typeof v !== "number" || !Number.isFinite(v) || v < lo || v > hi || (integer && !Number.isInteger(v))) {
      throw new Error(title + " 数值无效");
    }
    return v;
  }

  function checkQubit(value) {
    if (typeof value !== "string" || !value.trim() || value.length > 80 || /[\x00-\x1f]/.test(value)) {
      throw new Error("比特编号无效");
    }
    return value.trim();
  }

  function modelParams(input, required) {
    if (!input || typeof input !== "object" || Array.isArray(input)) throw new Error("模型参数格式无效");
    var out = {};
    Object.keys(parameterControls).forEach(function (k) {
      if (!Object.hasOwn(input,k) && !required) return;
      var slider = $(parameterControls[k]);
      out[k] = checkedNumber(input[k], slider.labels[0]?.textContent.trim() || k,
        Number(slider.min), Number(slider.max), k === "shots");
    });
    return out;
  }

  function applyRecordParams(rec) {
    Object.keys(rec.params).forEach(function (k) { state.params[k] = rec.params[k]; });
    Object.keys(parameterControls).forEach(function (k) { $(parameterControls[k]).value = state.params[k]; });
    if (rec.nPi != null) state.nPi = rec.nPi;
    $("in-npi").value = state.nPi;
    state.qubit = rec.qubit;
    $("in-qubit").value = rec.qubit;
    setText("chip-qubit", rec.qubit);
  }

  function parseRecord(name, text, context) {
    var trimmed = text.trim(), obj, points;
    if (/^[{\[]/.test(trimmed) || /\.json$/i.test(name)) {
      obj = JSON.parse(trimmed);
      if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw new Error("需要单条 JSON 记录");
      if (obj.schema != null && obj.schema !== "bloch-lab-record/1") throw new Error("无法识别的记录格式 " + String(obj.schema).slice(0,60));
      points = obj.points == null ? [] : obj.points;
    } else {
      if (!context.template) throw new Error("请先选择 T₁、Ramsey、Echo 或 CPMG，再导入 CSV");
      var lines = trimmed.split(/\r?\n/).map(function (l) {return l.trim();}).filter(function (l) {return l && !l.startsWith("#");});
      var start = lines.length && /^(?:t|tau)_us[,;\s]/i.test(lines[0]) ? 1 : 0;
      var split = function (row) {return row.includes(",") ? row.split(",") : row.includes(";") ? row.split(";") : row.split(/\s+/);};
      if (start && !/^(t_us|tau_us),p1(,sigma)?$/.test(split(lines[0]).map(function(v){return v.trim().toLowerCase();}).join(","))) throw new Error("CSV 列应为 t_us,p1 或 t_us,p1,sigma");
      if (lines.length - start > maxImportPoints) throw new Error("最多支持 " + maxImportPoints + " 个扫描点");
      points = lines.slice(start).map(function (row,i) {
        var fields=split(row).map(function(v){return v.trim();});
        if (fields.length < 2 || fields.length > 3 || fields.some(function(v){return !v;})) throw new Error("CSV 第 " + (start+i+1) + " 行格式无效");
        return {t_us:Number(fields[0]),p1:Number(fields[1]),sigma:fields.length>2 ? Number(fields[2]) : 0};
      });
      obj = {template:context.template, qubit:context.qubit, initial:context.initial, nPi:context.nPi};
    }
    var proc = Object.keys(X.TEMPLATES).find(function(k){return X.TEMPLATES[k].procedure === obj.procedure;});
    if (Object.hasOwn(obj,"procedure") && !proc) throw new Error("未知相干实验方法");
    var template = Object.hasOwn(obj,"template") ? obj.template : proc || context.template;
    if (typeof template !== "string" || !Object.hasOwn(X.TEMPLATES,template)) throw new Error("请选择或在记录中指定相干实验");
    if (proc && template !== proc) throw new Error("实验方法与模板不一致");
    if (!Array.isArray(points) || points.length > maxImportPoints) throw new Error("扫描点必须为数组，最多 " + maxImportPoints + " 点");
    points = points.map(function(p,i) {
      if (!p || typeof p !== "object") throw new Error("第 " + (i+1) + " 个扫描点格式无效");
      var label = "第 " + (i+1) + " 点";
      return {t_us:checkedNumber(p.t_us ?? p.tau_us,label+" 等待时间（0 至 10,000,000 μs）",0,10000000),
        p1:checkedNumber(p.p1 ?? p.value,label+" 激发态概率",0,1),
        sigma:p.sigma == null ? 0 : checkedNumber(p.sigma,label+" 不确定度",0,Number.MAX_SAFE_INTEGER)};
    });
    // Sort complete observations together; never pair an ordered time axis with an unordered probability or error bar.
    points.sort(function(a,b){return a.t_us-b.t_us;});
    if (points.some(function(p,i){return i && p.t_us === points[i-1].t_us;})) throw new Error("有重复等待时间，请按同一采集条件核对扫描点");
    var fit = obj.fit;
    if (fit != null) {
      if (typeof fit !== "object" || Array.isArray(fit)) throw new Error("拟合结果格式无效");
      checkedNumber(fit.value_us,"拟合时间（μs）",Number.MIN_VALUE,Number.MAX_SAFE_INTEGER);
      if (fit.r2 != null) checkedNumber(fit.r2,"拟合 R²",-Number.MAX_VALUE,1);
      if (fit.quantity != null && (typeof fit.quantity !== "string" || !fit.quantity.trim() || fit.quantity.length>48)) throw new Error("拟合量名称无效");
      var quantities={t1:["T1","T₁"],ramsey:["T2*","T2star","T₂*","T₂⁎"],echo:["T2","T2E","T2echo","T₂"],cpmg:["T2","T2CPMG","T₂"]};
      if (fit.quantity && !quantities[template].some(function(v){return v.toLowerCase()===fit.quantity.toLowerCase();})) throw new Error("拟合量与实验方法不一致");
      fit={name:typeof fit.name === "string" ? fit.name.slice(0,120) : "", quantity:fit.quantity || null, value_us:fit.value_us, r2:fit.r2 ?? null};
    }
    if (!fit && points.length === 0) throw new Error("缺少扫描点或以 μs 表示的拟合结果");
    var initial = obj.initial ?? (template==="t1" ? "1" : "0");
    if (typeof initial!=="string" || !Object.hasOwn(M.INITIAL,initial)) throw new Error("不支持的初态");
    var nPi = obj.nPi ?? obj.pi_pulses;
    if (nPi != null) checkedNumber(nPi,"重聚焦脉冲数",1,16,true);
    if ((template==="cpmg" || template==="echo") && points.length*48*(2*(template==="cpmg" ? nPi ?? state.nPi : 1)+4)>400000)
      throw new Error("当前点数与重聚焦脉冲数超出交互计算量，请分段导入");
    var source=typeof obj.source === "string" ? obj.source.slice(0,120) : "";
    return {qubit:checkQubit(obj.qubit ?? context.qubit),procedure:X.TEMPLATES[template].procedure,template:template,
      initial:initial,nPi:nPi,params:modelParams(obj.params ?? {},false),fit:fit || null,points:points,
      filename:name.slice(0,240),source:source,note:typeof obj.note === "string" ? obj.note.slice(0,1024) : "",
      simulated:obj.simulated===true || /^(simulated|simulation|model|demo|synthetic|test_only)$/i.test(source),origin:"local_import"};
  }

  function snapshot() {
    if (!active || state.source !== "model" || state.record) throw new Error("只能保存模型演示；导入和模拟记录保留其原始来源");
    return {parameters:{initial:state.initial,nPi:state.nPi,qubit:state.qubit,params:{...state.params}},
      cursor:{index:state.scanIndex,frac:state.seq.total_s ? state.cursorT/state.seq.total_s : 0,speed:state.speed}};
  }

  function restore(saved) {
    if (!active || !saved || saved.scene !== state.template) throw new Error("模型场景与当前相干实验不一致");
    var p=saved.parameters, cursor=saved.cursor;
    if (!p || !cursor || typeof p.initial!=="string" || !Object.hasOwn(M.INITIAL,p.initial)) throw new Error("缺少有效初态或时间游标");
    var qubit=checkQubit(p.qubit), params=modelParams(p.params,true);
    var nPi=checkedNumber(p.nPi,"重聚焦脉冲数",1,16,true);
    var index=checkedNumber(cursor.index,"扫描点序号",0,X.POINTS_BY_TEMPLATE[state.template]-1,true);
    var frac=checkedNumber(cursor.frac,"时间游标",0,1);
    if (![0.5,1,2].includes(cursor.speed)) throw new Error("播放速度无效");
    clearTimeout(rebuildTimer);
    selectionVersion++;
    state.record=null; state.source="model"; state.initial=p.initial;
    applyRecordParams({params:params,nPi:nPi,qubit:qubit});
    state.scanIndex=index; state.speed=cursor.speed; $("in-speed").value=String(cursor.speed);
    setTemplateUI(); refreshFromSliders(); syncSourceButtons(); rebuild();
    seekTime(state.seq.total_s*frac);
  }

  /* ------------------------------------------------------------ 导出时序 */

  function exportTiming() {
    if (!state.seq) return;
    var seq = state.seq;
    var payload = {
      schema: "bloch-lab-timing/1",
      exportedAt: new Date().toISOString(),
      source:state.record ? {kind:state.record.origin || "builtin_example",file:state.record.filename || null,simulated:!!state.record.simulated,recordSource:state.record.source || null} : {kind:"model"},
      physicalAccepted:false,
      qubit: state.qubit,
      procedure: X.TEMPLATES[state.template].procedure,
      template: state.template,
      nPi: state.template === "cpmg" ? state.nPi : 1,
      initial: state.initial,
      model: {
        t1_us: state.params.t1_us,
        tphi_us: state.params.tphi_us,
        t2intrinsic_us: +(model.t2_s * 1e6).toFixed(3),
        detuning_mhz: state.params.detune_mhz,
        pi_ns: state.params.pi_ns,
        sigma_lowfreq_khz: state.params.sigma_khz,
      },
      scanTau_us: +(seq.tau_s * 1e6).toFixed(4),
      total_us: +(seq.total_s * 1e6).toFixed(4),
      nativeWindow_us: +(X.NATIVE_WINDOW_S * 1e6).toFixed(2),
      fitsNativeWindow: seq.total_s <= X.NATIVE_WINDOW_S,
      piCount: seq.piCount,
      pi2Count: seq.pi2Count,
      segments: seq.segments.map(function (s) {
        return {
          kind: s.kind,
          role: s.role,
          label: s.label,
          t0_us: +(s.t0 * 1e6).toFixed(5),
          t1_us: +(s.t1 * 1e6).toFixed(5),
          duration_us: +(s.duration * 1e6).toFixed(5),
          theta_deg: s.kind === "pulse" ? +(s.theta * 180 / Math.PI).toFixed(3) : null,
          axis_deg: s.kind === "pulse" ? +(s.phi * 180 / Math.PI).toFixed(3) : null,
        };
      }),
      checks: X.selfCheck(model).map(function (c) {
        return { id: c.id, title: c.title, pass: c.pass, detail: c.detail };
      }),
    };
    var blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "bloch-lab_" + payload.procedure + "_N" + payload.nPi + ".json";
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1500);
    toast("已导出时序 JSON，可用于与现场标定代码核对");
  }

  /* ---------------------------------------------------------------- 启动 */

  function init() {
    views.bloch = window.BlochView.create($("bloch"));
    views.timeline = window.TimelineView.create($("timeline"), {
      onScrub: seekTime
    });
    views.trace = window.TraceView.create($("trace"));

    // 自定义曲线拖拽（选择扫描点）
    var cv = $("trace");
    var dragging = false;
    cv.addEventListener("pointerdown", function (e) {
      dragging = true;
      cv.setPointerCapture(e.pointerId);
      scrubTrace(e);
    });
    cv.addEventListener("pointermove", function (e) { if (dragging) scrubTrace(e); });
    cv.addEventListener("pointerup", function (e) {
      dragging = false;
      try { cv.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
    });
    cv.addEventListener("pointercancel", function () { dragging = false; });

    $("in-qubit").addEventListener("input", function () {
      if (!active) return;
      state.qubit = this.value.trim() || "Q0";
      if (state.record && state.record.qubit !== state.qubit) {
        state.record=null; state.source="model"; syncSourceButtons(); scheduleRebuild(0);
      }
      setText("chip-qubit", state.qubit);
    });

    // 参数初值
    state.params.t1_us = parseFloat($("in-t1").value);
    state.params.tphi_us = parseFloat($("in-tphi").value);
    state.params.sigma_khz = parseFloat($("in-sigma").value);
    state.params.detune_mhz = parseFloat($("in-detune").value);
    state.params.pi_ns = parseFloat($("in-pi").value);
    state.params.shots = parseFloat($("in-shots").value);
    state.params.readout_pct = parseFloat($("in-readout").value);

    bind();
    window.__blochLab = state;
    window.__labViews = views;
  }

  function seekTime(t) {
    state.playing = false;
    $("run").textContent = "播放";
    state.cursorT = Math.max(0, Math.min(state.seq.total_s,t));
    var sg = segmentAt(state.cursorT);
    if (sg) {
      anim.seg = sg.index;
      anim.frac = sg.seg.duration ? (state.cursorT-sg.seg.t0)/sg.seg.duration : 0;
    }
    render();
  }

  function activate(template) {
    if (!views.bloch) init();
    clearTimeout(rebuildTimer);
    selectionVersion++;
    active = true;
    state.qubit = $("in-qubit").value.trim() || "Q0";
    if (state.template !== template || (state.record && state.record.qubit !== state.qubit)) {
      state.template = template;
      state.initial = template === "t1" ? "1" : "0";
      state.record = null;
      state.source = "model";
      state.scanIndex = -1;
    }
    state.speed = Number($("in-speed").value);
    setTemplateUI();
    refreshFromSliders();
    syncSourceButtons();
    rebuild();
    seekTime(0);
    cancelAnimationFrame(frameId);
    anim.last = 0;
    frameId = requestAnimationFrame(loop);
  }
  function deactivate() {
    active = false;
    selectionVersion++;
    cancelAnimationFrame(frameId);
    clearTimeout(rebuildTimer);
    state.playing = false;
    state.checkVisible = false;
    $("check-panel").hidden = true;
  }
  // Bind the local file control even before the first coherence scene is activated.
  $("file-input").addEventListener("change", async function(e) {
    var file=e.target.files && e.target.files[0];
    e.target.value="";
    if (!file) return;
    var request=++importRequest, version=selectionVersion, sceneHash=location.hash;
    var context={template:active ? state.template : null,qubit:$("in-qubit").value.trim(),initial:state.initial,nPi:state.nPi};
    try {
      if (file.size > maxImportBytes) throw new Error("单个记录最多 512 KiB");
      var text=await file.text();
      if (request!==importRequest || version!==selectionVersion || location.hash!==sceneHash || $("in-qubit").value.trim()!==context.qubit) return;
      var rec=parseRecord(file.name,text,context);
      if (!active || state.template!==rec.template) window.dispatchEvent(new CustomEvent("lab-record-select",{detail:rec.template}));
      if (!active || state.template!==rec.template) throw new Error("未能切换到记录对应的实验");
      clearTimeout(rebuildTimer);
      state.record=rec; state.source=rec.points.length ? "record" : "fit_only";
      state.initial=rec.initial; state.playing=false;
      applyRecordParams(rec); state.scanIndex=-1;
      setTemplateUI(); refreshFromSliders(); syncSourceButtons(); rebuild(); seekTime(0);
      toast("已导入 " + file.name + "（" + (rec.points.length ? rec.points.length+" 点" : "仅拟合值") + "）");
    } catch(err) { toast("导入失败：" + err.message); }
  });

  window.CoherenceBench = {activate:activate, deactivate:deactivate, snapshot:snapshot, restore:restore,
    seek:function(f){seekTime(f*state.seq.total_s);},
    toggle:function(){
      if (!state.playing && state.cursorT >= state.seq.total_s) seekTime(0);
      state.playing = !state.playing;
      state.speed = Number($("in-speed").value);
      anim.last = 0;
      $("run").textContent = state.playing ? "暂停" : "播放";
    },
    speed:function(){state.speed=Number($("in-speed").value);}
  };

  function scrubTrace(e) {
    if (!state.result) return;
    var rect = $("trace").getBoundingClientRect();
    var x = e.clientX - rect.left;
    var frac = (x - 42) / Math.max(1, rect.width - 54);
    frac = Math.max(0, Math.min(1, frac));
    var res = state.result;
    var idx = nearestIndex(res.taus, frac * res.taus[res.taus.length-1]);
    state.playing = false;
    $("run").textContent = "播放";
    state.scanIndex = idx;
    rebuildSequence();
    rebuildTrace();
    seekTime(state.seq.total_s);
  }

})();


