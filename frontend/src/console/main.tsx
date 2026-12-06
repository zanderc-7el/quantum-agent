import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  AudioWaveform,
  ChartNoAxesCombined,
  ChevronDown,
  CircleAlert,
  CircuitBoard,
  FlaskConical,
  History as HistoryIcon,
  Layers3,
  Monitor,
  Palette,
  Play,
  Plus,
  RadioTower,
  RotateCcw,
} from "lucide-react";
import Bench from "./Bench";
import SchematicBench from "./SchematicBench";
import { JourneyDialog, JourneyPanel } from "./Journey";
import useArchiveFrame from "./useArchiveFrame";
import BlueprintDialog from "./BlueprintDialog";
import { CompileView } from "./ProtocolDetail";
import { HistoryDialog, SetupDialog } from "./RunDialogs";
import { Plane, Replay, ResponsePlot } from "./Signals";
import {
  acquire,
  chipLabel,
  dateLabel,
  getCatalog,
  history,
  createJourney,
  getJourney,
  journeys,
  advanceJourney,
} from "./model";
import type { Catalog, Header, Mode, Recipe, Stage, Journey, JourneyRequest } from "./model";
import "./console.css";

const themes = { instrument: "深色仪器", paper: "浅色科研", contrast: "高对比" };
type Theme = keyof typeof themes;
function savedTheme(sheet: boolean): Theme {
  const value = localStorage.getItem(sheet ? "experiment-schematic-theme" : "experiment-console-theme");
  return value === "paper" || value === "contrast" || value === "instrument"
    ? value
    : sheet
      ? "paper"
      : "instrument";
}
const query = new URLSearchParams(location.search);
const initialMode: Mode =
  location.pathname.endsWith("/signal-schematic.html") || query.get("view") === "schematic"
    ? "schematic"
    : query.get("view") === "data"
      ? "data"
      : "bench";
const initialStage = query.get("stage");
const themeAtStart = savedTheme(initialMode === "schematic");
document.documentElement.dataset.edition = initialMode === "schematic" ? "schematic" : "lab";
document.documentElement.dataset.theme = themeAtStart;

const modes = {
  bench: { title: "解释性操作台", icon: Monitor },
  data: { title: "纯数据视图", icon: ChartNoAxesCombined },
  schematic: { title: "信号原理图", icon: CircuitBoard },
};
function ResultsSection({ sheet, children }: { sheet: boolean; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (sheet && ref.current && location.hash === "#readout") ref.current.open = true;
  }, [sheet]);
  return sheet ? (
    <details className="schematic-details" ref={ref}>
      <summary>扫描响应、完整波形与导出</summary>
      {children}
    </details>
  ) : (
    <>{children}</>
  );
}

