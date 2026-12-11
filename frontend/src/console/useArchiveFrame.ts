import { useCallback, useEffect, useRef, useState } from "react";
import { loadPoint, loadRun } from "./model";
import type { Run, Detail } from "./model";

export type ArchiveFrame = { run: Run; index: number; detail?: Detail };
type Request = { record: Run | string; point?: number; commit?: () => void };

// Only a complete archive frame becomes visible. A newer navigation owns the response.
export default function useArchiveFrame(syncLocation = true) {
  const [frame, setFrame] = useState<ArchiveFrame>(),
    [pending, setPending] = useState(false),
    [error, setError] = useState("");
  const active = useRef<AbortController | null>(null),
    last = useRef<Request | null>(null);
  const open = useCallback(async (record: Run | string, point?: number, commit?: () => void) => {
    active.current?.abort();
    const ctl = new AbortController();
    active.current = ctl;
    last.current = { record, point, commit };
    setPending(true);
    setError("");
    try {
      const run = typeof record === "string" ? await loadRun(record, ctl.signal) : record;
      const index = Math.max(0, Math.min(run.count - 1, point ?? run.index));
      const detail = run.kind === "program" ? undefined : await loadPoint(run.id, index, ctl.signal);
      if (ctl.signal.aborted) return false;
      if (detail && (detail.id !== run.id || detail.index !== index))
        throw new Error("归档采样点与请求不一致。");
      const url = new URL(location.href);
      if (syncLocation && url.searchParams.has("run") && url.searchParams.get("run") !== run.id) {
        for (const key of ["window", "component", "rx", "sample", "cwSample"]) url.searchParams.delete(key);
        url.hash = "";
        window.history.replaceState(null, "", url);
      }
      setFrame({ run, index, detail });
      commit?.();
      return true;
    } catch (e) {
      if (!ctl.signal.aborted) setError((e as Error).message);
      return false;
    } finally {
      if (!ctl.signal.aborted) setPending(false);
    }
  }, [syncLocation]);
  function retry() {
    const request = last.current;
    if (request) void open(request.record, request.point, request.commit);
  }
  const cancel = useCallback(() => {
    active.current?.abort();
    setPending(false);
    setError("");
  }, []);
  useEffect(() => () => active.current?.abort(), []);
  return { frame, pending, error, open, retry, cancel };
}
