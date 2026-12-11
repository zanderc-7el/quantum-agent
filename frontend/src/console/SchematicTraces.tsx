import { memo, useMemo } from "react";
import { compareReadout } from "./model";
import Plot from "./Plot";
import { continuousWaveSeries } from "./ReadoutScope";
import type { PulseEvent, PulsePoint, Receiver, VnaPoint } from "./model";
import { compact } from "./schematicData";

export default memo(function SchematicTraces({
  cw,
  p,
  receiver,
  time,
  onTime,
}: {
  cw?: VnaPoint;
  p?: PulsePoint;
  receiver?: Receiver;
  time: number;
  onTime: (n: number) => void;
}) {
  const traces = useMemo(() => {
    if (cw) return continuousWaveSeries(cw);
    if (!p || !receiver) return [];
    return ([false, true] as const).map((output) => {
      const w = output ? receiver.readOut : receiver.readIn;
      const y = w.i.map((v, k) => Math.hypot(v, w.q[k]));
      const x = y.map((_, k) => (k + Number(output)) * p.dtNs);
      if (!output && x.length) {
        x.push(x.length * p.dtNs);
        y.push(y[y.length - 1]);
      }
      return {
        name: output ? "Read out" : "Read in",
        color: output ? "var(--sd-out)" : "var(--sd-in)",
        step: !output,
        x,
        y,
      };
    });
  }, [cw, p, receiver]);
  const transfer = useMemo(() => (p && receiver ? compareReadout(p, receiver) : undefined), [p, receiver]);
  if (!traces.length) return null;
  const limit = cw
    ? 1.06 * Math.max(Math.hypot(cw.incident.i, cw.incident.q), Math.hypot(cw.returned.i, cw.returned.q))
    : undefined;
  const gate: [number, number] | undefined = p
    ? [p.gateNs[0] - p.readStartNs, p.gateNs[1] - p.readStartNs]
    : undefined;
  return (
    <div className="sd-traces" aria-label="同一时间轴上的入射与返回波形">
      {traces.map((series, n) => {
        const local = p ? time - p.readStartNs : 0;
        const selected =
          p && local >= 0 && local <= p.readOut.i.length * p.dtNs
            ? Math.round(local / p.dtNs) - n
            : undefined;
        return (
          <div key={series.name}>
            <div className="sd-trace-label">
              <b>{cw ? (n ? "b₂ · 透射" : "a₁ · 入射") : series.name}</b>
              <span>
                {cw ? "相量重建" : n ? "ADC 返回包络" : "激励包络"} · {compact(cw?.x ?? receiver!.readMHz)}{" "}
                MHz
              </span>
            </div>
            <Plot
              title={(cw ? "网分载波" : "归档包络") + " · " + series.name}
              series={[{ ...series, color: n ? "var(--sd-out)" : "var(--sd-in)" }]}
              height={100}
              xLabel={cw ? "参考时间 / ps" : "距读出起点 / ns"}
              yLabel={cw ? "实部 / a.u." : "幅度 / " + (n ? receiver?.unit : "a.u.")}
              rangeX={cw ? [0, series.x.at(-1)!] : [0, p!.readOut.i.length * p!.dtNs]}
              rangeY={limit ? [-limit, limit] : undefined}
              gate={gate}
              selected={selected !== undefined && selected >= 0 ? selected : undefined}
              onSelect={p ? (i) => onTime(p.readStartNs + series.x[i]) : undefined}
            />
          </div>
        );
      })}
      <small>
        {cw
          ? "两端使用同一相位参考与纵轴。"
          : p
            ? "阴影为 ADC 积分窗 [" + p.gateNs.join(", ") + ") ns。点击包络可定位时序游标。"
            : ""}
      </small>
      {transfer && receiver && (
        <small>
          窗内复均值幅度 {compact(transfer.inc, 4)} a.u. → {compact(transfer.out, 5)} {receiver.unit}
          {"　"}Δφ {transfer.phase === undefined ? "—" : compact(transfer.phase, 2) + "°"}
        </small>
      )}
      {cw && <small>Δφ {compact(cw.phaseDeg, 2)}°</small>}
    </div>
  );
});

export function DriveTrace({
  p,
  events,
  target,
  time,
  onTime,
}: {
  p: PulsePoint;
  events?: PulseEvent[];
  target: string;
  time: number;
  onTime: (t: number) => void;
}) {
  const segments = useMemo(
    () =>
      events ?? [
        {
          channel: "XY " + target,
          label: "XY 驱动",
          startNs: p.xyStartNs ?? 0,
          durationNs: p.xy.i.length * p.dtNs,
          carrierMHz: p.driveMHz,
          wave: p.xy,
        },
      ],
    [events, p, target],
  );
  const next = segments.findIndex((e) => e.startNs > time);
  const index = next < 0 ? segments.length - 1 : Math.max(0, next - 1);
  const e = segments[index];
  const series = useMemo(() => {
    if (!e?.wave?.i.length) return [];
    const { i, q } = e.wave,
      x = i.map((_, k) => e.startNs + k * p.dtNs);
    x.push(e.startNs + e.durationNs);
    return [
      { name: "I", color: "var(--sd-xy)", x, y: [...i, i[i.length - 1]], step: true },
      { name: "Q", color: "var(--sd-in)", x, y: [...q, q[q.length - 1]], step: true },
    ];
  }, [e, p.dtNs]);
  if (!series.length) return null;
  const stop = e.startNs + e.durationNs;
  return (
    <div className="sd-drive" aria-label="微波源实际控制段">
      <div className="sd-trace-label">
        <b>XY · {target}</b>
        <span>
          {e.carrierMHz} MHz · {e.durationNs} ns
        </span>
        {segments.length > 1 && (
          <select
            aria-label="定位 XY 控制段"
            value={index}
            onChange={(ev) => onTime(segments[Number(ev.target.value)].startNs)}
          >
            {segments.map((s, i) => (
              <option key={i} value={i}>
                {s.startNs} ns · {s.label}
              </option>
            ))}
          </select>
        )}
      </div>
      <Plot
        title={"归档 XY 控制包络 · " + target}
        series={series}
        height={115}
        xLabel="序列时间 / ns"
        yLabel="I（紫） / Q（青） · a.u."
        rangeX={[e.startNs, stop]}
        selected={time >= e.startNs && time <= stop ? Math.round((time - e.startNs) / p.dtNs) : undefined}
        onSelect={(i) => onTime(series[0].x[i])}
      />
    </div>
  );
}
