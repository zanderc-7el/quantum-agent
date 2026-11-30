import { formatAxisTick } from "../lib/axisTicks";
import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Activity, ChevronLeft, ChevronRight } from "lucide-react";
import type { ExperimentNode } from "../types";
import type { RemoteGateway } from "../lib/remoteGateway";
import {
  groupLivePoints,
  linkedLiveAxes,
  liveAxisLabel,
  numericAxes,
  POINT_INDEX_AXIS,
  preferredLiveAxis,
} from "../lib/liveSeries";
import type { LivePoint, LivePointGroup } from "../lib/liveSeries";
import {
  emptyLiveFeed,
  liveFeedBinding,
  liveFeedScope,
  livePointIdentity,
  newestLivePoint,
  subscribeLiveFeed,
} from "../lib/blueprintLiveFeed";
import type { BlueprintLiveContext } from "../lib/blueprintLiveFeed";
import "./live-measurement.css";
import RabiPrinciple from "./RabiPrinciple";

const COLORS = ["#47c9c0", "#ffb35c", "#b79cff", "#70b9ff", "#ed88b8", "#bddb70", "#f07b78", "#97b8c9"];
const PAGE_SIZE = COLORS.length;
const format = (value: number) =>
  Math.abs(value) >= 1e7 || (value !== 0 && Math.abs(value) < 0.0001)
    ? value.toExponential(3)
    : Number(value.toPrecision(7)).toString();
type Measure = "meanMagnitude" | "meanI" | "meanQ";
const measures: Record<Measure, string> = { meanMagnitude: "|平均 I + iQ|", meanI: "平均 I", meanQ: "平均 Q" };
function dimensionText(dimensions: LivePointGroup["dimensions"]) {
  return dimensions
    .flatMap(([key, value]) => {
      if (key === "exp.cir.default") return value === "off" ? ["驱动关闭"] : value === "on" ? ["驱动开启"] : [];
      const axis = liveAxisLabel(key);
      return axis.label !== key && typeof value === "number" && Number.isFinite(value)
        ? [`${axis.label} ${format(value / axis.scale)}`]
        : [];
    })
    .join(" · ");
}
export function LiveLinkedAxisNote({ cpmg, linked }: { cpmg: boolean; linked: boolean }) {
  if (cpmg)
    return (
      <p className="rp-live-note">
        CPMG 的各段等待时长按原生程序联动；横轴保持所选原生等待时长，未换算为总等待时间。不同
        N、采集轮次及其他扫描条件分别显示。各段等待值可悬停查看。
      </p>
    );
  return linked ? (
    <p className="rp-live-note">
      此方法的等待时间与虚拟相位按原生程序联动，放在同一条采集曲线中；各轮采集及其他扫描条件仍分别显示。每个点的原始相位和时间可悬停查看。
    </p>
  ) : null;
}
const pointIdentity = livePointIdentity;
function LiveScatter({
  groups,
  axis,
  measure,
  archived = false,
  startIndex = 0,
  onSelectPoint,
  selectedPoint,
}: {
  groups: LivePointGroup[];
  axis: string;
  measure: Measure;
  archived?: boolean;
  startIndex?: number;
  onSelectPoint(point: LivePoint): void;
  selectedPoint?: LivePoint;
}) {
  const presentation = liveAxisLabel(axis);
  const values = groups.flatMap(group =>
    group.points.map(({ x, point }) => ({ x: x / presentation.scale, y: point[measure] })),
  );
  if (!values.length) return null;
  let minX = Infinity,
    maxX = -Infinity,
    minY = Infinity,
    maxY = -Infinity;
  for (const value of values) {
    minX = Math.min(minX, value.x);
    maxX = Math.max(maxX, value.x);
    minY = Math.min(minY, value.y);
    maxY = Math.max(maxY, value.y);
  }
  if (maxX === minX) {
    const pad = Math.max(Math.abs(minX) * 1e-6, 1e-6);
    minX -= pad;
    maxX += pad;
  }
  if (maxY === minY) {
    const pad = Math.max(Math.abs(minY) * 0.05, 1e-8);
    minY -= pad;
    maxY += pad;
  }
  const sx = (x: number) => 82 + ((x / presentation.scale - minX) / (maxX - minX)) * 680;
  const sy = (y: number) => 282 - ((y - minY) / (maxY - minY)) * 232;
  const tooltip = (point: LivePoint) =>
    `采集轮次 ${point.capture + 1} · 扫描点 ${point.pointIndex}\nI=${point.meanI}; Q=${point.meanQ}\n选择此点后展开原始数据与来源`;
  return (
    <>
      <svg
        className="rp-live-scatter"
        viewBox="0 0 800 330"
        role="img"
        aria-label={`${archived ? "已归档" : "实时"}原始采集散点，${values.length} 点，横轴${presentation.label}，${measures[measure]}，质量结论见正式结果`}
      >
        <text x="82" y="24">
          {measures[measure]} (原始 IQ)
        </text>
        <line x1="82" x2="82" y1="50" y2="282" />
        <line x1="82" x2="762" y1="282" y2="282" />
        {[0, 0.5, 1].map(fraction => (
          <g key={fraction}>
            <line className="grid" x1="82" x2="762" y1={282 - fraction * 232} y2={282 - fraction * 232} />
            <text x="74" y={286 - fraction * 232} textAnchor="end">
              {formatAxisTick(minY + fraction * (maxY - minY), maxY - minY)}
            </text>
            <text x={82 + fraction * 680} y="303" textAnchor="middle">
              {formatAxisTick(minX + fraction * (maxX - minX), maxX - minX)}
            </text>
          </g>
        ))}
        {groups.map((group, index) => (
          <g key={group.key} fill={COLORS[index]}>
            {group.points.map(({ x, point }) => (
              <circle
                key={`${point.capture}-${point.pointIndex}`}
                cx={sx(x)}
                cy={sy(point[measure])}
                r={selectedPoint && pointIdentity(point) === pointIdentity(selectedPoint) ? 5 : 2.4}
                opacity=".85"
                role="button"
                tabIndex={0}
                aria-label={`选择采集轮次 ${point.capture + 1} 点 ${point.pointIndex}`}
                onClick={() => onSelectPoint(point)}
                onKeyDown={e => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectPoint(point);
                  }
                }}
              >
                <title>{tooltip(point)}</title>
              </circle>
            ))}
          </g>
        ))}
        <text x="422" y="325" textAnchor="middle">
          {presentation.label}
        </text>
      </svg>
      <div className="rp-live-legend">
        {groups.map((group, index) => (
          <span key={group.key}>
            <i style={{ background: COLORS[index] }} />
            <span>
              采集曲线 {startIndex + index + 1}
              {group.cpmgPiPulses !== undefined ? ` · N=${group.cpmgPiPulses}` : ""} · 采集轮次 {group.capture + 1}
              {dimensionText(group.dimensions) ? ` · ${dimensionText(group.dimensions)}` : ""} · {group.points.length}{" "}
              点
            </span>
          </span>
        ))}
      </div>
    </>
  );
}

