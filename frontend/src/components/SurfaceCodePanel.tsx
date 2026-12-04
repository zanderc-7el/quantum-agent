import "./surface-code-panel.css";

export const SURFACE_CODE_TAB = "surface-code";

export function setSurfaceCodeRoute(tab: string) {
  const url = new URL(window.location.href);
  if (tab === SURFACE_CODE_TAB) {
    url.searchParams.set("sciencePanel", SURFACE_CODE_TAB);
    for (const key of ["qutipPublications", "qutipJob", "qutipSetup"]) url.searchParams.delete(key);
  } else if (url.searchParams.get("sciencePanel") === SURFACE_CODE_TAB) {
    url.searchParams.delete("sciencePanel");
  } else {
    return;
  }
  window.history.replaceState(window.history.state, "", url);
}

export default function SurfaceCodePanel() {
  return <iframe className="surface-code-frame" title="表面码实验台" src="/surface-code/index.html" />;
}
