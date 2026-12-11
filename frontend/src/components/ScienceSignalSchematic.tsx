import { useCallback, useEffect, useRef, useState } from 'react';
import { JourneyPanel } from '../console/Journey';
import SchematicBench from '../console/SchematicBench';
import useArchiveFrame from '../console/useArchiveFrame';
import {
  advanceJourney, chipLabel, createJourney, dateLabel, getCatalog, getJourney, history, journeys,
} from '../console/model';
import type { Catalog, FlowHeader, Header, Journey, Stage } from '../console/model';
import './science-schematic.css';

type SavedJourney = FlowHeader & { count: number };
type OpenJourney = (doc: Journey, at: number) => Promise<void>;

export default function ScienceSignalSchematic() {
  const [catalog, setCatalog] = useState<Catalog>();
  const [saved, setSaved] = useState<SavedJourney[]>([]);
  const [flow, setFlow] = useState<Journey>();
  const { frame, pending, error: frameError, open, cancel, retry } = useArchiveFrame(false);
  const [stage, setStage] = useState<Stage>('input');
  const [scanning, setScanning] = useState(false);
  const [auto, setAuto] = useState(false);
  const [speed, setSpeed] = useState(3000);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const request = useRef(0);
  const operationId = useRef('');
  const retryAction = useRef<() => void>(() => {});
  const run = frame?.run;
  const index = frame?.index ?? 0;
  const position = flow?.steps.findIndex(step => step.runId === run?.id) ?? -1;

  const pause = useCallback(() => {
    setAuto(false);
    setScanning(false);
  }, []);

  const show: OpenJourney = useCallback(async (doc: Journey, at: number) => {
    const step = doc.steps[at];
    if (!step) throw new Error('归档中缺少所选步骤。');
    await open(step.runId, step.point, () => {
      setFlow(doc);
      setStage('input');
    });
  }, [open]);

  // Keep the last complete diagram and its matching reading together while the next frame loads.
  const load = useCallback(async (action: (current: () => boolean) => Promise<void>) => {
    const ticket = ++request.current;
    const current = () => ticket === request.current;
    retryAction.current = () => { void load(action); };
    pause();
    cancel();
    setBusy(true);
    setError('');
    try {
      await action(current);
    } catch (cause) {
      if (current()) setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      if (current()) setBusy(false);
    }
  }, [cancel, pause]);

  useEffect(() => {
    void load(async current => {
      const [cat, rows] = await Promise.all([getCatalog(), journeys()]);
      if (!current()) return;
      setCatalog(cat);
      setSaved(rows);
      const recent = rows.find(row => row.count === 8) ?? rows[0];
      if (recent) {
        const doc = await getJourney(recent.id);
        if (current()) await show(doc, 0);
      } else {
        const runs = await history();
        const first = runs.find(row => row.experiment === 'vna') ?? runs[0];
        if (current() && first) await open(first.id);
      }
    });
    return () => { ++request.current; };
  }, [load, open, show]);

  function selectSaved(id: string) {
    void load(async current => {
      const doc = await getJourney(id);
      if (current()) await show(doc, 0);
    });
  }

  function generateNext() {
    if (!catalog) return;
    void load(async current => {
      let doc: Journey;
      const next = flow?.steps.length ?? 0;
      if (flow) {
        doc = await advanceJourney(flow.id, next);
      } else {
        const chip = catalog.chips[0];
        const source: Header | undefined = run?.experiment === 'vna' ? run : undefined;
        operationId.current ||= crypto.randomUUID();
        doc = await createJourney({
          chip: source?.chip ?? chip.id, qubit: source?.qubit ?? chip.qubits[0],
          seed: 31, operationId: operationId.current, sourceRun: source?.id,
        });
      }
      if (!current()) return;
      setSaved(rows => [{ ...doc, count: doc.steps.length }, ...rows.filter(row => row.id !== doc.id)]);
      await show(doc, next);
    });
  }

  useEffect(() => {
    if (frameError) pause();
  }, [frameError, pause]);

  useEffect(() => {
    if (!scanning || !run || pending || busy || frameError) return;
    if (index >= run.count - 1) {
      setScanning(false);
      return;
    }
    const timer = window.setTimeout(() => { void open(run, index + 1); }, 480);
    return () => window.clearTimeout(timer);
  }, [scanning, run, index, pending, busy, frameError, open]);

  useEffect(() => {
    if (!auto || !flow || position < 0 || pending || busy || frameError) return;
    const timer = window.setTimeout(() => {
      if (stage === 'input') setStage('output');
      else if (stage === 'output') setStage('record');
      else if (position + 1 < flow.steps.length) void show(flow, position + 1);
      else setAuto(false);
    }, speed);
    return () => window.clearTimeout(timer);
  }, [auto, flow, position, pending, busy, frameError, stage, speed, show]);

  function toggleScan() {
    if (!run) return;
    setAuto(false);
    if (scanning) cancel();
    else if (index === run.count - 1) void open(run, 0);
    setScanning(!scanning);
  }

  return (
    <section className="science-schematic" aria-label="信号原理图与八步回放">
      {catalog && <SchematicBench catalog={catalog} syncLocation={false} run={run} detail={frame?.detail}
        index={index} stage={stage} scanning={scanning} onScan={toggleScan} onManual={pause}
        onPoint={point => { pause(); if (run) void open(run, point); }} />}
      {(error || frameError) && <div className="science-error" role="alert">
        {error || frameError} <button type="button" onClick={() => error ? retryAction.current() : retry()}>重试</button>
      </div>}
      {busy && !flow && <p role="status">正在读取虚拟实验归档…</p>}
      {saved.length > 1 && <label className="science-field science-schematic-archive">
        <span>已保存的回放</span>
        <select disabled={busy || pending} value={flow?.id ?? ''} onChange={e => selectSaved(e.target.value)}>
          {!flow && <option value="">选择归档</option>}
          {saved.map(row => <option key={row.id} value={row.id}>
            {chipLabel(row.chip)} · {row.qubit} · {dateLabel(row.createdAt)} · {row.count}/8 步
          </option>)}
        </select>
      </label>}
      {flow && position >= 0 && run && frame?.detail && <JourneyPanel
        embedded doc={flow} position={position} detail={frame.detail} run={run}
        stage={stage} mode="schematic" speed={speed} onSpeed={setSpeed} auto={auto} busy={busy || pending}
        onStage={next => { pause(); setStage(next); }}
        onMove={at => { pause(); void show(flow, at); }}
        onAuto={() => {
          setScanning(false);
          if (!auto && position === flow.steps.length - 1 && stage === 'record') void show(flow, 0);
          setAuto(!auto);
        }}
      />}
      {catalog && !busy && !frameError && !error && (!flow || flow.steps.length < flow.plan.length) &&
        <div className="science-card science-schematic-create">
          <p>{flow
            ? '后续步骤还没有虚拟采集记录。'
            : run?.experiment === 'vna' ? '可沿用这条网分归档开始八步回放。'
            : run ? '图中显示已保存的虚拟实验。创建八步回放将从网分找腔开始。'
            : '当前没有八步回放归档，可从网分找腔开始虚拟采集。'}</p>
          <button type="button" className="science-primary" disabled={pending} onClick={generateNext}>
            {flow ? '虚拟采集下一步' : '创建虚拟回放'}
          </button>
        </div>}
    </section>
  );
}
