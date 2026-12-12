import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  SquareTerminal,
  Logs,
  Files,
  BookOpen,
  CircleHelp,
  Settings2,
  Plus,
  Menu,
  PanelLeft,
  ChevronRight,
  ShieldCheck,
  X,
  ArrowLeft,
  Route,
} from "lucide-react";
import {
  api,
  streamReport,
  type Config,
  type Report,
  type History,
  type Doc,
  type Filter,
  type Input,
} from "./types";
import { Archive, Knowledge, Settings, Panel, type Act } from "./pages";
import { Overview, Explorer } from "./dashboard";
import { Analyzer, Incident } from "./workflow";
import "./style.css";
const pages = [
  ["Overview", LayoutDashboard],
  ["New Analysis", Plus],
  ["Error Analyzer", SquareTerminal],
  ["Log Explorer", Logs],
  ["Investigations", Files],
  ["Knowledge Base", BookOpen],
  ["Help & Guide", CircleHelp],
  ["Settings", Settings2],
] as const;
const route = () =>
  pages.find(([p]) => encodeURIComponent(p) === location.hash.slice(1))?.[0] ||
  "Overview";
const tour = [
  [
    "Choose your input",
    "Upload a LOG, TXT, CSV or JSON file, paste an error, or start with a sample. Remove private information first.",
  ],
  [
    "Analyze and understand",
    "Start analysis to group related failures. Overview shows when errors occurred and which services reported them.",
  ],
  [
    "Check the evidence",
    "Select a chart or event number. Compare the original messages in Log Explorer before accepting a possible explanation.",
  ],
  [
    "Fix and verify",
    "Review the suggested steps in Error Analyzer. Test changes in your own environment and analyze fresh logs to check the result.",
  ],
];
function App() {
  const [page, set] = useState<string>(route),
    [drawer, show] = useState(false),
    [collapsed, fold] = useState(false),
    [r, report] = useState<Report>(),
    [cfg, config] = useState<Config>(),
    [hist, history] = useState<History[]>([]),
    [docs, documents] = useState<Doc[]>([]),
    [error, warn] = useState(""),
    [busy, wait] = useState(""),
    [filter, filterBy] = useState<Filter>({}),
    [mode, tab] = useState("Upload"),
    [step, next] = useState(-1),
    [invite, offer] = useState(!localStorage.getItem("tour"));
  const act: Act = async (fn) => {
    warn("");
    wait("Working…");
    try {
      await fn();
    } catch (e) {
      warn(e instanceof Error ? e.message : String(e));
      window.scrollTo(0, 0);
    } finally {
      wait("");
    }
  };
  const refresh = async () => documents(await api<Doc[]>("documents"));
  const saved = async () => history(await api<History[]>("reports"));
  const init = async () => {
    const [c, h] = await Promise.all([
      api<Config>("settings"),
      api<History[]>("reports"),
      refresh(),
    ]);
    config(c);
    history(h);
    report(await api<Report>(h.length ? "reports/" + h[0].id : "preview"));
  };
  function go(p: string, f: Filter = {}, m = "Upload") {
    tab(m);
    filterBy(f);
    show(false);
    warn("");
    location.hash = encodeURIComponent(p);
    set(p);
    window.scrollTo(0, 0);
  }
  const inspect = (f: Filter) => go("Log Explorer", f);
  const open = (id: string) =>
    act(async () => {
      report(await api<Report>("reports/" + id));
      go("Error Analyzer");
    });
  const del = (id: string) => {
    if (confirm("Permanently delete this investigation?"))
      void act(async () => {
        await api("reports/" + id, "DELETE");
        await saved();
        if (id === r?.id) report(await api<Report>("preview"));
      });
  };
  useEffect(() => {
    void act(init);
    const change = () => {
      set(route());
      show(false);
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = cfg?.theme || "graphite";
  }, [cfg]);
  useEffect(() => {
    document.querySelector<HTMLElement>("main")?.focus();
    document.title = page + " · TraceForge";
  }, [page]);
  useEffect(() => {
    const stage = document.querySelector<HTMLElement>(".stage");
    if (stage) stage.inert = drawer;
    if (drawer)
      document.querySelector<HTMLButtonElement>("aside.show .mobile")?.focus();
    const clear = () => {
      if (innerWidth > 900) show(false);
    };
    window.addEventListener("resize", clear);
    return () => window.removeEventListener("resize", clear);
  }, [drawer]);
  const run = (data: Input) =>
    act(async () => {
      wait("Sending capture to the analysis server…");
      const result = await streamReport(data, wait);
      report(result);
      go("Error Analyzer");
      if (result.saved) await saved();
    });
  const dismiss = () => {
    localStorage.setItem("tour", "done");
    offer(false);
    next(-1);
  };
  const priv = cfg?.public_demo
    ? "Public demo"
    : cfg?.retain
      ? "History enabled"
      : "Session only";
  return (
    <div
      className={collapsed ? "shell collapsed" : "shell"}
      onKeyDown={(e) => {
        if (e.key === "Escape") show(false);
      }}
    >
      {drawer && (
        <button
          aria-label="Close menu"
          className="veil"
          onClick={() => show(false)}
        />
      )}
      <aside className={drawer ? "show" : ""}>
        <div className="brand">
          <img src="/forge.svg" alt="" />
          <span>TraceForge</span>
          <button
            className="plain desktop"
            aria-label="Toggle sidebar"
            onClick={() => fold(!collapsed)}
          >
            <PanelLeft />
          </button>
          <button
            className="mobile plain"
            aria-label="Close navigation"
            onClick={() => show(false)}
          >
            <X />
          </button>
        </div>
        <nav aria-label="Workspace">
          {pages.map(([name, Icon], i) =>
            cfg?.public_demo && name === "Settings" ? null : (
              <div key={name}>
                {(i === 0 || i === 5) && (
                  <div className="eyebrow">{i ? "Resources" : "Workspace"}</div>
                )}
                <button
                  title={name}
                  aria-label={name}
                  aria-current={name === page ? "page" : undefined}
                  onClick={() => go(name)}
                >
                  <Icon />
                  <span>{name}</span>
                </button>
              </div>
            ),
          )}
        </nav>
        <div className="foot">
          <ShieldCheck />
          <span>
            {priv}
            <small>TraceForge 3.0.1</small>
          </span>
        </div>
      </aside>
      <div className="stage">
        <div className="top">
          <button
            className="mobile plain"
            aria-label="Open navigation"
            aria-expanded={drawer}
            onClick={() => show(true)}
          >
            <Menu />
          </button>
          {page !== "Overview" ? (
            <button
              className="plain"
              aria-label="Back to overview"
              onClick={() => go("Overview")}
            >
              <ArrowLeft />
              <span className="desktop">Overview</span>
            </button>
          ) : (
            <span className="desktop">Workspace</span>
          )}
          <ChevronRight className="desktop" />
          <b>{page}</b>
          <span className="spacer" />
          {r?.sample &&
            [
              "Overview",
              "Log Explorer",
              "Error Analyzer",
              "Investigations",
            ].includes(page) && <span className="pill">Sample capture</span>}
          <button
            className="plain"
            aria-label="Start guided tour"
            title="Guided tour"
            onClick={() => next(0)}
          >
            <CircleHelp />
          </button>
        </div>
        <main tabIndex={-1}>
          {error && (
            <div role="alert">
              {error} {!r && <button onClick={() => act(init)}>Retry</button>}
            </div>
          )}
          {busy && (
            <div className="wait" role="status">
              {busy}
            </div>
          )}
          {r && cfg && (
            <>
              {page !== "Overview" && (
                <div className="heading">
                  <h1>{page}</h1>
                  {page !== "New Analysis" && (
                    <button
                      className="primary"
                      onClick={() => go("New Analysis")}
                    >
                      <Plus />
                      New analysis
                    </button>
                  )}
                </div>
              )}
              {page === "Overview" && (
                <>
                  <Overview
                    r={r}
                    inspect={inspect}
                    go={go}
                    invite={invite}
                    dismiss={dismiss}
                    tour={() => next(0)}
                  />
                  {hist.length > 0 && (
                    <Archive
                      hist={hist.slice(0, 4)}
                      open={open}
                      del={del}
                      act={act}
                    />
                  )}
                </>
              )}
              {page === "New Analysis" && (
                <Analyzer
                  key={mode}
                  mode={mode}
                  cfg={cfg}
                  run={run}
                  busy={!!busy}
                />
              )}
              {page === "Log Explorer" && (
                <Explorer key={JSON.stringify(filter)} r={r} initial={filter} />
              )}
              {page === "Error Analyzer" && (
                <Incident
                  key={r.id}
                  r={r}
                  inspect={inspect}
                  cfg={cfg}
                  run={run}
                  busy={!!busy}
                />
              )}
              {page === "Investigations" && (
                <>
                  <Panel title="Current investigation">
                    <p>
                      {r.sample ? "Sample · " : ""}
                      {r.finding.title} · {r.total} events
                    </p>
                    <button onClick={() => go("Error Analyzer")}>
                      Open findings <ChevronRight />
                    </button>
                    {!r.saved && (
                      <p>
                        This capture stays in this tab until you replace or
                        reload it. Export it to keep a copy.
                      </p>
                    )}
                  </Panel>
                  {!cfg.public_demo && (
                    <Archive hist={hist} open={open} del={del} act={act} />
                  )}
                </>
              )}
              {page === "Knowledge Base" && (
                <Knowledge
                  docs={docs}
                  refresh={refresh}
                  act={act}
                  readOnly={cfg.public_demo}
                />
              )}
              {page === "Settings" &&
                (cfg.public_demo ? (
                  <p>Settings are managed by the demo operator.</p>
                ) : (
                  <Settings
                    cfg={cfg}
                    save={async (s) =>
                      config(await api<Config>("settings", "PUT", s))
                    }
                    act={act}
                  />
                ))}
              {page === "Help & Guide" && (
                <>
                  <Panel title="Your first investigation">
                    <button onClick={() => next(0)}>
                      <Route />
                      Take the tour
                    </button>
                    {tour.map(([h, t]) => (
                      <div key={h}>
                        <h3>{h}</h3>
                        <p>{t}</p>
                      </div>
                    ))}
                  </Panel>
                  <Panel title="Reading a capture">
                    <p>
                      A service is the application component that wrote the
                      message. Use a bracketed name for clarity.
                    </p>
                    <pre>
                      2026-12-12T10:03:00Z ERROR [database] Connection timeout
                    </pre>
                    <p>
                      A group collects similar error messages. An anomaly is a
                      minute that looks unusual compared with earlier activity.
                      A high score can also reflect healthy traffic. Scores are
                      relative to this capture and do not measure certainty.
                    </p>
                    <p>
                      At least 10 observed minutes are needed. The first 40%
                      (minimum eight) form an unscored reference. Untimed events
                      remain searchable. Chart spacing follows observed minutes
                      and skips gaps.
                    </p>
                    <p>
                      Local analysis runs on the TraceForge server. External
                      providers require consent for each request. Redaction can
                      miss secrets. Remove them before uploading.
                    </p>
                  </Panel>
                </>
              )}
            </>
          )}
        </main>
      </div>
      {step >= 0 && (
        <dialog
          aria-labelledby="tour"
          ref={(e) => {
            if (e && !e.open) e.showModal();
          }}
          onCancel={dismiss}
        >
          <div className="eyebrow">Quick tour · {step + 1} / 4</div>
          <h2 id="tour">{tour[step][0]}</h2>
          <p>{tour[step][1]}</p>
          <div className="actions">
            <button onClick={dismiss}>Dismiss</button>
            <button
              className="primary"
              onClick={() => (step === 3 ? dismiss() : next(step + 1))}
            >
              {step === 3 ? "Finish" : "Next"}
            </button>
          </div>
        </dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
