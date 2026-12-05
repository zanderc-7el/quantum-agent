import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  AudioWaveform,
  ChartNoAxesCombined,
  ChevronDown,
  CircleAlert,
  FlaskConical,
  History as HistoryIcon,
  Layers3,
  Monitor,
  Palette,
  Plus,
  RadioTower,
  RotateCcw,
} from "lucide-react";
import Bench from "./Bench";
import BlueprintDialog from "./BlueprintDialog";
import { CompileView } from "./ProtocolDetail";
import { HistoryDialog, SetupDialog } from "./RunDialogs";
import { Plane, Replay, ResponsePlot } from "./Signals";
import { acquire, chipLabel, dateLabel, getCatalog, history, loadPoint, loadRun } from "./model";
import type { Catalog, Detail, Header, Mode, Recipe, Run, Stage } from "./model";
import "./console.css";

const themes = { instrument: "深色仪器", paper: "浅色科研", contrast: "高对比" };
type Theme = keyof typeof themes;
function savedTheme(): Theme {
  const value = localStorage.getItem("experiment-console-theme");
  return value === "paper" || value === "contrast" ? value : "instrument";
}
const query = new URLSearchParams(location.search);
const initialMode: Mode = query.get("view") === "data" ? "data" : "bench";
const initialStage = query.get("stage");
const themeAtStart = savedTheme();
document.documentElement.dataset.theme = themeAtStart;

function App() {
  const [catalog, setCatalog] = useState<Catalog>(),
    [items, setItems] = useState<Header[]>([]),
    [run, setRun] = useState<Run>();
  const [index, setIndex] = useState(0),
    [detail, setDetail] = useState<Detail>(),
    [retry, setRetry] = useState(0);
  const [mode, setMode] = useState<Mode>(initialMode),
    [theme, setTheme] = useState<Theme>(themeAtStart);
  const [stage, setStage] = useState<Stage>(
    initialStage === "output" || initialStage === "record" ? initialStage : "input",
  );
  const [playing, setPlaying] = useState(false),
    [modal, setModal] = useState<"setup" | "blueprint" | "history" | null>(null);
  const [chosenMethod, chooseMethod] = useState<string>();
  const [loading, setLoading] = useState(true),
    [failure, setFailure] = useState(""),
    [pointError, setPointError] = useState("");
  const nav = useRef<AbortController | null>(null);
  function showRecord(value: Run, point = value.index) {
    const url = new URL(location.href);
    if (url.searchParams.has("run") && url.searchParams.get("run") !== value.id) {
      for (const k of ["window", "component", "rx", "sample", "cwSample"]) url.searchParams.delete(k);
      url.hash = "";
      window.history.replaceState(null, "", url);
    }
    setRun(value);
    setIndex(Math.max(0, Math.min(value.count - 1, point)));
    setPlaying(false);
    setFailure("");
    setPointError("");
    setModal(null);
  }
  async function openRecord(id: string, point?: number) {
    nav.current?.abort();
    const ctl = new AbortController();
    nav.current = ctl;
    setLoading(true);
    setPlaying(false);
    setModal(null);
    try {
      const record = await loadRun(id, ctl.signal);
      if (!ctl.signal.aborted) showRecord(record, point);
    } catch (e) {
      if (!ctl.signal.aborted) setFailure((e as Error).message);
    } finally {
      if (!ctl.signal.aborted) setLoading(false);
    }
  }
  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const [cat, list] = await Promise.all([getCatalog(), history()]);
        if (!active) return;
        setCatalog(cat);
        setItems(list);
        const id = query.get("run") || list[0]?.id,
          requested = query.get("point");
        if (id)
          await openRecord(id, requested !== null && /^\d+$/.test(requested) ? Number(requested) : undefined);
        else setLoading(false);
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
        if (active && (procedure || query.has("blueprint"))) {
          const url = new URL(location.href);
          url.searchParams.delete("procedure");
          url.searchParams.delete("blueprint");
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
      nav.current?.abort();
    };
  }, []);
  useEffect(() => {
    if (!run || run.kind === "program") return;
    const ctl = new AbortController();
    setPointError("");
    loadPoint(run.id, index, ctl.signal)
      .then((value) => {
        if (!ctl.signal.aborted) setDetail(value);
      })
      .catch((e) => {
        if (!ctl.signal.aborted) {
          setPointError((e as Error).message);
          setPlaying(false);
        }
      });
    return () => ctl.abort();
  }, [run?.id, index, retry]);
  const visibleDetail = detail?.id === run?.id && detail?.index === index ? detail : undefined;
  useEffect(() => {
    if (!run || !playing || !visibleDetail) return;
    if (index >= run.count - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => setIndex((i) => i + 1), 480);
    return () => window.clearTimeout(timer);
  }, [playing, visibleDetail, index, run]);
  useEffect(() => {
    if (!run) return;
    const url = new URL(location.href);
    url.searchParams.set("view", mode);
    url.searchParams.set("run", run.id);
    url.searchParams.set("point", String(index));
    url.searchParams.set("stage", stage);
    window.history.replaceState(null, "", url);
  }, [run?.id, mode, index, stage]);
  function chooseTheme(value: Theme) {
    document.documentElement.dataset.theme = value;
    localStorage.setItem("experiment-console-theme", value);
    setTheme(value);
  }
  function choosePoint(n: number) {
    setPlaying(false);
    setIndex(n);
  }
  async function newRun(recipe: Recipe, op: string) {
    const value = await acquire(recipe, op);
    setItems((previous) => [value, ...previous.filter((h) => h.id !== value.id)]);
    setStage("input");
    showRecord(value);
  }
  async function openHistory() {
    setPlaying(false);
    try {
      setItems(await history());
      setModal("history");
    } catch (e) {
      setFailure((e as Error).message);
    }
  }
  function setup() {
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
            {(["bench", "data"] as const).map((key) => {
              const Icon = key === "bench" ? Monitor : ChartNoAxesCombined;
              return (
                <button key={key} aria-pressed={mode === key} onClick={() => setMode(key)}>
                  <Icon />
                  {key === "bench" ? "解释性操作台" : "纯数据视图"}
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
              {mode === "bench" ? "F8 虚拟机台" : "归档采样数据"}
            </div>
            <h1>{mode === "bench" ? "虚拟实验操作台" : "实验数据视图"}</h1>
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
              className="quiet blueprint-button"
              disabled={!catalog || loading}
              onClick={() => {
                setPlaying(false);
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
        {failure && (
          <div className="error" role="alert">
            <CircleAlert />
            {failure}
            <button
              className="quiet"
              onClick={() => {
                if (items.length) void openRecord(items[0].id);
                else location.reload();
              }}
            >
              <RotateCcw size={14} />
              重新读取
            </button>
          </div>
        )}
        <div className="dashboard">
          {mode === "bench" && catalog && (
            <Bench
              key={"bench-" + (run?.id || "ready")}
              catalog={catalog}
              run={run}
              events={
                visibleDetail && !("incident" in visibleDetail.point) ? visibleDetail.point.events : undefined
              }
              onStage={setStage}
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
            detail={visibleDetail}
            stage={stage}
            onStage={setStage}
            playing={playing}
            onPoint={choosePoint}
            onPlay={() => {
              if (!playing && index === run.count - 1) setIndex(0);
              setPlaying(!playing);
            }}
            pointError={pointError}
            onRetry={() => setRetry((n) => n + 1)}
          />
        )}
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
