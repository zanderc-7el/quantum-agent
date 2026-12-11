import "./surface-code-panel.css";

export const SURFACE_CODE_TAB = "surface-code";

export default function SurfaceCodePanel() {
  return <iframe className="surface-code-frame" title="表面码实验台" src="/surface-code/index.html" />;
}
