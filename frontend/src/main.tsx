import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Layers3,
  BookOpen,
  SquareTerminal,
  ListFilter,
  History as Clock,
  Settings2,
  PanelLeftClose,
  Menu,
  ArrowUpRight,
  GitBranch,
  HardDrive,
  Plus,
  ChevronRight,
  ScanLine,
} from "lucide-react";
import {
  Analyzer,
  Archive,
  Incident,
  Knowledge,
  Overview,
  Explorer,
  Settings,
} from "./pages";
import { api, type Config, type Doc, type History, type Report } from "./types";
import "./style.css";
const pages = [
  ["Overview", Activity],
  ["Error analyzer", SquareTerminal],
  ["Log explorer", ListFilter],
  ["Investigation", GitBranch],
  ["History", Clock],
  ["Knowledge base", BookOpen],
  ["Settings", Settings2],
] as const;
const descriptions: Record<string, string> = {
  Overview:
    "Volume, error signatures and unusual activity in the current capture.",
  "Error analyzer":
    "Start an investigation from log files, error messages or a stack trace.",
  "Log explorer": "Inspect individual events and trace recurring patterns.",
  Investigation:
    "Review the primary finding alongside its evidence and sources.",
  History: "Reopen, export and manage previous investigations.",
  "Knowledge base":
    "Manage reference material for retrieval-grounded analysis.",
  Settings: "Configure inference, retention and local analysis.",
};
function App() {
  const [page, pageSet] = useState("Overview"),
    [drawer, toggle] = useState(false),
    [r, setR] = useState<Report | null>(null),
    [hist, setH] = useState<History[]>([]),
    [docs, setD] = useState<Doc[]>([]),
    [cfg, setC] = useState<Config | null>(null),
    [error, err] = useState(""),
    [busy, work] = useState(false);
  const [signature, setSignature] = useState("");
  const act = async (fn: () => Promise<void>) => {
    err("");
    work(true);
    try {
      await fn();
    } catch (e) {
      err(e instanceof Error ? e.message : String(e));
    } finally {
      work(false);
    }
  };
  const refreshD = async () => setD(await api<Doc[]>("documents"));
  const refreshH = async () => setH(await api<History[]>("reports"));
  const init = async () => {
    const [c, h, d] = await Promise.all([
      api<Config>("settings"),
      api<History[]>("reports"),
      api<Doc[]>("documents"),
    ]);
    const report = await api<Report>(
      h.length ? "reports/" + h[0].id : "preview",
    );
    setR(report);
    setC(c);
    setH(h);
    setD(d);
  };
  const go = (p: string) => {
    setSignature("");
    location.hash = encodeURIComponent(p);
    pageSet(p);
    toggle(false);
    window.scrollTo(0, 0);
  };
  useEffect(() => {
    void act(init);
    const route = () => {
      const p = decodeURIComponent(location.hash.slice(1));
      pageSet(pages.some(([n]) => n === p) ? p : "Overview");
      toggle(false);
    };
    route();
    window.addEventListener("hashchange", route);
    return () => window.removeEventListener("hashchange", route);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = cfg?.theme || "graphite";
  }, [cfg]);
  useEffect(() => {
    if (cfg?.public_demo && ["Settings", "History"].includes(page))
      go("Overview");
  }, [cfg?.public_demo, page]);
  const open = (id: string) =>
    void act(async () => {
      setR(await api<Report>("reports/" + id));
      go("Investigation");
    });
  const del = (id: string) => {
    if (confirm("Permanently delete this investigation?"))
      void act(async () => {
        await api("reports/" + id, "DELETE");
        await refreshH();
        if (id === r?.id) setR(await api<Report>("preview"));
      });
  };
  return (
    <div className="shell">
      {drawer && (
        <button
          aria-label="Close navigation"
          className="backdrop"
          onClick={() => toggle(false)}
        />
      )}
      <aside className={drawer ? "show" : ""}>
        <div className="brand">
          <img src="/forge.svg" alt="" />
          TraceForge
        </div>
        <div className="workspace">
          <Layers3 size={15} />
          <span>{cfg?.public_demo ? "Public demo" : "Local workspace"}</span>
        </div>
        <nav>
          {pages.map(([name, Icon], i) =>
            cfg?.public_demo &&
            ["Settings", "History"].includes(name) ? null : (
              <React.Fragment key={name}>
                {(cfg?.public_demo ? [0, 5] : [0, 4, 6]).includes(i) && (
                  <small className="navlabel">
                    {i === 0 ? "WORKBENCH" : i < 6 ? "LIBRARY" : "PREFERENCES"}
                  </small>
                )}
                <button
                  aria-current={page === name ? "page" : undefined}
                  className={page === name ? "active" : ""}
                  onClick={() => go(name)}
                >
                  <Icon size={17} />
                  {name}
                </button>
              </React.Fragment>
            ),
          )}
        </nav>
        <div className="foot">
          <HardDrive size={16} />
          <div>
            {cfg?.public_demo ? "Session only" : "Local workspace"}
            <small>TraceForge / v2.2</small>
          </div>
        </div>
      </aside>
      <main>
        <div className="top">
          <button
            className="mobile"
            aria-label="Open navigation"
            onClick={() => toggle(true)}
          >
            <Menu size={18} />
          </button>
          <PanelLeftClose className="desk" size={16} />
          <span>Workspace</span>
          <ChevronRight size={12} />
          <b>{page}</b>
          <span className="engine">
            <i className="dot mint" />
            {cfg?.provider === "local"
              ? "Local engine"
              : cfg?.provider || "Connecting"}
          </span>
        </div>
        <div className="content">
          <div className="hero">
            <div>
              <div className="eyebrow">
                <ScanLine size={13} />
                {page === "Overview"
                  ? "CAPTURE TELEMETRY"
                  : "INVESTIGATION WORKSPACE"}
              </div>
              <h1>{page === "Overview" ? "Capture overview" : page}</h1>
              <p>{descriptions[page]}</p>
            </div>
            {page === "Overview" && (
              <button className="primary" onClick={() => go("Error analyzer")}>
                <Plus size={15} />
                New investigation
              </button>
            )}
          </div>
          {error && (
            <div className="alert" role="alert">
              {error}{" "}
              <button onClick={() => (r ? err("") : void act(init))}>
                {r ? "Dismiss" : "Retry"}
              </button>
            </div>
          )}
          {r && cfg ? (
            <>
              {["Overview", "Investigation", "Log explorer"].includes(page) && (
                <div className="capture">
                  <div>
                    <i className="dot amber" />
                    <b>
                      {r.id === "sample" ? "Sample capture" : r.finding.title}
                    </b>
                    <small>
                      {r.id === "sample" ? "sample.log" : r.id.slice(0, 8)}
                    </small>
                  </div>
                  <span>
                    {Object.keys(r.services).length} services　·　{r.total}{" "}
                    events
                  </span>
                </div>
              )}
              {page === "Overview" && (
                <Overview
                  r={r}
                  hist={hist}
                  open={open}
                  inspect={(id) => {
                    go("Log explorer");
                    setSignature(id);
                  }}
                />
              )}
              {page === "Error analyzer" && (
                <Analyzer
                  cfg={cfg}
                  done={async (result) => {
                    setR(result);
                    await refreshH();
                    go("Investigation");
                  }}
                  act={act}
                  busy={busy}
                />
              )}
              {page === "Log explorer" && (
                <Explorer r={r} initial={signature} />
              )}
              {page === "Investigation" && <Incident r={r} />}
              {!cfg.public_demo && page === "History" && (
                <Archive hist={hist} open={open} del={del} act={act} />
              )}
              {page === "Knowledge base" && (
                <Knowledge
                  docs={docs}
                  refresh={refreshD}
                  act={act}
                  readOnly={cfg.public_demo}
                />
              )}
              {!cfg.public_demo && page === "Settings" && (
                <Settings
                  cfg={cfg}
                  save={async (c) => {
                    setC(await api<Config>("settings", "PUT", c));
                  }}
                  act={act}
                />
              )}
            </>
          ) : (
            !error && <p role="status">Opening workspace…</p>
          )}
          <footer>
            <span>TraceForge / Workspace</span>
            <a href="/docs" target="_blank" rel="noreferrer">
              API reference <ArrowUpRight size={12} />
            </a>
          </footer>
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
