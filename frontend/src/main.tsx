import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import RemoteApp from "./RemoteApp";
import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "./design/tokens.css";
import "./styles.css";
import "./theme.css";
import "./components/remote.css";
import "./components/pulse-waveform.css";
import "./design/shell.css";
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    {new URLSearchParams(location.search).get("demo") === "1" ? <App /> : <RemoteApp />}
  </React.StrictMode>,
);
