import { useState } from "react";
import { Braces, Download } from "lucide-react";
import type { Program, PulseEvent, PulsePoint, Run } from "./model";
import { cyan, download, gold, precision } from "./model";
import Plot from "./Plot";

export function SequenceView({ events }: { events: PulseEvent[] }) {
  const [selected, setSelected] = useState(0);
  const event = events[Math.min(selected, events.length - 1)];
  if (!event) return null;
  const channel = event.channel;
  const x = event.wave?.i.map((_, i) => event.startNs + i);
  const level = event.levelMHz ?? event.biasAU;
  return (
    <div className="sequence-view">
      <label className="field">
        <span>序列事件 · {events.length} 段</span>
        <select
          aria-label="查看脉冲段"
          value={Math.min(selected, events.length - 1)}
          onChange={(e) => setSelected(+e.target.value)}
        >
          {events.map((e, i) => (
            <option key={i} value={i}>
              {i + 1} · {e.channel} · {e.label} · {e.startNs}–{e.startNs + e.durationNs} ns
            </option>
          ))}
        </select>
      </label>
      <p className="scope-caption">
        {channel} · 起点 {event.startNs} ns · 时长 {event.durationNs} ns{" "}
        {event.carrierMHz !== undefined && "· 载频 " + precision(event.carrierMHz, 3) + " MHz"}{" "}
        {level !== undefined &&
          "· 设定 " + precision(level, 3) + (event.levelMHz !== undefined ? " MHz" : " a.u.")}
      </p>
      {x && event.wave && (
        <Plot
          title="编译的控制脉冲段"
          xLabel="序列时间 / ns"
          yLabel="I，Q / a.u."
          series={[
            {
              name: "I",
              x: [...x, x.at(-1)! + 1],
              y: [...event.wave.i, event.wave.i.at(-1)!],
              color: cyan,
              step: true,
            },
            {
              name: "Q",
              x: [...x, x.at(-1)! + 1],
              y: [...event.wave.q, event.wave.q.at(-1)!],
              color: gold,
              step: true,
            },
          ]}
          height={124}
        />
      )}
      {level !== undefined && event.durationNs > 0 && (
        <Plot
          title="控制段设定"
          xLabel="序列时间 / ns"
          yLabel={event.levelMHz !== undefined ? "等效频移或耦合 / MHz" : "偏置 / a.u."}
          series={[
            {
              name: channel,
              x: [
                event.startNs,
                event.startNs,
                event.startNs + event.durationNs,
                event.startNs + event.durationNs,
              ],
              y: [0, level, level, 0],
              color: gold,
              step: true,
            },
          ]}
          height={100}
        />
      )}
    </div>
  );
}
export function CompileView({ run, program }: { run: Run; program: Program }) {
  return (
    <section className="panel compile-panel">
      <div className="panel-head">
        <h2>
          <Braces />
          CZ 波形编译预览
        </h2>
        <button
          className="quiet"
          onClick={() => download(run.id + ".json", JSON.stringify(run, null, 2), "application/json")}
        >
          <Download size={14} />
          导出配方
        </button>
      </div>
      <p>
        {run.qubit} → {run.recipe.partner} · {program.branch} · {program.durationNs} ns · g ={" "}
        {program.couplingMHz} MHz。此步骤只编译 Z 调谐和耦合器时序，没有 ADC 采样。
      </p>
      <SequenceView events={program.events} />
    </section>
  );
}
export function ProtocolData({ p, run }: { p: PulsePoint; run: Run }) {
  if (!p.counts) return null;
  const summary = run.analysis;
  const metric = run.slices?.[p.slice ?? 0].metric ?? run.metric;
  return (
    <div className="protocol-data">
      {p.assignedCounts && (
        <p className="scope-caption">
          冻结 IQ 中心判读 · 0 态 {p.assignedCounts["0"]} shots，1 态 {p.assignedCounts["1"]}{" "}
          shots。下表保存虚拟器件抽样的原始态计数。
        </p>
      )}
      <h3>本条线路的读数</h3>
      <p className="scope-caption">
        {run.slices?.[p.slice ?? 0]?.label} · {p.shots} shots · {metric?.label} {precision(p.value ?? 0, 5)}{" "}
        {metric?.unit}
      </p>
      <div className="count-grid">
        {Object.entries(p.counts).map(([k, v]) => (
          <div key={k}>
            <code>|{k}⟩</code>
            <meter min={0} max={p.shots} value={v} />
            <b>{v}</b>
          </div>
        ))}
      </div>
      {p.shotIQ && (
        <Plot
          title="逐 shot 积分 I/Q 云团"
          series={[{ name: "单次读出", x: p.shotIQ.i, y: p.shotIQ.q, color: cyan, dots: true }]}
          xLabel={"I / " + run.unit}
          yLabel={"Q / " + run.unit}
          height={165}
          equalScale
        />
      )}
      {p.protocol && Object.keys(p.protocol).length > 0 && (
        <details>
          <summary>本条线路的制备、分析与理想参考</summary>
          <pre>{JSON.stringify(p.protocol, null, 2)}</pre>
        </details>
      )}
      {summary?.readings?.length ? (
        <dl className="scope-readings">
          {summary.readings.map((row) => (
            <div key={row.label}>
              <dt>{row.label}</dt>
              <dd>
                {precision(row.value, 4)} {row.unit}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {summary?.classification?.map((row) => (
        <div className="classification" key={row.condition}>
          <b>
            {row.condition} · 独立验证集平均分配保真度 {(row.meanAssignment * 100).toFixed(1)}%
          </b>
          <p>行是制备态，列是分类结果。每格为验证集计数。</p>
          <table>
            <tbody>
              {row.heldoutCounts.map((r, i) => (
                <tr key={i}>
                  <th>|{i}⟩</th>
                  {r.map((v, j) => (
                    <td key={j}>{v}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      {summary?.tomography && (
        <p>
          该输入的计算子空间迹 {precision(summary.tomography[p.slice ?? 0].trace, 5)} · 由 9
          个分析基的计数线性重构。重构矩阵保存在运行归档中。
        </p>
      )}
      {summary?.process && (
        <p>
          过程层析 · {summary.process.inputs} 输入 × {summary.process.bases} 基 · 设计秩{" "}
          {summary.process.designRank} · Choi 迹 {precision(summary.process.trace, 4)}
        </p>
      )}
      {summary?.candidate && (
        <details>
          <summary>本次虚拟扫描的候选点</summary>
          <pre>{JSON.stringify(summary.candidate, null, 2)}</pre>
        </details>
      )}
    </div>
  );
}
