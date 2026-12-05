import { useState } from "react";
import { Box, Cable, ChevronRight, Radio, ScanLine, SlidersHorizontal, Waves } from "lucide-react";
import scene from "../assets/station/experiment-bench.webp";
import type { Catalog, Method, PulseEvent, Run, Stage } from "./model";
import { chipLabel } from "./model";
import { lineNames } from "../lib/stationActivity";

type Device = "vna" | "chip" | "source" | "adc";
const equipment = {
  vna: { name: "矢量网络分析仪", short: "网分", tag: "VNA", icon: Waves, x: 17, y: 51 },
  chip: { name: "稀释制冷机与芯片", short: "低温芯片", tag: "DUT", icon: Box, x: 50.4, y: 69 },
  source: { name: "微波源与波形发生器", short: "微波源 / AWG", tag: "TX", icon: Radio, x: 84, y: 51 },
  adc: { name: "下变频与采集模块", short: "接收 / ADC", tag: "RX", icon: ScanLine, x: 86, y: 77 },
};
const devices = Object.keys(equipment) as Device[];
function miniSweep(run?: Run) {
  if (run?.experiment !== "vna") return "";
  const ys = run.points.map((p) => p.magnitudeDb!);
  const min = Math.min(...ys),
    span = Math.max(...ys) - min || 1;
  return ys.map((y, i) => `${(i * 100) / (ys.length - 1)},${39 - (32 * (y - min)) / span}`).join(" ");
}
export default function Bench({
  catalog,
  run,
  onStage,
  events,
  guidedStage,
}: {
  catalog: Catalog;
  run?: Run;
  onStage: (s: Stage) => void;
  events?: PulseEvent[];
  guidedStage?: Stage;
}) {
  const method: Method = run?.experiment || "vna",
    isVna = method === "vna";
  const [choice, setChoice] = useState<{ context: string; id: Device }>(),
    [wires, setWires] = useState(!!guidedStage);
  const context = (run?.id ?? "ready") + (guidedStage ?? "");
  const device: Device =
    choice?.context === context
      ? choice.id
      : isVna
        ? "vna"
        : guidedStage && guidedStage !== "input"
          ? "adc"
          : "source";
  const station = run?.station || catalog.station;
  const activeEvents = run?.program?.events ?? events;
  const usesDrive = activeEvents
    ? activeEvents.some(
        (e) => e.channel.startsWith("XY") && e.wave?.i.some((v, i) => v !== 0 || e.wave!.q[i] !== 0),
      )
    : !isVna && Number(run?.recipe.controls.xyScale) !== 0;
  const bias = activeEvents?.some((e) => e.channel.startsWith("Z")),
    coupler = activeEvents?.some((e) => e.channel.startsWith("Coupler"));
  const compiled = run?.kind === "program";
  const ports = station.ports,
    port = (key: string) => ports[key].join(" / ");
  const role: Record<Device, string> = {
    vna: isVna
      ? "端口 1 发射连续微波，端口 2 接收透射波。两端复幅之比给出 S₂₁。"
      : "网分处于待机，当前实验由脉冲测控链发射与采集。",
    chip: isVna
      ? "探测波经过低温衰减链到达芯片，读出腔改变返回波的幅度和相位。"
      : usesDrive
        ? "XY 控制线驱动比特。独立的 Read in 读出包络进入腔，返回波携带状态信息。"
        : "本轮 XY 幅度为零。Read in 读出包络探测基态腔，返回波携带腔响应。",
    source: isVna
      ? "独立脉冲源处于待机，本次连续波激励来自网分端口 1。"
      : `XY 槽位 / 通道 ${port("XY")}，Read in 槽位 / 通道 ${port("Read in")}。时序与包络由本次实验配方决定。`,
    adc: isVna
      ? "本次连续波由网分端口 2 接收，脉冲采集模块处于待机。"
      : `返回信号经过环行器和放大链，进入 Read out 槽位 / 通道 ${port("Read out")}。积分窗决定最终 I/Q。`,
  };
  if (compiled) {
    role.chip = "本步骤编译两个比特的 Z 工作点与耦合器控制时序。";
    role.source = "在编译预览中检查 Z 与耦合器的有效窗口和目标频移。";
    role.adc = "波形编译没有触发读出采集。";
  }
  const chosen = equipment[device],
    Icon = chosen.icon;
  const selected = (id: Device) => {
    const phase = id === "source" || id === "vna" ? "input" : "output";
    setChoice({ context: (run?.id ?? "ready") + (guidedStage ? phase : ""), id });
    onStage(phase);
  };
  const path = miniSweep(run);
  return (
    <section className="panel scene-panel" aria-label="设备场景">
      <div className="panel-head">
        <h2>
          <Box />
          实验现场
        </h2>
        <button
          className={"text-btn " + (wires ? "on" : "")}
          onClick={() => setWires(!wires)}
          aria-pressed={wires}
        >
          <Cable size={15} />
          信号线路
        </button>
      </div>
      <div className="scene-photo">
        <img src={scene} alt="实验台左侧的网分、中间的低温芯片与右侧的微波测控机架" />
        <svg className="analyzer-display" viewBox="0 0 100 46" preserveAspectRatio="none" aria-hidden="true">
          <path
            d="M0 12H100M0 24H100M0 36H100M20 0V46M40 0V46M60 0V46M80 0V46"
            stroke="#2c352e"
            strokeWidth=".4"
          />
          {path && <polyline points={path} fill="none" stroke="#edbb6e" strokeWidth="1" />}
        </svg>
        <div className="scene-station">
          <i />
          F8 <span>/</span> 虚拟机台
        </div>
        {wires && (
          <svg
            className="wires"
            viewBox="0 0 1000 436"
            preserveAspectRatio="none"
            aria-label={isVna ? "网分发射与接收链路" : "脉冲发射与接收链路"}
          >
            <path
              className="tx"
              d={isVna ? "M236 350 L285 399 H451 L504 328" : "M809 286 L753 323 H594 L504 328"}
            />
            <path
              className="rx"
              d={isVna ? "M504 334 L466 409 H302 L279 356" : "M504 336 L590 387 H761 L851 354"}
            />
          </svg>
        )}
        {devices.map((id) => (
          <button
            key={id}
            className={"hotspot " + (device === id ? "selected" : "")}
            style={{ left: equipment[id].x + "%", top: equipment[id].y + "%" }}
            onClick={() => selected(id)}
            aria-label={"查看" + equipment[id].name}
            aria-pressed={id === device}
          >
            <i />
            {equipment[id].short}
          </button>
        ))}
      </div>
      <div className="device-info">
        <span className="device-icon">
          <Icon size={21} />
        </span>
        <div>
          <div className="device-title">
            <strong>{chosen.name}</strong>
            <code>{chosen.tag}</code>
          </div>
          <p>{role[device]}</p>
        </div>
      </div>
      {wires && (
        <>
          <div className="route-caption">
            <SlidersHorizontal size={14} />
            {compiled ? "Z + Coupler" : isVna ? "VNA P1" : usesDrive ? "XY + Read in" : "Read in"}
            <ChevronRight />
            {chipLabel(run?.chip || "a")} · {run?.qubit || "Q0"}
            <ChevronRight />
            {compiled ? "编译预览" : isVna ? "VNA P2" : "Read out / ADC"}
          </div>
          <details className="auxiliary">
            <summary>蓝图辅助设备</summary>
            <dl className="key-values">
              <div>
                <dt>{lineNames.bias}</dt>
                <dd>偏置源 → 芯片磁通端</dd>
              </div>
              <div>
                <dt>{lineNames.coupler}</dt>
                <dd>波形源 → 可调耦合器</dd>
              </div>
              <div>
                <dt>{lineNames.pump}</dt>
                <dd>泵浦源 → 参数放大器</dd>
              </div>
            </dl>
            <p>
              {bias || coupler
                ? "当前编译时序使用" +
                  [bias ? "偏置源" : "", coupler ? "可调耦合器" : ""].filter(Boolean).join("及") +
                  "，具体窗口见脉冲段。"
                : "当前序列没有偏置或耦合器控制段。"}{" "}
              泵浦支路为机台接线参考。
            </p>
          </details>
        </>
      )}
    </section>
  );
}
