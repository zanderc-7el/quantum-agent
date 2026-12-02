import { useEffect, useId, useState } from "react";
import type { ExperimentNode, Workflow } from "../types";
import type { WorkspaceGateway, Configuration } from "../lib/workspaceGateway";
import { publishedVersions, type PublishedConfiguration } from "../lib/workflowCreationBinding";
import { lineNames, drawingLine, stationFrame, type BoundStation, type StationLine } from "../lib/stationActivity";
import SignalPaths from "./SignalPaths";
import "./station-overview.css";

const drawing = "/station/requirement3-wiring.jpg";
const register = "/station/requirement3-station-register.jpg";

// Coordinates are in the original 1964 × 1322 drawing. Terminate at the common
// buses; the physical qubit identity cannot be inferred from a frequency alias.
type Mark = { path: string; box: [number, number, number, number]; color: string };
const traces: Record<Exclude<StationLine, "bias">, Mark> = {
  drive: { path: "M864 298V346H912V688H836V1091H1636", box: [806, 199, 117, 98], color: "#0777bc" },
  excite: { path: "M1293 297V771H1309", box: [1235, 199, 118, 98], color: "#b65a03" },
  receive: { path: "M1430 771V297", box: [1372, 199, 117, 98], color: "#087d68" },
  coupler: { path: "M1005 298V705H868V1059H1604", box: [943, 199, 122, 98], color: "#7852ba" },
  pump: { path: "M1705 298V346H1701V675", box: [1648, 199, 117, 98], color: "#ad457a" },
};
const drawLines = Object.keys(traces) as (keyof typeof traces)[];
const registerColumns: { line: keyof typeof traces; x: number; width: number }[] = [
  { line: "drive", x: 159, width: 192 },
  { line: "coupler", x: 351, width: 204 },
  { line: "excite", x: 555, width: 193 },
  { line: "receive", x: 748, width: 170 },
  { line: "pump", x: 918, width: 124 },
];
const directions: Record<StationLine, string> = {
  drive: "射频波形发生 → 滤波、合路 → 低温链路 → 芯片控制端",
  excite: "读出激励 DAC → 衰减、滤波 → 芯片读出线",
  receive: "芯片读出线 → 环行器、低温及室温放大器 → 读出 ADC",
  coupler: "中频波形发生 → 低温衰减、低通滤波 → 可调耦合器",
  pump: "泵浦源 → 低温衰减、低通滤波 → JPA",
  bias: "偏置源 → 比特磁通端；需求总图未单列这一路",
};