export default function LiveMeasurementSeries({
  gateway,
  workflowId,
  node,
  adapterId,
  archived = false,
  renderLinkedPanel,
}: {
  gateway: RemoteGateway;
  workflowId: string;
  node: ExperimentNode;
  adapterId?: string;
  archived?: boolean;
  renderLinkedPanel?: (context: BlueprintLiveContext) => ReactNode;
}) {
  const binding = liveFeedBinding(workflowId, node, archived);
  const [received, setReceived] = useState(() => emptyLiveFeed(binding));
  // A changed SSE identity hides old data during render, before effect cleanup.
  const feed = received.bindingKey === binding.key ? received : emptyLiveFeed(binding);
  const { buffer, page, error } = feed;
  const [selectedAxis, setSelectedAxis] = useState("");
  const [measure, setMeasure] = useState<Measure>("meanMagnitude");
  const [groupPage, setGroupPage] = useState(0);
  const [pointKey, setPointKey] = useState("");
  useEffect(() => {
    setSelectedAxis("");
    setGroupPage(0);
    setPointKey("");
    return subscribeLiveFeed({
      binding,
      read: (after, operation, signal) => gateway.liveSeries(workflowId, node.id, after, operation, signal),
      onValue: setReceived,
    });
  }, [gateway, binding.key]);
  const axes = useMemo(() => numericAxes(buffer.points), [buffer.points]);
  const axis =
    selectedAxis && (selectedAxis === POINT_INDEX_AXIS || axes.includes(selectedAxis))
      ? selectedAxis
      : preferredLiveAxis(axes, node.procedureId, adapterId);
  const groups = useMemo(
    () => groupLivePoints(buffer.points, axis, { adapterId, procedureId: node.procedureId }),
    [buffer.points, axis, adapterId, node.procedureId],
  );
  const linked = linkedLiveAxes(axis, { adapterId, procedureId: node.procedureId }).filter(key => axes.includes(key));
  const lastPage = Math.max(0, Math.ceil(groups.length / PAGE_SIZE) - 1),
    visiblePage = Math.min(groupPage, lastPage);
  const visibleGroups = groups.slice(visiblePage * PAGE_SIZE, (visiblePage + 1) * PAGE_SIZE);
  const terminal = archived || page?.terminal;
  // Plot groups sort by x; native acquisition order is randomized. Follow the
  // latest received cursor unless the user explicitly pinned a point.
  const latestPoint = newestLivePoint(buffer.points);
  const pinnedPoint = buffer.points.find(p => pointIdentity(p) === pointKey);
  const selectedPoint = pinnedPoint ?? latestPoint;
  const live: BlueprintLiveContext = {
    scope: liveFeedScope(binding, buffer.operationId),
    buffer,
    page,
    error,
    status: feed.status,
    axis,
    selectedPoint,
    pinned: !!pinnedPoint,
  };
  return (
    <section className="rp-live-measurement" aria-label={archived ? "已归档采集曲线" : "实时采集曲线"}>
      {renderLinkedPanel?.(live)}
      <header>
        <strong>
          <Activity size={15} />
          {terminal ? "原始采集点 · 结论见正式结果" : "实时采集 · 尚未验收"}
        </strong>
        <span>
          {buffer.points.length} 个已落盘点
          {page?.availablePoints !== undefined ? ` / 当前可读 ${page.availablePoints}` : ""}
        </span>
      </header>
      <p className="rp-live-note">
        逐点显示实际采集的 I/Q 摘要；不同采集轮次及扫描条件分别分组。这里保留原始散点，不作拟合或平滑。
      </p>
      <LiveLinkedAxisNote cpmg={groups.some(group => group.cpmgPiPulses !== undefined)} linked={!!linked.length} />
      {error && (
        <p className="rp-live-error" role="status">
          {error}。保留已收到的采集点，正在按游标重连。
        </p>
      )}
      {!buffer.points.length ? (
        <p className="rp-live-empty">{terminal ? "本次执行暂无可显示的已落盘采集点。" : "等待首个已落盘采集点…"}</p>
      ) : (
        <>
          <div className="rp-live-options">
            <label>
              横轴
              <select
                aria-label="实时曲线横轴"
                value={axis}
                onChange={event => {
                  setSelectedAxis(event.target.value);
                  setGroupPage(0);
                  setPointKey("");
                }}
              >
                {axes.map(key => (
                  <option value={key} key={key}>
                    {liveAxisLabel(key).label}
                  </option>
                ))}
                <option value={POINT_INDEX_AXIS}>采集点序号</option>
              </select>
            </label>
            <label>
              测量值
              <select
                aria-label="实时曲线测量值"
                value={measure}
                onChange={event => setMeasure(event.target.value as Measure)}
              >
                {Object.entries(measures).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <LiveScatter
            groups={visibleGroups}
            axis={axis}
            measure={measure}
            archived={archived}
            startIndex={visiblePage * PAGE_SIZE}
            selectedPoint={selectedPoint}
            onSelectPoint={p => setPointKey(pointIdentity(p))}
          />
          {pinnedPoint && (
            <button onClick={() => setPointKey("")} className="rp-live-follow">
              跟随最新采集点
            </button>
          )}
          {selectedPoint && (
            <details className="cd-panel">
              <summary>
                {pinnedPoint ? "已固定扫描点" : "最新采集点"} · {selectedPoint.pointIndex} · 原始数据与来源
              </summary>
              <pre>{JSON.stringify(selectedPoint, null, 2)}</pre>
            </details>
          )}
          {groups.length > PAGE_SIZE && (
            <div className="rp-live-pagination">
              <span>
                显示分组 {visiblePage * PAGE_SIZE + 1}–{Math.min((visiblePage + 1) * PAGE_SIZE, groups.length)} /{" "}
                {groups.length}
              </span>
              <button
                disabled={visiblePage === 0}
                onClick={() => {
                  setGroupPage(visiblePage - 1);
                  setPointKey("");
                }}
                aria-label="上一页采集分组"
              >
                <ChevronLeft size={14} />
              </button>
              <button
                disabled={visiblePage === lastPage}
                onClick={() => {
                  setGroupPage(visiblePage + 1);
                  setPointKey("");
                }}
                aria-label="下一页采集分组"
              >
                <ChevronRight size={14} />
              </button>
            </div>
          )}
        </>
      )}
      {node.procedureId?.startsWith("sq_rabi_") && (
        <RabiPrinciple
          workflowId={workflowId}
          node={node}
          axis={axis}
          point={selectedPoint}
          operationId={buffer.operationId}
        />
      )}
      <footer>
        <span>
          {page?.hasMore
            ? "正在补齐已落盘点…"
            : page?.complete
              ? "本次执行采集点已同步；质量结论见正式结果"
              : terminal
                ? `本次执行已结束；当前已读取 ${buffer.points.length} 个采集点`
                : "每 2.5 秒同步已落盘采集点"}
        </span>
        {buffer.operationId && (
          <details>
            <summary>本次执行与数据游标</summary>
            <code>
              {buffer.operationId} · cursor {buffer.cursor}
            </code>
          </details>
        )}
      </footer>
    </section>
  );
}
