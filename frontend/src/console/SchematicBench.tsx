import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, CircuitBoard, Minus, Pause, Play, Plus } from "lucide-react";
import type { BlochTrack, Catalog, Detail, LocalState, Run, Stage } from "./model";
import { chipLabel, loadBloch, pointLabel } from "./model";
import SchematicSheet from "./SchematicSheet";
import type { Instrument } from "./SchematicSheet";
import SchematicTraces, { DriveTrace } from "./SchematicTraces";
import {
  activeEvents,
  compact,
  cwOf,
  elapsedNs,
  hasWave,
  playbackFraction,
  pulseOf,
  snapshot,
  stageTime,
  stateAt,
  timing,
  zooms,
} from "./schematicData";
import type { DrawingZoom } from "./schematicData";
import "./schematic.css";

type Props = {
  catalog: Catalog;
  syncLocation?: boolean;
  run?: Run;
  detail?: Detail;
  index: number;
  stage: Stage;
  scanning: boolean;
  onScan: () => void;
  onPoint: (i: number) => void;
  onManual: () => void;
};
const labels: Record<DrawingZoom, string> = { 1: "设备总览", 2: "端口接线图", 4: "芯片局部详图" };
const defaultZoom = (): DrawingZoom => {
  const z = Number(new URLSearchParams(location.search).get("zoom"));
  return z === 2 || z === 4 ? z : 1;
};
function changeURL(key: string, value?: string) {
  const url = new URL(location.href);
  if (value === undefined) url.searchParams.delete(key);
  else url.searchParams.set(key, value);
  if (url.href !== location.href) window.history.replaceState(null, "", url);
}
const ground: LocalState = [0, 0, 1, 1];
const vecNum = (n: number) => (Math.abs(n) < 0.0005 ? "0.000" : n.toFixed(3));

