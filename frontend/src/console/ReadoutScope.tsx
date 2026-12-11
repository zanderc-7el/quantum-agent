import { useEffect, useState } from "react";
import { AudioWaveform, Download } from "lucide-react";
import Plot, { Legend } from "./Plot";
import type { IQ, PulsePoint, Receiver, Run, VnaPoint, Wave } from "./model";
import { cyan, download, gold, precision } from "./model";

const windows: Record<string, string> = {
  full: "整段",
  rise: "激励前沿",
  gate: "积分窗",
  tail: "关断与尾波",
};
const components: Record<string, Component> = { iq: "I/Q", amplitude: "幅度", phase: "相位" };
function scopeParam(key: string) {
  return new URLSearchParams(location.search).get(key) ?? "";
}
function sampleParam(key: string) {
  const s = scopeParam(key);
  return /^\d{1,6}$/.test(s) ? Number(s) : undefined;
}
function changeParam(key: string, value: string | number) {
  const url = new URL(location.href);
  url.searchParams.set(key, String(value));
  window.history.replaceState(null, "", url);
}
let scrolledToScope = false;
const amplitude = (z: IQ) => Math.hypot(z.i, z.q);
const phase = (z: IQ) => (amplitude(z) > 0 ? (Math.atan2(z.q, z.i) * 180) / Math.PI : NaN);
const fmt = (v: number, d = 4) => (Number.isFinite(v) ? precision(v, d) : "—");
const at = (w: Wave, k: number): IQ => ({ i: w.i[k], q: w.q[k] });
const wrapped = (v: number) => ((v + 540) % 360) - 180;
function Readings({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="scope-readings">
      {rows.map(([key, v]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}
const iqText = (v: IQ) => fmt(v.i, 6) + (v.q < 0 ? " − " : " + ") + fmt(Math.abs(v.q), 6) + "i";
export function continuousWaveSeries(p: VnaPoint) {
  const periodPs = 1e6 / p.x;
  const samples = 193;
  const t = Array.from({ length: samples }, (_, i) => (3 * periodPs * i) / (samples - 1));
  const carrier = (z: IQ) =>
    t.map((v) => z.i * Math.cos((2 * Math.PI * v) / periodPs) - z.q * Math.sin((2 * Math.PI * v) / periodPs));
  return [
    { name: "Port 1 · 入射 a₁", color: cyan, x: t, y: carrier(p.incident) },
    { name: "Port 2 · 透射 b₂", color: gold, x: t, y: carrier(p.returned) },
  ];
}
function CwScope({ p }: { p: VnaPoint }) {
  const series = continuousWaveSeries(p);
  const t = series[0].x;
  const [cursor, saveCursor] = useState(() => Math.min(t.length - 1, sampleParam("cwSample") ?? 0));
  function setCursor(n: number) {
    saveCursor(n);
    changeParam("cwSample", n);
  }
  return (
    <section id="readout" className="readout-scope" aria-label="连续波波形对照">
      <div className="scope-head">
        <div>
          <span className="scope-kicker">CW · S₂₁</span>
          <h3>入射与透射波形</h3>
        </div>
        <Legend items={series} />
      </div>
      <Plot
        title="由归档相量重建的连续波"
        series={series}
        selected={cursor}
        onSelect={setCursor}
        height={174}
        xLabel="参考时间 / ps"
        yLabel="瞬时实部 / a.u."
      />
      <label className="scope-cursor">
        时间游标
        <input
          aria-label="连续波时间游标"
          type="range"
          min={0}
          max={t.length - 1}
          value={cursor}
          onChange={(e) => setCursor(+e.target.value)}
        />
        <code>{fmt(t[cursor], 2)} ps</code>
      </label>
      <Readings
        rows={[
          ["当前 a₁(t) / b₂(t)", fmt(series[0].y[cursor]) + " / " + fmt(series[1].y[cursor]) + " a.u."],
          ["入射 → 透射幅度", fmt(amplitude(p.incident)) + " → " + fmt(amplitude(p.returned)) + " a.u."],
          ["相位变化 Δφ", fmt(p.phaseDeg) + "°"],
          ["Reading · b₂ / a₁", iqText(p) + " · " + fmt(p.magnitudeDb, 3) + " dB"],
        ]}
      />
      <p className="scope-caption">
        此频点归档的是两端复相量。曲线按 Re[z·exp(i2πft)] 重建三个载波周期，周期 {fmt(1e6 / p.x, 3)}{" "}
        ps。时间零点共用同一相位参考。
      </p>
    </section>
  );
}
function CarrierSlice({ source, k, start, dt }: { source: Receiver; k: number; start: number; dt: number }) {
  const period = 1000 / source.readMHz;
  const span = Math.min(dt, 3 * period);
  const t = Array.from({ length: 121 }, (_, i) => (i * span) / 120);
  const incoming = at(source.readIn, k);
  const before = k ? at(source.readOut, k - 1) : { i: 0, q: 0 },
    after = at(source.readOut, k);
  const volts = (t: number, z: IQ) => {
    const angle = 2 * Math.PI * ((((start + k * dt) % period) + t) / period);
    return z.i * Math.cos(angle) - z.q * Math.sin(angle);
  };
  const x = t.map((v) => v * 1000);
  const signals = [
    { name: "Read in", unit: "a.u.", color: cyan, y: t.map((v) => volts(v, incoming)) },
    {
      name: "Read out",
      unit: source.unit,
      color: gold,
      y: t.map((v) =>
        volts(v, {
          i: before.i + ((after.i - before.i) * v) / dt,
          q: before.q + ((after.q - before.q) * v) / dt,
        }),
      ),
    },
  ];
  return (
    <details className="carrier-detail">
      <summary>查看游标附近的读出载波重建</summary>
      <p className="scope-caption">
        载频 {fmt(source.readMHz, 3)} MHz · 从序列 {start + k * dt} ns
        开始。入射包络按区间保持，返回包络按相邻归档样本线性插值，再以共同的名义本振重建。曲线是模型推算。
      </p>
      {signals.map((s) => (
        <Plot
          key={s.name}
          title={s.name + " 局部载波重建"}
          series={[{ ...s, x }]}
          xLabel="相对游标区间起点 / ps"
          yLabel={s.name + " 实部 / " + s.unit}
          height={103}
        />
      ))}
    </details>
  );
}
type Component = "I/Q" | "幅度" | "相位";
function PulseScope({ run, p, index }: { run: Run; p: PulsePoint; index: number }) {
  const [peer, savePeer] = useState(() => !!p.partnerReadout && scopeParam("rx") === p.partnerReadout.target),
    [component, saveComponent] = useState<Component>(() =>
      Object.hasOwn(components, scopeParam("component")) ? components[scopeParam("component")] : "I/Q",
    ),
    [zoom, saveZoom] = useState(() =>
      Object.hasOwn(windows, scopeParam("window")) ? windows[scopeParam("window")] : "整段",
    );
  const [requested, saveCursor] = useState<number | undefined>(() => sampleParam("sample"));
  function setCursor(n: number) {
    saveCursor(n);
    changeParam("sample", n);
  }
  function setPeer(yes: boolean) {
    savePeer(yes);
    changeParam("rx", yes ? p.partnerReadout!.target : run.qubit);
  }
  function setComponent(v: Component) {
    saveComponent(v);
    changeParam("component", Object.keys(components).find((key) => components[key] === v)!);
  }
  function setZoom(v: string) {
    saveZoom(v);
    changeParam("window", Object.keys(windows).find((key) => windows[key] === v)!);
  }
  const c = run.recipe.controls;
  const main: Receiver = { ...p, target: run.qubit, unit: run.unit };
  const s = peer && p.partnerReadout ? p.partnerReadout : main;
  const n = s.readIn.i.length,
    dt = p.dtNs,
    start = p.readStartNs;
  const gate0 = Math.round((p.gateNs[0] - start) / dt),
    gate1 = Math.round((p.gateNs[1] - start) / dt);
  const end = Math.round(Number(c.readWidthNs) / dt);
  const [lo, hi] =
    zoom === "积分窗"
      ? [gate0, gate1 - 1]
      : zoom === "激励前沿"
        ? [0, Math.min(n - 1, Math.max(15, Math.min(end - 1, 95)))]
        : zoom === "关断与尾波"
          ? [Math.max(0, end - 24), n - 1]
          : [0, n - 1];
  const k = Math.max(lo, Math.min(hi, requested ?? gate0));
  const ids = Array.from({ length: hi - lo + 1 }, (_, i) => i + lo);
  const tr1 = start + lo * dt,
    tr2 = start + (hi + 1) * dt;
  const zIn = at(s.readIn, k),
    zOut = at(s.readOut, k);
  const avg = (a: number[]) => a.slice(gate0, gate1).reduce((sum, v) => sum + v, 0) / (gate1 - gate0);
  const mean = { i: avg(s.readOut.i), q: avg(s.readOut.q) };
  const render = (wave: Wave, output: boolean) => {
    const series = (component === "I/Q" ? ["i", "q"] : [component]).map((key, j) => {
      const x = ids.map((i) => start + (i + (output ? 1 : 0)) * dt),
        y = ids.map((i) =>
          key === "幅度"
            ? amplitude(at(wave, i))
            : key === "相位"
              ? phase(at(wave, i))
              : wave[key as "i" | "q"][i],
        );
      if (!output) {
        x.push(tr2);
        y.push(y[y.length - 1]);
      }
      return {
        name: component === "I/Q" ? key.toUpperCase() : component,
        color: component === "I/Q" ? (j ? gold : cyan) : output ? gold : cyan,
        x,
        y,
        step: !output,
      };
    });
    return (
      <div className="scope-lane">
        <div>
          <b>{output ? "Read out" : "Read in"}</b>
          <span>{output ? "返回 · 接收端" : "入射 · 激励端"}</span>
        </div>
        <Plot
          title={output ? "Read out 同步返回" : "Read in 同步入射"}
          series={series}
          selected={k - lo}
          onSelect={(i) => setCursor(Math.min(hi, lo + i))}
          height={132}
          gate={p.gateNs}
          rangeX={[tr1, tr2]}
          yLabel={component + " / " + (component === "相位" ? "°" : output ? s.unit : "a.u.")}
          xLabel="序列时间 / ns"
        />
      </div>
    );
  };
  function exportWave() {
    const rows = [
      "interval_start_ns,interval_end_ns,read_in_I_au,read_in_Q_au,read_out_I_" +
        s.unit +
        ",read_out_Q_" +
        s.unit +
        ",in_gate",
    ];
    for (let i = 0; i < n; i++)
      rows.push(
        [
          start + i * dt,
          start + (i + 1) * dt,
          s.readIn.i[i],
          s.readIn.q[i],
          s.readOut.i[i],
          s.readOut.q[i],
          Number(i >= gate0 && i < gate1),
        ].join(","),
      );
    download(
      run.id + "-" + (index + 1) + "-" + s.target + "-iq.csv",
      rows.join("\r\n") + "\r\n",
      "text/csv;charset=utf-8",
    );
  }
  return (
    <section id="readout" className="readout-scope" aria-label="读入读出同步示波">
      <div className="scope-head">
        <div>
          <span className="scope-kicker">READ IN → READ OUT → READING</span>
          <h3>
            <AudioWaveform size={18} />
            读入与读出同步示波
          </h3>
        </div>
        <div className="scope-selects">
          {p.partnerReadout && (
            <label>
              接收通道{" "}
              <select value={s.target} onChange={(e) => setPeer(e.target.value !== run.qubit)}>
                <option>{run.qubit}</option>
                <option>{p.partnerReadout.target}</option>
              </select>
            </label>
          )}
          <label>
            分量{" "}
            <select value={component} onChange={(e) => setComponent(e.target.value as Component)}>
              {["I/Q", "幅度", "相位"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label>
            时间范围{" "}
            <select value={zoom} onChange={(e) => setZoom(e.target.value)}>
              {["整段", "激励前沿", "积分窗", "关断与尾波"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
        </div>
      </div>
      {component === "I/Q" && (
        <Legend
          items={[
            { name: "同相 I", color: cyan },
            { name: "正交 Q", color: gold },
          ]}
        />
      )}
      <div className="scope-lanes">
        {render(s.readIn, false)}
        {render(s.readOut, true)}
      </div>
      <label className="scope-cursor">
        样本游标
        <input
          type="range"
          aria-label="读出样本游标"
          min={lo}
          max={hi}
          value={k}
          onChange={(e) => setCursor(+e.target.value)}
        />
        <code>
          {start + k * dt} – {start + (k + 1) * dt} ns
        </code>
      </label>
      <div className="scope-table-wrap">
        <table className="scope-table">
          <thead>
            <tr>
              {["参考面", "样本时间", "同相 I", "正交 Q", "复幅 |z|", "相位"].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[
              [zIn, "Read in", "a.u.", start + k * dt],
              [zOut, "Read out", s.unit, start + (k + 1) * dt],
            ].map((row) => {
              const [z, name, unit, time] = row as [IQ, string, string, number];
              return (
                <tr key={name}>
                  <th>
                    {name} <small>{unit}</small>
                  </th>
                  <td>{time} ns</td>
                  <td>{fmt(z.i, 5)}</td>
                  <td>{fmt(z.q, 5)}</td>
                  <td>{fmt(amplitude(z), 5)}</td>
                  <td>{fmt(phase(z), 2)}°</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <Readings
        rows={[
          [
            "游标幅度比 |out| / |in|",
            fmt(amplitude(zIn) === 0 ? NaN : amplitude(zOut) / amplitude(zIn)) + " " + s.unit + "/a.u.",
          ],
          ["游标相位差", fmt(wrapped(phase(zOut) - phase(zIn)), 2) + "°"],
          ["窗内样本", String(gate1 - gate0) + " · " + p.gateNs.join("–") + " ns"],
          ["Reading · 复均值", iqText(mean) + " " + s.unit],
        ]}
      />
      <CarrierSlice source={s} k={k} start={start} dt={dt} />
      <div className="scope-foot">
        <p className="scope-caption">
          输入样本在区间内保持。接收值取同一区间右端；阴影为积分窗。零幅处相位和除零比值显示为
          —。两路保留各自的幅度单位。
        </p>
        <button className="quiet" onClick={exportWave}>
          <Download size={14} />
          逐样本 CSV
        </button>
      </div>
    </section>
  );
}
export default function ReadoutScope({
  run,
  point,
  index,
}: {
  run: Run;
  point: PulsePoint | VnaPoint;
  index: number;
}) {
  useEffect(() => {
    if (location.hash === "#readout" && !scrolledToScope) {
      scrolledToScope = true;
      document.getElementById("readout")?.scrollIntoView({ block: "start" });
    }
  }, []);
  return "incident" in point ? <CwScope p={point} /> : <PulseScope run={run} p={point} index={index} />;
}
