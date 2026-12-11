import { useEffect, useRef, useState } from "react";
import type { RefObject } from "react";
import { ExternalLink } from "lucide-react";
import type { Workflow, ExperimentNode } from "../types";
import type { WorkspaceGateway } from "../lib/workspaceGateway";
import { demoStationRoutes, type BoundStation, type DemoStationRoutes } from "../lib/stationActivity";
import type { ConnectionState, RemoteGateway } from "../lib/remoteGateway";
import { liveFeedBinding, subscribeLiveFeed } from "../lib/blueprintLiveFeed";
import type { RabiFirstPass } from "../lib/rabiDemoSnapshot";
import { rabiDemoNode, rabiDemoSnapshot } from "../lib/rabiDemoSnapshot";

interface Props {
  workflow: Workflow;
  selected?: ExperimentNode;
  gateway?: RemoteGateway;
  connection?: ConnectionState;
  workspaceApi?: WorkspaceGateway;
  demoViewer?: RefObject<Window | null>;
}

export default function RabiDemoLink({ workflow, selected, gateway, connection, workspaceApi, demoViewer }: Props) {
  const popup = useRef<Window | null>(null);
  const [ready, setReady] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [feed, setFeed] = useState<RabiFirstPass>();
  const [station, setStation] = useState<DemoStationRoutes>();
  const shareRoutes = ready && connection === "live" && workflow.mode === "real";
  const version = workflow.deploymentVersionId ?? null;
  useEffect(() => {
    setStation(undefined);
    if (!shareRoutes || !workspaceApi || !popup.current || popup.current.closed) return;
    let current = true;
    workspaceApi.get<BoundStation>("/workflows/" + encodeURIComponent(workflow.id) + "/station-routes")
      .then(bound => {
        if (current && !popup.current?.closed) setStation(demoStationRoutes(bound, workflow.id, version));
      })
      .catch(() => { /* This task can still report progress when its port map is unavailable. */ });
    return () => { current = false; };
  }, [shareRoutes, workspaceApi, workflow.id, version]);
  const node = rabiDemoNode(workflow);
  const binding = node && liveFeedBinding(workflow.id, node);
  // Follow the executing Rabi attempt even while the operator inspects a different node.
  // The customer tab receives first-pass drive settings and the task-bound port map.
  const watch = ready && connection === "live" && gateway && workflow.mode === "real" && node?.latestAttemptId && binding &&
    binding.expectedOperationId === node.latestAttemptId + "/measure" && node.status === "running";
  useEffect(() => {
    if (!watch || !gateway || !node || !binding) return;
    return subscribeLiveFeed({
      binding,
      read: (after, op, signal) => gateway.liveSeries(workflow.id, node.id, after, op, signal),
      onValue: value => {
        if (value.buffer.points.length) setFeed({ workflowId: workflow.id, nodeId: node.id, points: value.buffer.points });
      },
    });
  }, [watch, gateway, workflow.id, node?.id, binding?.key]);

  const snapshot = node && rabiDemoSnapshot(workflow, node, feed);
  const disconnected = { type: "rabi-blueprint-disconnected", workflowId: workflow.id };
  const stationRoutes = shareRoutes && station?.workflowId === workflow.id && station.deploymentVersionId === version ? station : undefined;
  const packet = connection && connection !== "live" ? disconnected : snapshot && stationRoutes ? { ...snapshot, stationRoutes } : snapshot;
  const latest = useRef(packet);
  latest.current = packet;

  useEffect(() => {
    function receive(event: MessageEvent) {
      if (!popup.current || event.origin !== location.origin || event.source !== popup.current ||
          event.data?.type !== "rabi-demo-ready" || event.data.workflowId !== workflow.id) return;
      if (demoViewer) demoViewer.current = popup.current;
      setReady(true);
      if (latest.current) popup.current.postMessage(latest.current, location.origin);
    }
    // Also report departure if the operator closes or reloads the blueprint.
    const detach = () => {
      if (demoViewer) demoViewer.current = null;
      if (popup.current && !popup.current.closed) {
        popup.current.postMessage({ type: "rabi-blueprint-disconnected", workflowId: workflow.id }, location.origin);
      }
    };
    window.addEventListener("message", receive);
    window.addEventListener("pagehide", detach);
    return () => {
      window.removeEventListener("message", receive);
      window.removeEventListener("pagehide", detach);
      detach();
    };
  }, [workflow.id, demoViewer]);

  useEffect(() => {
    if (!ready || !popup.current) return;
    if (popup.current.closed) setReady(false);
    else if (packet) popup.current.postMessage(packet, location.origin);
  }, [ready, packet]);

  useEffect(() => {
    if (!ready) return;
    const timer = window.setInterval(() => {
      if (popup.current?.closed) setReady(false);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [ready]);

  const procedure = selected?.procedureId || selected?.ownerId || selected?.name;
  const consoleRoute = "experiment-console.html" + (procedure ? "?procedure=" + encodeURIComponent(procedure) : "");
  const stationLink = <><a className="secondary rp-link-button" href="leeq-station.html" target="_blank" rel="noopener"><ExternalLink size={15} />虚拟测控台</a>
    <a className="secondary rp-link-button" href={consoleRoute} target="_blank" rel="noopener"><ExternalLink size={15} />虚拟实验操作台</a></>;
  if (!node) return stationLink;
  function open() {
    if (popup.current && !popup.current.closed) {
      popup.current.focus();
      return;
    }
    const url = new URL("rabi-prototype.html", document.baseURI);
    url.searchParams.set("workflow", workflow.id);
    popup.current = window.open(url, "_blank");
    setReady(false);
    setBlocked(!popup.current);
  }
  return <><button type="button" className="secondary" onClick={open}><ExternalLink size={15} />Rabi 定幅客户演示</button>{stationLink}
    {blocked && <span role="status">请允许浏览器为本页打开演示窗口。</span>}</>;
}