export default function StationOverview({
  api,
  workflow,
  selected,
  connected = false,
  settings = false,
}: {
  api: WorkspaceGateway;
  workflow?: Workflow;
  selected?: ExperimentNode;
  connected?: boolean;
  settings?: boolean;
}) {
  const id = useId();
  const [zoom, setZoom] = useState(100);
  const [inspection, setInspection] = useState<{ key: string; line: StationLine }>();
  const [bound, setBound] = useState<BoundStation>();
  const [versions, setVersions] = useState<PublishedConfiguration[]>([]);
  const [versionChoice, setVersionChoice] = useState("");
  const [versionError, setVersionError] = useState(false);
  const [routeError, setRouteError] = useState(false);
  const [reload, setReload] = useState(0);
  const workflowId = workflow?.id;
  const boundId = workflow?.deploymentVersionId;
  useEffect(() => {
    let valid = true;
    setBound(undefined);
    setRouteError(false);
    if (workflowId)
      api
        .get<BoundStation>("/workflows/" + encodeURIComponent(workflowId) + "/station-routes")
        .then(value => {
          if (valid && value.workflowId === workflowId) setBound(value);
        })
        .catch(() => {
          if (valid) setRouteError(true);
        });
    return () => {
      valid = false;
    };
  }, [api, workflowId, reload]);
  useEffect(() => {
    let valid = true;
    setVersions([]);
    setVersionError(false);
    if (settings || boundId)
      api
        .get<Configuration[] | { items: Configuration[] }>("/deployments")
        .then(value => {
          if (valid) setVersions(publishedVersions(Array.isArray(value) ? value : value.items));
        })
        .catch(() => {
          if (valid) setVersionError(true);
        });
    return () => {
      valid = false;
    };
  }, [api, settings, boundId, reload]);
  const version = versions.find(v => v.id === (settings && versionChoice ? versionChoice : boundId));
  const inspectOther = !!(settings && versionChoice && versionChoice !== boundId);
  const linked = inspectOther ? undefined : workflow;
  const frame = stationFrame(linked, selected, connected);
  const key = [linked?.id, frame.node?.id, frame.node?.latestAttemptId, frame.mode, version?.id].join("/");
  const inspected = inspection?.key === key ? inspection.line : undefined;
  const ports =
    bound && bound.workflowId === linked?.id
      ? bound.routes[frame.node?.resourceId ?? frame.node?.qubits ?? ""]
      : undefined;
  const refMachine = inspectOther ? version?.machine : linked?.machine;
  const registerIsRelevant = !refMachine || /^(八|8)号机/.test(refMachine);
  const inspect = (line: StationLine) => setInspection(inspected === line ? undefined : { key, line });
  const hasPorts = !!ports && Object.keys(ports).length > 0;
  const status = frame.mode === "acquiring";
  return (
    <section className="station-overview" aria-label="设备与线路总图" data-mode={frame.mode}>
      <header>
        <div>
          <h2>设备与线路总图</h2>
          <p>
            {refMachine || "八号机参考配置"}
            {linked && " · " + linked.target}
            {frame.node && " · " + frame.node.label}
          </p>
        </div>
        <span className={"station-stage" + (status ? " measuring" : "")} role="status">
          {frame.label}
          {status &&
            Number.isFinite(frame.row) &&
            " · " + frame.row + (Number.isFinite(frame.total) ? " / " + frame.total : "") + " 行"}
        </span>
      </header>
      {settings && versions.length > 0 && (
        <label className="station-version">
          机台配置
          <select value={versionChoice} onChange={e => setVersionChoice(e.target.value)}>
            <option value="">{workflow ? "当前任务 · " + workflow.machine : "原稿 · 八号机"}</option>
            {versions.map(v => (
              <option key={v.id} value={v.id}>
                {v.machine} · {v.choiceLabel}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="station-controls">
        <span>GJQ-100 系统原理图 · 步骤级信号路径</span>
        <label>
          放大{" "}
          <input
            aria-label="总图放大"
            type="range"
            min="100"
            max="300"
            step="25"
            value={zoom}
            onChange={e => setZoom(Number(e.target.value))}
          />
          <output>{zoom}%</output>
        </label>
      </div>
      <div className="station-viewport" data-fit={zoom === 100} tabIndex={0} aria-label="可放大的设备总图">
        <svg role="img" aria-labelledby={id} viewBox="0 0 1964 1322" style={{ width: zoom + "%" }}>
          <title id={id}>
            需求 3 整体图。{frame.label}，{frame.lines.map(l => lineNames[l]).join("、") || "无采集线路高亮"}
          </title>
          <image href={drawing} width="1964" height="1322" />
          {drawLines.map(line => {
            const t = traces[line],
              involved = frame.lines.includes(line),
              picked = inspected === line;
            if (!involved && !picked) return null;
            const [x, y, width, height] = t.box;
            return (
              <g
                key={line}
                data-route={line}
                data-kind={status && involved ? "active" : picked ? "inspect" : "preview"}
                style={{ color: t.color }}
              >
                <rect
                  x={x - 3}
                  y={y - 3}
                  width={width + 6}
                  height={height + 6}
                  rx="6"
                  fill="currentColor"
                  fillOpacity=".14"
                  stroke="currentColor"
                  strokeWidth={picked ? 8 : 6}
                />
                <path d={t.path} fill="none" stroke="white" strokeWidth="15" opacity=".84" />
                <path
                  d={t.path}
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={picked ? 10 : 7}
                  strokeDasharray={status && involved ? undefined : "18 7"}
                />
                {status && involved && (
                  <path
                    className="station-flow-dots"
                    d={t.path}
                    fill="none"
                    stroke="white"
                    strokeWidth="3.2"
                    strokeDasharray="4 28"
                  />
                )}
              </g>
            );
          })}
          {frame.controls && (
            <rect
              x={442}
              y={frame.controls === "analyze" ? 473 : 388}
              width="98"
              height="46"
              rx="4"
              fill="#3b82f6"
              fillOpacity=".18"
              stroke="#2866ba"
              strokeWidth="6"
            />
          )}
        </svg>
      </div>
      <div className="station-lines" aria-label="按线路查看">
        {[...drawLines, ...(frame.lines.includes("bias") ? ["bias" as const] : [])].map(l => (
          <button
            key={l}
            type="button"
            data-route={l}
            data-involved={frame.lines.includes(l)}
            aria-pressed={inspected === l}
            onClick={() => inspect(l)}
          >
            <i style={{ background: l === "bias" ? "#72608a" : traces[l].color }} />
            {lineNames[l]}
          </button>
        ))}
      </div>
      <div className="station-caption">
        {inspected ? (
          directions[inspected]
        ) : frame.lines.length ? (
          <>
            {status ? "本次回执对应" : "所选步骤涉及"}：{frame.lines.map(l => lineNames[l]).join("、")}
            {frame.lines.includes("bias") && "（偏置支路未单列于原图）"}
          </>
        ) : (
          "选择线路可沿总图核对方向和端点。"
        )}
      </div>
      {linked?.mode === "real" && (
        <div className="station-ports">
          {hasPorts ? (
            <>
              <strong>任务配置端口</strong>
              {(Object.keys(ports) as StationLine[]).map(line => (
                <span key={line}>
                  {lineNames[line]} · {ports[line]?.physical ? "物理槽位 / 通道" : "执行器通道"}{" "}
                  {ports[line]?.pair.join(" / ")}
                </span>
              ))}
            </>
          ) : (
            <span>{routeError ? "任务端口读取失败" : bound ? "任务端口待核实" : "正在读取任务端口"}</span>
          )}
        </div>
      )}
      {version?.signalPaths?.length ? (
        <SignalPaths
          key={version.id}
          scope={version.id}
          paths={version.signalPaths}
          onInspect={p => {
            const line = drawingLine(p);
            setInspection(line ? { key, line } : undefined);
          }}
        />
      ) : null}
      {versionError || routeError ? (
        <button type="button" className="secondary" onClick={() => setReload(v => v + 1)}>
          重新读取接线
        </button>
      ) : null}
      <details className="station-original">
        <summary>原始线路图与八号机配置表 · 2026-11-20</summary>
        <p>
          {registerIsRelevant ? "原表记录八号机各温级的部件。" : "此表来自八号机。"}
          总图和原表是交接参考，实际端口以任务配置及现场核对为准。
        </p>
        <div className="station-original-scroll">
          <svg aria-label="八号机配置原表，选择列可定位总图线路" viewBox="0 0 1807 1145" style={{ width: zoom + "%" }}>
            <image href={register} width="1807" height="1145" />
            {registerColumns.map(({ line, x, width }) => (
              <rect
                className="station-column"
                key={line}
                role="button"
                tabIndex={0}
                aria-label={"从原表查看" + lineNames[line]}
                aria-pressed={inspected === line}
                x={x}
                y="194"
                width={width}
                height="726"
                fill={traces[line].color}
                fillOpacity={inspected === line ? 0.18 : 0}
                stroke={inspected === line ? traces[line].color : "none"}
                strokeWidth="4"
                onClick={() => inspect(line)}
                onKeyDown={e => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    inspect(line);
                  }
                }}
              />
            ))}
          </svg>
        </div>
      </details>
    </section>
  );
}