export default function SchematicBench({
  catalog,
  syncLocation = true,
  run,
  detail,
  index,
  stage,
  scanning,
  onScan,
  onPoint,
  onManual,
}: Props) {
  const p = pulseOf(detail),
    cw = cwOf(detail),
    program = run?.program;
  const [zoom, setZoom] = useState<DrawingZoom>(() => syncLocation ? defaultZoom() : 1);
  const zoomRef = useRef(zoom);
  const [focus, setFocus] = useState<Instrument>("chip");
  const [peer, setPeer] = useState(() => syncLocation ? new URLSearchParams(location.search).get("target") ?? "" : "");
  const target = peer === run?.recipe.partner && p?.partnerReadout ? peer : (run?.qubit ?? "DUT");
  const targetIndex = run && target !== run.qubit ? 1 : 0;
  const receiver = useMemo(
    () =>
      p && run
        ? targetIndex && p.partnerReadout
          ? p.partnerReadout
          : { ...p, unit: run.unit, target }
        : undefined,
    [p, targetIndex, run, target],
  );
  const nodes = useMemo(() => timing(run, p), [run, p]),
    end = nodes.at(-1) ?? 0;
  const key = [run?.id, index, stage].join("/");
  const [clock, setClock] = useState(() => {
    const raw = syncLocation ? new URLSearchParams(location.search).get("t") : null;
    const value = raw !== null && /^\d+$/.test(raw) ? Math.min(end, Number(raw)) : stageTime(p, stage);
    return { key, value };
  });
  const time = clock.key === key ? clock.value : stageTime(p, stage);
  const [playKey, setPlayKey] = useState(""),
    playing = playKey === key;
  const base = useRef(0),
    lastTime = useRef(time);
  const pane = useRef<HTMLDivElement>(null),
    [width, setWidth] = useState(800);
  const [track, setTrack] = useState<BlochTrack>(),
    [issue, setIssue] = useState(""),
    [attempt, setAttempt] = useState(0);
  const matched = track && track.id === run?.id && track.index === index ? track : undefined;

  const saveLocation = useCallback((key: string, value?: string) => {
    if (syncLocation) changeURL(key, value);
  }, [syncLocation]);

  useLayoutEffect(() => {
    const el = pane.current;
    if (!el) return;
    const resize = () => {
      const width = el.clientWidth;
      if (width) setWidth(width);
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    setPlayKey("");
    saveLocation(
      "t",
      clock.key === key && clock.value !== stageTime(p, stage) ? String(clock.value) : undefined,
    );
  }, [key, saveLocation]);
  useEffect(() => {
    if (scanning) setPlayKey("");
  }, [scanning]);
  useEffect(() => {
    if (!playing) return;
    const start = performance.now(),
      duration = Math.min(12000, Math.max(3500, (nodes.length - 1) * 1280));
    let id = 0,
      last = -100;
    const tick = (now: number) => {
      const u = Math.min(1, base.current + (now - start) / duration);
      if (now - last >= 36 || u === 1) {
        last = now;
        const value = elapsedNs(nodes, u);
        lastTime.current = value;
        setClock({ key, value });
      }
      if (u < 1) id = requestAnimationFrame(tick);
      else {
        setPlayKey("");
        saveLocation("t", String(end));
      }
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [playing, key, nodes, end, saveLocation]);
  useEffect(() => {
    if (zoom !== 4 || !run || !p || matched) return;
    const ctrl = new AbortController();
    setIssue("");
    loadBloch(run.id, index, ctrl.signal)
      .then((value) => {
        if (!ctrl.signal.aborted && value.id === run.id && value.index === index) setTrack(value);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setIssue(String(e.message ?? e));
      });
    return () => ctrl.abort();
  }, [zoom, p, run, index, matched, attempt]);

  const goZoom = useCallback((v: DrawingZoom) => {
    zoomRef.current = v;
    setZoom(v);
    saveLocation("zoom", v === 1 ? undefined : String(v));
  }, [saveLocation]);
  const zoomBy = useCallback(
    (d: number) => {
      const zoom = zoomRef.current;
      const next = zooms[Math.max(0, Math.min(2, zooms.indexOf(zoom) + d))];
      if (zoom === next) return false;
      goZoom(next);
      return true;
    },
    [goZoom],
  );
  useEffect(() => {
    const el = pane.current;
    if (!el) return;
    let last = -1000,
      acc = 0,
      gap = 0;
    const wheel = (e: WheelEvent) => {
      const zoom = zoomRef.current;
      const dir = e.deltaY < 0 ? 1 : -1;
      if ((zoom === 1 && dir < 0) || (zoom === 4 && dir > 0)) return;
      e.preventDefault();
      if (performance.now() - last < 230) return;
      acc += e.deltaY * (e.deltaMode === 1 ? 16 : e.ctrlKey ? 5 : 1);
      if (Math.abs(acc) >= 24) {
        last = performance.now();
        zoomBy(acc < 0 ? 1 : -1);
        acc = 0;
      }
    };
    const distance = (t: TouchList) => Math.hypot(t[1].clientX - t[0].clientX, t[1].clientY - t[0].clientY);
    const start = (e: TouchEvent) => {
      if (e.touches.length === 2) {
        e.preventDefault();
        gap = distance(e.touches);
      }
    };
    const move = (e: TouchEvent) => {
      if (e.touches.length !== 2) return;
      e.preventDefault();
      const d = distance(e.touches);
      if (gap && (d / gap > 1.22 || d / gap < 0.81)) zoomBy(d > gap ? 1 : -1);
      if (!gap || d / gap > 1.22 || d / gap < 0.81) gap = d;
    };
    const stop = () => {
      gap = 0;
    };
    el.addEventListener("wheel", wheel, { passive: false });
    el.addEventListener("touchstart", start, { passive: false });
    el.addEventListener("touchmove", move, { passive: false });
    el.addEventListener("touchend", stop);
    el.addEventListener("touchcancel", stop);
    return () => {
      el.removeEventListener("wheel", wheel);
      el.removeEventListener("touchstart", start);
      el.removeEventListener("touchmove", move);
      el.removeEventListener("touchend", stop);
      el.removeEventListener("touchcancel", stop);
    };
  }, [zoomBy]);
  function setTime(t: number) {
    onManual();
    setPlayKey("");
    const value = Math.round(Math.max(0, Math.min(end, t)));
    setClock({ key, value });
    saveLocation("t", String(value));
  }
  function play() {
    if (cw) {
      onScan();
      return;
    }
    if (playing) {
      setPlayKey("");
      saveLocation("t", String(lastTime.current));
      return;
    }
    onManual();
    const value = time >= end ? 0 : time;
    base.current = playbackFraction(nodes, value);
    lastTime.current = value;
    setClock({ key, value });
    setPlayKey(key);
  }
  function inspect(which: Instrument) {
    setFocus(which);
    goZoom(which === "chip" ? 4 : 2);
  }
  const events = p?.events ?? program?.events;
  const xyEvents = useMemo(
    () => events?.filter((e) => e.channel === "XY " + target && hasWave(e.wave)),
    [events, target],
  );
  const biasEvents = useMemo(
    () => events?.filter((e) => e.channel.startsWith("Z") || e.channel.startsWith("Coupler")) ?? [],
    [events],
  );
  const hasXY = xyEvents ? xyEvents.length > 0 : hasWave(p?.xy),
    bias = biasEvents.length > 0;
  const xyActive = xyEvents
    ? activeEvents(xyEvents, time).length > 0
    : !!p && hasXY && time >= (p.xyStartNs ?? 0) && time < (p.xyStartNs ?? 0) + p.xy.i.length * p.dtNs;
  const gate = p?.gateNs,
    readStart = p?.readStartNs ?? 0,
    readEnd = readStart + Number(run?.recipe.controls.readWidthNs ?? 0);
  const inGate = gate && time >= gate[0] && time < gate[1];
  const paths = {
    in: !run || !!cw || !!p,
    out: !run || !!cw || !!p,
    xy: hasXY || (!run && focus !== "vna"),
    bias,
  };
  const active = {
    xy: xyActive,
    in: !!cw || (!!p && time >= readStart && time < readEnd),
    out: !!cw || (!!p && time > readStart && time <= end),
    bias: activeEvents(biasEvents, time).length > 0,
  };
  const observed = stateAt(matched, time, targetIndex);
  const frozen = useMemo(() => (p ? snapshot(p, targetIndex) : undefined), [p, targetIndex]);
  const awaiting = !!p && !matched && !issue && time < readStart;
  const vector = cw || (awaiting && !time) ? ground : awaiting ? undefined : (observed?.state ?? frozen);
  const stateLabel = !run
    ? "机台待机 · 等待实验制备"
    : cw
      ? "网分探腔 · 模型设定基态"
      : program
        ? "只有编译控制，无状态采样"
        : awaiting
          ? time
            ? "模型轨迹核对中"
            : "模型初始基态"
          : !matched || matched.kind === "snapshot"
            ? "归档读出前末态"
            : time >= readStart
              ? "读出前制备末态"
              : matched.kind === "samples"
                ? "LeeQ 逐样本模型态"
                : "控制段末态";
  const pointCoordinate = !run
    ? ""
    : cw
      ? compact(cw.x, 4) + " MHz"
      : run.axisUnit !== undefined
        ? compact(run.points[index]?.x ?? 0) + " " + run.axisUnit
        : run.experiment === "rabi"
          ? compact(run.points[index]?.x ?? 0) + " a.u."
          : compact(run.points[index]?.x ?? 0) + " MHz";
  const phase = cw
    ? "P1 发射 → 读出腔 → P2 接收"
    : program
      ? active.bias
        ? "Z / 耦合控制"
        : "编译控制时序"
      : inGate
        ? "ADC 积分中"
        : active.xy
          ? "XY 驱动 " + target
          : active.in
            ? "Read in 激励读出腔"
            : active.out
              ? "读出关断 · 腔尾波"
              : active.bias
                ? "偏置 / 耦合控制"
                : "自由演化";
  const reading = cw
    ? "S₂₁ " + compact(cw.magnitudeDb, 3) + " dB · Δφ " + compact(cw.phaseDeg, 2) + "°"
    : receiver
      ? "I " + compact(receiver.i, 5) + " · Q " + compact(receiver.q, 5) + " " + receiver.unit
      : "无 ADC Reading";
  const focusText =
    focus === "adc"
      ? cw
        ? "网分 P2 接收，ADC 待机"
        : program
          ? "本配方仅编译控制"
          : "返回信号下变频后进入 ADC 积分窗"
      : focus === "vna"
        ? cw
          ? "P1 发射连续波，P2 测量复透射"
          : "脉冲配方中网分待机"
        : focus === "awg"
          ? cw
            ? "连续波由网分发射，AWG 待机"
            : "微波源按归档控制时序驱动各输出端口"
          : "";
  return (
    <section
      className="drawing-panel"
      aria-label="交互信号原理图"
      data-zoom={zoom}
      data-run={run?.id}
      data-point={index}
    >
      <div className="sd-head">
        <div>
          <CircuitBoard aria-hidden="true" size={20} />
          <h2>{labels[zoom]}</h2>
          <span className="sd-head-ref">F8 / {run ? chipLabel(run.chip) + " · " + target : "机台待机"}</span>
        </div>
        <div className="sd-zoom" aria-label="图纸缩放">
          <button aria-label="缩小图纸" disabled={zoom === 1} onClick={() => zoomBy(-1)}>
            <Minus size={16} />
          </button>
          <output aria-live="polite">{zoom}×</output>
          <button aria-label="放大图纸" disabled={zoom === 4} onClick={() => zoomBy(1)}>
            <Plus size={16} />
          </button>
        </div>
      </div>
      <div
        className={"sd-paper z" + zoom}
        tabIndex={0}
        aria-label="绘图区，使用加减键或滚轮缩放"
        ref={pane}
        onKeyDown={(e) => {
          if (["+", "=", "-", "0"].includes(e.key)) {
            e.preventDefault();
            if (e.key === "0") goZoom(1);
            else zoomBy(e.key === "-" ? -1 : 1);
          }
        }}
      >
        {zoom !== 1 && (
          <div className="sd-coordinates" aria-hidden="true">
            <span>A</span>
            <span>B</span>
            <span>C</span>
            <span>D</span>
          </div>
        )}
        <SchematicSheet
          width={width}
          zoom={zoom}
          vna={!!cw || (!run && focus === "vna")}
          standby={!run}
          program={!!program}
          target={target}
          paths={paths}
          active={active}
          moving={!!cw ? scanning : playing}
          station={run?.station ?? catalog.station}
          onInspect={inspect}
          vector={vector}
          time={time}
          statePath={matched}
          targetIndex={targetIndex}
        />
        {zoom === 1 && <div className="sd-inset-hint">滚轮或双指缩放 · 点击器件看详图</div>}
        {zoom === 2 && run && focusText && <p className="sd-focus">{focusText}</p>}
        {zoom === 4 && (
          <div
            className="sd-state"
            data-model-kind={
              !run ? "standby" : cw ? "ground" : (matched?.kind ?? (program ? "program" : "snapshot"))
            }
          >
            <b>{stateLabel}</b>
            {observed && matched?.kind !== "snapshot" && <span>{compact(observed.time)} ns</span>}
            {vector && vector[3] > 1e-8 ? (
              <>
                <code>
                  x {vecNum(vector[0] / vector[3])}　y {vecNum(vector[1] / vector[3])}　z{" "}
                  {vecNum(vector[2] / vector[3])}
                </code>
                <span>
                  P(1) {vecNum((vector[3] - vector[2]) / 2)}
                  {p && p.rho.real.length > 2 ? " · 计算子空间权重 " + vecNum(vector[3]) : ""}
                </span>
              </>
            ) : vector ? (
              <span>计算子空间权重为零</span>
            ) : null}
            {p &&
              !matched &&
              (issue ? (
                <button className="text-btn" onClick={() => setAttempt((a) => a + 1)}>
                  重新计算轨迹
                </button>
              ) : (
                <span>正在核对模型轨迹…</span>
              ))}
          </div>
        )}
      </div>
      {zoom === 2 && focus === "awg" && p && hasXY && (
        <DriveTrace p={p} events={xyEvents} target={target} time={time} onTime={setTime} />
      )}
      {zoom === 2 && <SchematicTraces cw={cw} p={p} receiver={receiver} time={time} onTime={setTime} />}
      {zoom !== 1 && (
        <div className="sd-titleblock">
          <span>
            图名 <b>{labels[zoom]}</b>
          </span>
          <span>
            图页 <b>{zoom === 2 ? "2" : "3"} / 3</b>
          </span>
          {run && (
            <span>
              记录 <b>{run.id.slice(-8)}</b>
            </span>
          )}
        </div>
      )}
      {run && (
        <>
          <div className="sd-transport">
            <div className="sd-player">
              <button
                className="sd-play"
                aria-pressed={!!cw ? scanning : playing}
                onClick={play}
                disabled={!cw && !end}
              >
                {(cw ? scanning : playing) ? <Pause size={15} /> : <Play size={15} />}
                {(cw ? scanning : playing) ? "暂停" : cw ? "播放扫频" : "播放时序"}
              </button>
              <label>
                <span>{cw ? "探测频率" : "序列时间"}</span>
                <input
                  type="range"
                  aria-label={cw ? "原理图扫频点" : "原理图时序游标"}
                  value={cw ? index : time}
                  min={0}
                  max={cw ? run.count - 1 : end}
                  step={1}
                  onChange={(e) => (cw ? onPoint(+e.target.value) : setTime(+e.target.value))}
                />
              </label>
              <output>{cw ? compact(cw.x) + " MHz" : time + " ns"}</output>
            </div>
            {!program && (
              <div className="sd-point">
                <button
                  aria-label="原理图上一个扫描点"
                  disabled={index === 0}
                  onClick={() => onPoint(index - 1)}
                >
                  <ChevronLeft size={15} />
                </button>
                <span>点 {pointLabel(index, run.count)}</span>
                <button
                  aria-label="原理图下一个扫描点"
                  disabled={index >= run.count - 1}
                  onClick={() => onPoint(index + 1)}
                >
                  <ChevronRight size={15} />
                </button>
              </div>
            )}
            {p?.partnerReadout && (
              <label className="sd-channel">
                通道{" "}
                <select
                  aria-label="图纸接收通道"
                  value={target}
                  onChange={(e) => {
                    setPeer(e.target.value);
                    saveLocation("target", e.target.value);
                  }}
                >
                  <option>{run.qubit}</option>
                  <option>{p.partnerReadout.target}</option>
                </select>
              </label>
            )}
          </div>
          <div className="sd-readings">
            <b>{phase}</b>
            <span>
              {!cw && !program && <>{pointCoordinate}　·　</>}
              {!cw && !program ? "归档 Reading　" : ""}
              {reading}
            </span>
          </div>
        </>
      )}
    </section>
  );
}
