import { useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import {
  Activity,
  ArrowRight,
  Check,
  CircleAlert,
  History,
  LoaderCircle,
  Play,
  Radio,
  Waves,
  X,
} from "lucide-react";
import type { Catalog, Controls, Header, Method, Recipe } from "./model";
import { chipLabel, dateLabel, fieldNames } from "./model";

export function Modal({
  title,
  children,
  onClose,
  busy = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      className="modal"
      aria-label={title}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
    >
      <div className="modal-head">
        <h2>{title}</h2>
        <button type="button" className="icon-btn" disabled={busy} aria-label="关闭" onClick={onClose}>
          <X size={19} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function HistoryDialog({
  catalog,
  items,
  selected,
  onOpen,
  onClose,
}: {
  catalog: Catalog;
  items: Header[];
  selected?: string;
  onOpen: (id: string) => void;
  onClose: () => void;
}) {
  return (
    <Modal title="实验记录" onClose={onClose}>
      <div className="history-list">
        {items.length === 0 && (
          <div className="empty">
            <History />
            <strong>暂无实验记录</strong>
            <p>完成一次虚拟实验后，可在这里重新打开。</p>
          </div>
        )}
        {items.map((row) => (
          <button type="button" className="history-row" key={row.id} onClick={() => onOpen(row.id)}>
            <div>
              <strong>{catalog.experiments[row.experiment]}</strong>
              <small>
                {chipLabel(row.chip)} · {row.qubit} · {row.count} 点 · {row.id.slice(-8)}
              </small>
            </div>
            <span>
              <time>{dateLabel(row.createdAt)}</time>
              {row.id === selected ? <Check size={17} /> : <ArrowRight size={17} />}
            </span>
          </button>
        ))}
      </div>
    </Modal>
  );
}

const shapes: Record<string, string> = { square: "矩形", gaussian: "高斯", blackman: "Blackman" };
const methods = ["vna", "resonator", "rabi"] as const;
const icons = { vna: Radio, resonator: Waves, rabi: Activity };
export function SetupDialog({
  catalog,
  initial,
  onCreate,
  onClose,
}: {
  catalog: Catalog;
  initial?: Recipe;
  onCreate: (recipe: Recipe, op: string) => Promise<void>;
  onClose: () => void;
}) {
  const [method, methodSet] = useState<Method>(initial?.experiment || "vna");
  const [chip, chipSet] = useState(initial?.chip || catalog.chips[0].id),
    [qubit, qubitSet] = useState(initial?.qubit || catalog.chips[0].qubits[0]);
  const [values, valuesSet] = useState<Controls>({ ...(initial?.controls || catalog.defaults[method]) });
  const [custom, setCustom] = useState(!!initial?.scan);
  const options = catalog.blueprint.flatMap((g) => g.methods);
  const current = options.find((p) => p.method === method);
  const axis = current?.axis;
  const isPair = method.startsWith("tq_") || method === "p0_bell";
  const defaultScan = (m: Method) => {
    const a = options.find((p) => p.method === m)?.axis;
    return a
      ? { start: a.start, stop: a.stop, points: a.points }
      : m === "rabi"
        ? { start: 0, stop: 1, points: 41 }
        : { start: -20, stop: 20, points: 41 };
  };
  const [scan, setScan] = useState(initial?.scan || defaultScan(method));
  const [busy, busySet] = useState(false),
    [error, errorSet] = useState("");
  const attempt = useRef<{ recipe: string; op: string } | null>(null);
  const target = catalog.chips.find((c) => c.id === chip)!;
  function chooseMethod(next: Method) {
    if (next === method) return;
    methodSet(next);
    valuesSet({ ...catalog.defaults[next] });
    setCustom(false);
    setScan(defaultScan(next));
    errorSet("");
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (
      method !== "vna" &&
      Number(values.gateStartNs) + Number(values.gateWidthNs) > Number(values.readWidthNs)
    ) {
      errorSet("积分窗终点超出读出脉宽，请调整起点或窗宽。");
      return;
    }
    if (custom && method !== "vna" && scan.start >= scan.stop) {
      errorSet("扫描终点须大于起点。");
      return;
    }
    const recipe = {
        experiment: method,
        chip,
        qubit,
        controls: values,
        ...(isPair ? { partner: target.qubits.find((q) => q !== qubit) } : {}),
        ...(custom && method !== "vna" ? { scan } : {}),
      },
      key = JSON.stringify(recipe);
    if (attempt.current?.recipe !== key) attempt.current = { recipe: key, op: crypto.randomUUID() };
    busySet(true);
    errorSet("");
    try {
      await onCreate(recipe, attempt.current.op);
    } catch (e) {
      errorSet((e as Error).message);
      busySet(false);
    }
  }
  function usesControl(key: string) {
    const cavityOnly = ["ro_power_shift", "ro_bias_map", "ro_flux_scan", "tq_coupler_resonator_map"].includes(
      method,
    );
    if (cavityOnly && (key.startsWith("xy") || key === "driveDetuningMHz")) return false;
    if (
      key === "couplingMHz" &&
      ["tq_gateoff_reference", "tq_residual_zz", "tq_coupler_resonator_map"].includes(method)
    )
      return false;
    if (
      key === "czWidthNs" &&
      [
        "tq_exchange_off",
        "tq_iswap",
        "tq_gateoff_reference",
        "tq_residual_zz",
        "tq_dressed_zz",
        "tq_coupler_resonator_map",
        "tq_cz_chevron",
        "tq_cz_return",
        "p0_bell",
      ].includes(method)
    )
      return false;
    return true;
  }
  function field(key: string) {
    const value = values[key],
      limits = catalog.limits[key];
    return (
      <label className="field" key={key}>
        <span>{fieldNames[key] || key}</span>
        {key.endsWith("Shape") ? (
          <select value={value} onChange={(e) => valuesSet({ ...values, [key]: e.target.value })}>
            {catalog.shapes.map((s) => (
              <option key={s} value={s}>
                {shapes[s] || s}
              </option>
            ))}
          </select>
        ) : (
          <input
            type="number"
            required
            value={value}
            min={limits[0]}
            max={limits[1]}
            step={
              ["points", "shots", "seed", "echoCount"].includes(key) ||
              (key.endsWith("Ns") && key !== "dragNs")
                ? "1"
                : "any"
            }
            onChange={(e) =>
              valuesSet({ ...values, [key]: e.target.value === "" ? "" : Number(e.target.value) })
            }
          />
        )}
      </label>
    );
  }
  return (
    <Modal title="新建实验" onClose={onClose} busy={busy}>
      <form onSubmit={submit}>
        <fieldset disabled={busy}>
          <legend>实验方法</legend>
          <div className="method-picker">
            {methods.map((m) => {
              const Icon = icons[m];
              return (
                <button key={m} type="button" aria-pressed={method === m} onClick={() => chooseMethod(m)}>
                  <Icon size={19} />
                  {catalog.experiments[m]}
                </button>
              );
            })}
          </div>
          <label className="field blueprint-select">
            <span>蓝图实验方法</span>
            <select value={method} onChange={(e) => chooseMethod(e.target.value)}>
              <option value="vna">{catalog.experiments.vna}</option>
              {catalog.blueprint.map((g) => (
                <optgroup key={g.id} label={g.label}>
                  {g.methods.map((p) => (
                    <option key={p.id} value={p.method}>
                      {p.label}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
          {current && <p className="setup-purpose">{current.purpose}</p>}
          <div className="field-grid targets">
            <label className="field">
              <span>虚拟芯片</span>
              <select
                value={chip}
                onChange={(e) => {
                  const next = catalog.chips.find((c) => c.id === e.target.value)!;
                  chipSet(next.id);
                  if (!next.qubits.includes(qubit)) qubitSet(next.qubits[0]);
                }}
              >
                {catalog.chips.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>{isPair ? "控制位 · 第一通道" : "比特"}</span>
              <select value={qubit} onChange={(e) => qubitSet(e.target.value)}>
                {target.qubits.map((q) => (
                  <option key={q}>{q}</option>
                ))}
              </select>
            </label>
          </div>
          {isPair && (
            <p className="setup-purpose">
              有序比特对 {qubit} → {target.qubits.find((q) => q !== qubit)}。切换第一通道可交换两者。
            </p>
          )}
          {method !== "vna" && axis?.kind !== "fixed" && (
            <div className="scan-config">
              <label className="checkbox">
                <input type="checkbox" checked={custom} onChange={(e) => setCustom(e.target.checked)} />
                自定义扫描轴
              </label>
              {custom && (
                <div className="field-grid">
                  {(["start", "stop", "points"] as const).map((k) => (
                    <label className="field" key={k}>
                      <span>
                        {k === "points"
                          ? "扫描点数"
                          : (k === "start" ? "起点" : "终点") +
                            (axis
                              ? axis.label + " (" + axis.unit + ")"
                              : method === "rabi"
                                ? "幅度 (a.u.)"
                                : "频偏 (MHz)")}
                      </span>
                      <input
                        required
                        type="number"
                        value={Number.isFinite(scan[k]) ? scan[k] : ""}
                        min={k === "points" ? (axis ? 2 : 9) : (axis?.low ?? (method === "rabi" ? 0 : -60))}
                        max={
                          k === "points" ? (axis ? 81 : 401) : (axis?.high ?? (method === "rabi" ? 1.5 : 60))
                        }
                        step={k === "points" || axis?.kind === "integer" ? 1 : "any"}
                        onChange={(e) => setScan({ ...scan, [k]: e.target.valueAsNumber })}
                      />
                    </label>
                  ))}
                </div>
              )}
            </div>
          )}
          <h3>{method === "vna" ? "扫频设置" : "脉冲与采集设置"}</h3>
          <div className="field-grid">
            {(method === "vna"
              ? ["spanMHz", "offsetMHz", "points", "probeAmp", "phaseDeg"]
              : current?.kind === "compile"
                ? ["czWidthNs", "couplingMHz"]
                : [
                    "xyShape",
                    "xyScale",
                    "xyWidthNs",
                    "xyPhaseDeg",
                    "driveDetuningMHz",
                    "readShape",
                    "readAmp",
                    "readPhaseDeg",
                    "readWidthNs",
                    "readDetuningMHz",
                    "gateStartNs",
                    "gateWidthNs",
                    ...[
                      "piAmplitude",
                      "shots",
                      "seed",
                      "t1Us",
                      "t2Us",
                      "echoCount",
                      "ramseyMHz",
                      "czWidthNs",
                      "couplingMHz",
                      "dragNs",
                    ].filter((k) => k in values),
                  ]
            )
              .filter(usesControl)
              .map(field)}
          </div>
        </fieldset>
        {error && (
          <p role="alert" className="error">
            <CircleAlert size={16} />
            {error}
          </p>
        )}
        <div className="modal-foot">
          <span className="status-label">
            <i />
            {busy ? "LeeQ 正在计算并归档" : "LeeQ 虚拟后端"}
          </span>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? <LoaderCircle className="spin" /> : <Play />}
            {busy ? "运行中…" : current?.kind === "compile" ? "编译波形" : "运行实验"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