function App() {
  const [catalog, setCatalog] = useState<Catalog>(),
    [items, setItems] = useState<Header[]>([]);
  const archive = useArchiveFrame();
  const run = archive.frame?.run,
    index = archive.frame?.index ?? 0,
    visibleDetail = archive.frame?.detail;
  const [mode, setMode] = useState<Mode>(initialMode),
    [theme, setTheme] = useState<Theme>(themeAtStart);
  const [stage, setStage] = useState<Stage>(
    initialStage === "output" || initialStage === "record" ? initialStage : "input",
  );
  const [playing, setPlaying] = useState(false),
    [modal, setModal] = useState<"setup" | "blueprint" | "history" | "journey" | null>(null);
  const [chosenMethod, chooseMethod] = useState<string>();
  const [loading, setLoading] = useState(true),
    [failure, setFailure] = useState("");
  const [flow, setFlow] = useState<Journey>(),
    [flowAuto, setFlowAuto] = useState(false),
    [flowBusy, setFlowBusy] = useState(false),
    [speed, setSpeed] = useState(3000);
  const transition = useRef(0);
  const position = flow?.steps.findIndex((s) => s.runId === run?.id) ?? -1;
  function stopMotion() {
    ++transition.current;
    setPlaying(false);
    setFlowAuto(false);
    setFlowBusy(false);
    archive.cancel();
  }
  async function flowFrame(doc: Journey, n: number, point?: number, phase: Stage = "input") {
    const ticket = ++transition.current;
    setPlaying(false);
    setFlowBusy(true);
    setFailure("");
    archive.cancel();
    try {
      if (n === doc.steps.length) doc = await advanceJourney(doc.id, n);
      if (ticket !== transition.current) return;
      const step = doc.steps[n];
      if (!step) throw new Error("找不到所选蓝图步骤。");
      const ok = await archive.open(step.runId, point ?? step.point, () => {
        setFlow(doc);
        setStage(phase);
        setModal(null);
        setFailure("");
      });
      if (!ok && ticket === transition.current) setFlowAuto(false);
    } catch (e) {
      if (ticket === transition.current) {
        setFailure((e as Error).message);
        setFlowAuto(false);
      }
      throw e;
    } finally {
      if (ticket === transition.current) {
        setFlowBusy(false);
        setLoading(false);
      }
    }
  }
  function moveFlow(n: number, manual = true) {
    if (!flow || n < 0 || n >= flow.plan.length) return;
    if (manual) setFlowAuto(false);
    void flowFrame(flow, n).catch(() => {});
  }
  async function startFlow(request: JourneyRequest) {
    stopMotion();
    const ticket = transition.current;
    const doc = await createJourney(request);
    if (ticket === transition.current) await flowFrame(doc, 0);
  }
  async function resumeFlow(id: string) {
    stopMotion();
    const ticket = transition.current;
    const doc = await getJourney(id);
    if (ticket === transition.current) await flowFrame(doc, Math.max(0, doc.steps.length - 1));
  }
  function selectStage(s: Stage) {
    setFlowAuto(false);
    setStage(s);
  }
  async function openRecord(id: string, point?: number) {
    stopMotion();
    setModal(null);
    setFailure("");
    await archive.open(id, point, () => setFlow(undefined));
    setLoading(false);
  }
  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const openRecentJourney =
          initialMode === "schematic" &&
          !["run", "journey", "flow", "procedure", "blueprint"].some((name) => query.has(name));
        const [cat, list, recent] = await Promise.all([
          getCatalog(),
          history(),
          openRecentJourney ? journeys() : [],
        ]);
        if (!active) return;
        setCatalog(cat);
        setItems(list);
        const initialRun =
          initialMode === "schematic" ? (list.find((h) => h.experiment === "vna") ?? list[0]) : list[0];
        const id = query.get("run") || initialRun?.id,
          requested = query.get("point");
        const flowId = query.get("journey") || recent[0]?.id;
        if (flowId) {
          const doc = await getJourney(flowId);
          if (!active) return;
          const stepText = query.get("step"),
            ordinal = stepText && /^\d+$/.test(stepText) ? Number(stepText) - 1 : 0;
          const n = Math.min(Math.max(0, ordinal), Math.max(0, doc.steps.length - 1));
          await flowFrame(
            doc,
            n,
            requested !== null && /^\d+$/.test(requested) ? Number(requested) : undefined,
            stage,
          );
        } else if (id)
          await openRecord(id, requested !== null && /^\d+$/.test(requested) ? Number(requested) : undefined);
        else setLoading(false);
        if (active && query.get("flow") === "single") setModal("journey");
        const procedure = query.get("procedure");
        if (active && query.get("blueprint") === "1") setModal("blueprint");
        if (active && procedure) {
          const group = cat.blueprint.find((g) => g.id === procedure);
          const selected =
            group?.methods.find((m) => m.primary) ??
            cat.blueprint.flatMap((g) => g.methods).find((m) => m.id === procedure || m.method === procedure);
          if (selected) {
            chooseMethod(selected.method);
            setModal("setup");
          }
        }
        if (active && (procedure || query.has("blueprint") || query.has("flow"))) {
          const url = new URL(location.href);
          url.searchParams.delete("procedure");
          url.searchParams.delete("blueprint");
          url.searchParams.delete("flow");
          window.history.replaceState(null, "", url);
        }
      } catch (e) {
        if (active) {
          setFailure((e as Error).message);
          setLoading(false);
        }
      }
    }
    void init();
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (archive.error) {
      setPlaying(false);
      setFlowAuto(false);
    }
  }, [archive.error]);
  useEffect(() => {
    if (!run || !playing || !visibleDetail || archive.pending || archive.error) return;
    if (index >= run.count - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => {
      void archive.open(run, index + 1);
    }, 480);
    return () => window.clearTimeout(timer);
  }, [playing, visibleDetail, index, run, archive.pending, archive.error]);
  useEffect(() => {
    if (!flowAuto || !flow || position < 0 || flowBusy || archive.pending || archive.error) return;
    const timer = window.setTimeout(() => {
      if (stage === "input") setStage("output");
      else if (stage === "output") setStage("record");
      else if (position < flow.plan.length - 1) moveFlow(position + 1, false);
      else setFlowAuto(false);
    }, speed);
    return () => window.clearTimeout(timer);
  }, [flowAuto, flow, position, flowBusy, archive.pending, archive.error, stage, speed]);
  useEffect(() => {
    if (!run) return;
    const url = new URL(location.href);
    if (flow && position >= 0) {
      url.searchParams.set("journey", flow.id);
      url.searchParams.set("step", String(position + 1));
    } else {
      url.searchParams.delete("journey");
      url.searchParams.delete("step");
    }
    url.searchParams.set("view", mode);
    url.searchParams.set("run", run.id);
    url.searchParams.set("point", String(index));
    url.searchParams.set("stage", stage);
    window.history.replaceState(null, "", url);
  }, [run?.id, mode, index, stage, flow?.id, position]);
  function switchMode(next: Mode) {
    if (next === mode) return;
    const sheet = next === "schematic";
    if (sheet !== (mode === "schematic")) {
      const url = new URL(location.href);
      url.pathname = sheet ? "/signal-schematic.html" : "/experiment-console.html";
      url.searchParams.set("view", next);
      if (!sheet) for (const name of ["zoom", "t", "target"]) url.searchParams.delete(name);
      window.history.replaceState(null, "", url);
      document.documentElement.dataset.edition = sheet ? "schematic" : "lab";
      document.title = sheet ? "信号原理图 · 量子实验室" : "虚拟实验操作台 · 量子实验室";
      const stored = savedTheme(sheet);
      document.documentElement.dataset.theme = stored;
      setTheme(stored);
    }
    setMode(next);
  }
  function toggleScan() {
    if (!run) return;
    setFlowAuto(false);
    if (playing) {
      archive.cancel();
      setPlaying(false);
    } else {
      if (index === run.count - 1) void archive.open(run, 0);
      setPlaying(true);
    }
  }
  function chooseTheme(value: Theme) {
    document.documentElement.dataset.theme = value;
    localStorage.setItem(
      mode === "schematic" ? "experiment-schematic-theme" : "experiment-console-theme",
      value,
    );
    setTheme(value);
  }
  function choosePoint(n: number) {
    stopMotion();
    if (run) void archive.open(run, n);
  }
  async function newRun(recipe: Recipe, op: string) {
    const value = await acquire(recipe, op);
    setItems((previous) => [value, ...previous.filter((h) => h.id !== value.id)]);
    await archive.open(value, undefined, () => {
      setFlow(undefined);
      setFlowAuto(false);
      setStage("input");
      setModal(null);
      setPlaying(false);
      setFailure("");
    });
  }
  async function openHistory() {
    stopMotion();
    try {
      setItems(await history());
      setModal("history");
    } catch (e) {
      setFailure((e as Error).message);
    }
  }
  function setup() {
    stopMotion();
    chooseMethod(undefined);
    setPlaying(false);
    setModal("setup");
  }
  return (
    <>
      <header className="topbar">
        <div className="shell nav-shell">
          <div className="brand">
            <span className="brand-symbol">
              <AudioWaveform />
            </span>
            <div>
              <strong>量子实验室</strong>
              <small>QUANTUM LAB</small>
            </div>
          </div>
          <nav className="seg modes" aria-label="展示模式">
            {(["bench", "data", "schematic"] as const).map((key) => {
              const { icon: Icon, title } = modes[key];
              return (
                <button
                  key={key}
                  className={key + "-mode"}
                  aria-label={title}
                  aria-pressed={mode === key}
                  onClick={() => switchMode(key)}
                >
                  <Icon />
                  {title}
                </button>
              );
            })}
          </nav>
          <div className="nav-actions">
            <label className="theme-picker">
              <Palette size={16} />
              <select
                value={theme}
                aria-label="界面风格"
                onChange={(e) => chooseTheme(e.target.value as Theme)}
              >
                {Object.entries(themes).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
              <ChevronDown size={12} />
            </label>
            <button className="history-button" onClick={openHistory} disabled={!catalog}>
              <HistoryIcon size={16} />
              <span>实验记录</span>
            </button>
          </div>
        </div>
      </header>
      <main className="shell main-shell" data-mode={mode} data-run={run?.id} data-point={index}>
        <div className="workspace-head">
          <div>
            <div className="context">
              <i />
              {catalog ? "虚拟后端已连接" : "连接虚拟后端"}
              <b> / </b>
              {mode === "schematic" ? "F8 信号图纸" : mode === "bench" ? "F8 虚拟机台" : "归档采样数据"}
            </div>
            <h1>
              {mode === "schematic" ? "信号原理图" : mode === "bench" ? "虚拟实验操作台" : "实验数据视图"}
            </h1>
            <div className="run-context">
              {run && catalog ? (
                <>
                  <span>{catalog.experiments[run.experiment]}</span>
                  <em /> {chipLabel(run.chip)} · {run.qubit}
                  <em />
                  <code>{run.kind === "program" ? "编译预览" : run.count + " 个扫描点"}</code>
                  {run.recipe.partner && (
                    <span>
                      {" "}
                      · {run.qubit} → {run.recipe.partner}
                    </span>
                  )}
                </>
              ) : loading ? (
                "正在读取实验记录…"
              ) : (
                "选择实验方法与参数，运行一次虚拟采集。"
              )}
            </div>
          </div>
          <div className="workspace-actions">
            <button
              className="quiet journey-launch"
              disabled={!catalog || loading}
              onClick={() => {
                stopMotion();
                setModal("journey");
              }}
            >
              <Play size={15} />
              单比特蓝图回放
            </button>
            <button
              className="quiet blueprint-button"
              disabled={!catalog || loading}
              onClick={() => {
                stopMotion();
                setModal("blueprint");
              }}
            >
              <Layers3 size={16} />
              实验蓝图
            </button>
            <button className="primary" onClick={setup} disabled={!catalog || loading}>
              <Plus />
              新建实验
            </button>
          </div>
        </div>
        {(failure || archive.error) && (
          <div className="error" role="alert">
            <CircleAlert />
            {failure || archive.error}
            <button
              className="quiet"
              onClick={() => {
                if (archive.error) archive.retry();
                else if (flow && position >= 0) moveFlow(Math.min(position + 1, 7));
                else if (items.length) void openRecord(items[0].id);
                else location.reload();
              }}
            >
              <RotateCcw size={14} />
              重新读取
            </button>
          </div>
        )}
        {mode === "schematic" &&
          catalog &&
          (run ? visibleDetail || run.kind === "program" : !loading && !failure && !archive.error) && (
            <SchematicBench
              catalog={catalog}
              run={run}
              detail={visibleDetail}
              index={index}
              stage={stage}
              scanning={playing}
              onScan={toggleScan}
              onPoint={choosePoint}
              onManual={stopMotion}
            />
          )}
        {flow && position >= 0 && visibleDetail && run && (
          <JourneyPanel
            doc={flow}
            position={position}
            run={run}
            detail={visibleDetail}
            stage={stage}
            mode={mode}
            auto={flowAuto}
            speed={speed}
            busy={flowBusy}
            onSpeed={setSpeed}
            onMove={moveFlow}
            onStage={selectStage}
            onExit={() => {
              stopMotion();
              setFlow(undefined);
              setFailure("");
            }}
            onAuto={() => {
              if (flowAuto) {
                stopMotion();
                return;
              }
              setPlaying(false);
              if (position === 7 && stage === "record") moveFlow(0, false);
              setFlowAuto(true);
            }}
          />
        )}
        <ResultsSection sheet={mode === "schematic" && !!run}>
          <div className="dashboard">
            {mode === "bench" && catalog && (
              <Bench
                key={flow ? "journey-bench" : "bench-" + (run?.id || "ready")}
                catalog={catalog}
                guidedStage={flow ? stage : undefined}
                run={run}
                events={
                  visibleDetail && !("incident" in visibleDetail.point)
                    ? visibleDetail.point.events
                    : undefined
                }
                onStage={selectStage}
              />
            )}
            {run?.kind === "program" && run.program ? (
              <CompileView run={run} program={run.program} />
            ) : run ? (
              <ResponsePlot key={"response-" + run.id} run={run} index={index} onPoint={choosePoint} />
            ) : (
              <section className="panel empty">
                <FlaskConical />
                <strong>{loading ? "连接实验室…" : "等待首次采集"}</strong>
                {!loading && (
                  <>
                    <p>启动实验后，这里会显示后端返回的曲线。</p>
                    <button className="quiet" disabled={!catalog} onClick={setup}>
                      配置实验
                    </button>
                  </>
                )}
              </section>
            )}
            {mode === "data" && run && run.kind !== "program" && (
              <Plane run={run} index={index} onPoint={choosePoint} />
            )}
          </div>
          {run && run.kind !== "program" && (
            <Replay
              run={run}
              index={index}
              mode={mode}
              continuous={!!flow || mode === "schematic"}
              detail={visibleDetail}
              stage={stage}
              onStage={selectStage}
              playing={playing}
              onPoint={choosePoint}
              onPlay={toggleScan}
              pointError={archive.error}
              onRetry={archive.retry}
            />
          )}
        </ResultsSection>
        <footer className="footer">
          <span>
            <RadioTower />
            {run ? `${run.engine.name} ${run.engine.version}` : "LeeQ"} · 数字孪生
          </span>
          {run && (
            <span>
              <Layers3 /> {run.id.slice(-8)} <b>·</b> {dateLabel(run.createdAt)}
            </span>
          )}
        </footer>
      </main>
      {modal === "journey" && catalog && (
        <JourneyDialog
          catalog={catalog}
          run={run}
          onStart={startFlow}
          onResume={resumeFlow}
          onClose={() => setModal(null)}
        />
      )}
      {modal === "blueprint" && catalog && (
        <BlueprintDialog
          catalog={catalog}
          onClose={() => setModal(null)}
          onPick={(method) => {
            chooseMethod(method);
            setModal("setup");
          }}
        />
      )}
      {modal === "setup" && catalog && (
        <SetupDialog
          catalog={catalog}
          initial={
            chosenMethod
              ? {
                  experiment: chosenMethod,
                  chip: run?.chip ?? catalog.chips[0].id,
                  qubit: run?.qubit ?? catalog.chips[0].qubits[0],
                  controls: catalog.defaults[chosenMethod],
                }
              : run?.recipe
          }
          onCreate={newRun}
          onClose={() => setModal(null)}
        />
      )}
      {modal === "history" && catalog && (
        <HistoryDialog
          catalog={catalog}
          items={items}
          selected={run?.id}
          onOpen={(id) => void openRecord(id)}
          onClose={() => setModal(null)}
        />
      )}
      {loading && run && (
        <div className="loading-toast" role="status">
          <Activity />
          正在读取实验记录…
        </div>
      )}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
