import { useState } from "react";
import {
  UploadCloud,
  ArrowRight,
  ShieldCheck,
  FileText,
  Download,
  Printer,
  ArrowUpRight,
  SearchCheck,
  Lightbulb,
  Wrench,
  CheckCircle,
  Shield,
  BookOpen,
  Activity,
} from "lucide-react";
import {
  api,
  affected,
  summary,
  count,
  download,
  downloadText,
  type Report,
  type Config,
  type Input,
  type Inspect,
} from "./types";
import { Panel } from "./pages";
import { CopyText } from "./dashboard";
const examples = [
  [
    "Python missing dependency",
    "ModuleNotFoundError: No module named 'pandas'",
  ],
  [
    "Database connection failure",
    "2026-12-12T10:03:00Z ERROR database Connection timeout\n2026-12-12T10:03:03Z ERROR payment Payment failed",
  ],
  [
    "HTTP server failure",
    "2026-12-12T10:00:00Z ERROR [api] HTTP 500 Internal server error",
  ],
  [
    "Java null reference",
    "java.lang.NullPointerException: Cannot invoke getName()\n    at Profile.read(Profile.java:31)",
  ],
  [
    "Node.js import error",
    "Error: Cannot find module 'express'\n    at Module.require (node:internal/modules:12:20)",
  ],
  ["Application error spike · 210 events", "spike"],
  ["Multi-service incident · 219 events", "sample"],
];
const MAX_AI_ACCESS_CODE = 256;

type Props = { cfg: Config; run: (d: Input) => Promise<void>; busy: boolean };
function Consent({
  cfg,
  run,
  busy,
  input,
  again = false,
}: Props & { input: Input; again?: boolean }) {
  const [consent, check] = useState(false),
    [code, set] = useState("");
  const external = cfg.provider !== "local";
  const approved = external && consent;
  const needsCode = approved && cfg.ai_access_required;
  const codeTooLong = needsCode && Array.from(code).length > MAX_AI_ACCESS_CODE;
  const canSubmit =
    !busy &&
    !!input.logs.trim() &&
    (!again || approved) &&
    (!needsCode || (!!code && !codeTooLong));
  return (
    <div className="consent screen">
      <p>
        <ShieldCheck />{" "}
        {cfg.public_demo
          ? "Public demo · session only"
          : cfg.retain && !input.sample
            ? "Local history enabled"
            : "Session only"}{" "}
        · Remove secrets first. Analysis runs on this server.
      </p>
      {external ? (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => {
                check(e.target.checked);
                if (!e.target.checked) set("");
              }}
            />
            I agree to send up to eight redacted events, ML counts and retrieved
            document excerpts to {cfg.provider} ({cfg.ai_model}) for this run.
            {cfg.provider === "groq" &&
              " Groq may receive the same data once more if its JSON validation fails."}{" "}
            Redaction can miss private data.
          </label>
          {needsCode && (
            <label>
              Demo access code
              <input
                type="password"
                autoComplete="new-password"
                value={code}
                aria-invalid={codeTooLong || undefined}
                onChange={(e) => set(e.target.value)}
              />
              {codeTooLong && (
                <small role="alert">
                  Enter a demo access code of at most {MAX_AI_ACCESS_CODE} characters.
                </small>
              )}
            </label>
          )}
        </>
      ) : (
        <small>Local ML + rules · No external AI request</small>
      )}
      <button
        className="primary"
        disabled={!canSubmit}
        onClick={() => {
          if (!canSubmit) return;
          void run({
            logs: input.logs,
            format: input.format,
            sample: input.sample,
            consent: approved,
            consent_provider: approved ? cfg.provider : undefined,
            ai_access_code: needsCode ? code : undefined,
          });
          check(false);
          set("");
        }}
      >
        {again ? "Re-run with AI" : "Analyze capture"}
        <ArrowRight />
      </button>
    </div>
  );
}
export function Analyzer({ cfg, run, busy, mode }: Props & { mode: string }) {
  const [tab, choose] = useState(mode),
    [text, fill] = useState(""),
    [name, set] = useState(""),
    [error, warn] = useState(""),
    [reading, read] = useState(false),
    [override, format] = useState("");
  const size = new Blob([text]).size;
  const detected =
    name.toLowerCase().endsWith(".csv") ||
    /^([^\n]*,)?(msg|message|error),/i.test(text) ||
    /^[^\n]*,(message|msg|error)\r?\n/i.test(text)
      ? "csv"
      : name.toLowerCase().endsWith(".json") || /^\s*\[\s*\{/.test(text)
        ? "json"
        : "text";
  const kind = override || detected;
  function reset() {
    fill("");
    warn("");
    set("");
    format("");
  }
  async function load(label: string, fn: () => Promise<string>) {
    reset();
    read(true);
    try {
      const t = await fn();
      if (!t.trim() || t.includes("\0"))
        throw Error("Select a non-empty UTF-8 text file.");
      set(label);
      fill(t);
    } catch (e) {
      warn(String(e));
    } finally {
      read(false);
    }
  }
  function file(f: File) {
    void load(f.name, async () => {
      if (!/\.(log|txt|csv|json)$/i.test(f.name))
        throw Error("Unsupported file. Choose LOG, TXT, CSV or JSON.");
      if (f.size > 2000000) throw Error("File exceeds the 2 MB limit.");
      return new TextDecoder("utf-8", { fatal: true }).decode(
        await f.arrayBuffer(),
      );
    });
  }
  return (
    <Panel title="Capture input" detail="2 MB · 5,000 lines">
      <p>
        Use one event per line or include an entire stack trace. Add timestamps
        for time-based analysis.
      </p>
      <div className="actions tabs">
        {["Upload", "Paste", "Samples"].map((t) => (
          <button
            key={t}
            disabled={reading}
            aria-pressed={tab === t}
            onClick={() => {
              if (tab !== t) {
                choose(t);
                reset();
              }
            }}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Upload" ? (
        <label
          className="drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (!reading && e.dataTransfer.files[0])
              file(e.dataTransfer.files[0]);
          }}
        >
          <UploadCloud />
          <b>Drop a log file here or choose a file</b>LOG, TXT, CSV or JSON ·
          UTF-8
          <input
            type="file"
            disabled={reading}
            accept=".log,.txt,.csv,.json"
            onChange={(e) => {
              if (e.target.files?.[0]) file(e.target.files[0]);
              e.target.value = "";
            }}
          />
        </label>
      ) : tab === "Paste" ? (
        <label>
          Paste logs or an error
          <textarea
            rows={9}
            value={text}
            placeholder={examples[0][1]}
            onChange={(e) => fill(e.target.value)}
          />
        </label>
      ) : (
        <div className="examples">
          {examples.map(([label, value]) => (
            <button
              key={label}
              disabled={reading}
              aria-pressed={name === label}
              onClick={() =>
                load(label, async () =>
                  ["spike", "sample"].includes(value)
                    ? api<string>(value)
                    : value,
                )
              }
            >
              <FileText />
              {label}
            </button>
          ))}
        </div>
      )}
      {reading && <p role="status">Reading input…</p>}
      {error && <p role="alert">{error}</p>}
      {text && (
        <>
          <div className="actions">
            <b>
              {tab === "Samples" ? "Sample · " : ""}
              {name || "Pasted text"}
            </b>
            {size.toLocaleString()} bytes
            <select
              aria-label="Input format"
              value={override}
              onChange={(e) => format(e.target.value)}
            >
              <option value="">Detected · {detected}</option>
              <option value="text">Text / JSON lines</option>
              <option value="json">JSON</option>
              <option value="csv">CSV</option>
            </select>
          </div>
          {tab !== "Paste" && (
            <pre className="preview">
              {text.slice(0, 4000)}
              {text.length > 4000 ? "…" : ""}
            </pre>
          )}
        </>
      )}
      {size > 2000000 ? (
        <p role="alert">Split the input into captures below 2 MB.</p>
      ) : (
        <Consent
          key={JSON.stringify([tab, name, cfg.provider, cfg.ai_access_required])}
          cfg={cfg}
          run={run}
          busy={busy}
          input={{ logs: text, format: kind, sample: tab === "Samples" }}
        />
      )}
    </Panel>
  );
}
export function Incident({
  r,
  cfg,
  run,
  busy,
  inspect,
}: Props & { r: Report; inspect: Inspect }) {
  const [tech, view] = useState(false),
    f = r.finding,
    ai = r.ai,
    generated = ai?.status === "generated";
  const ids = (ns: number[]) => (
    <span className="ids">
      {ns.map((n) => (
        <button key={n} onClick={() => inspect({ id: String(n) })}>
          #{n}
        </button>
      ))}
    </span>
  );
  const entries = r.logs.filter((e) => f.evidence.includes(e.id));
  const range = r.timeline.length
    ? r.timeline[0].time.replace("T", " ") +
      " – " +
      r.timeline.at(-1)?.time.replace("T", " ") +
      " UTC"
    : "Timestamps unavailable";
  const list = (items?: string[]) => (
    <ul>{items?.map((s, i) => <li key={i}>{s}</li>)}</ul>
  );
  const original = [...r.logs]
    .sort((a, b) => a.id - b.id)
    .map(({ timestamp, level, service, message }) => ({
      timestamp,
      level,
      service,
      message,
    }));
  return (
    <article>
      <section className="panel intro">
        <div className="actions">
          <span className={"badge " + f.severity.toUpperCase()}>
            {f.severity}
          </span>
          <span className="pill">{f.category}</span>
          <span className="spacer" />
          <span className="eyebrow">
            {generated ? "AI generated" : "Local ML + rules"}
          </span>
        </div>
        <h2>{f.title}</h2>
        <p>{summary(r)}</p>
        <div className="actions screen">
          <button aria-pressed={!tech} onClick={() => view(false)}>
            Simple explanation
          </button>
          <button aria-pressed={tech} onClick={() => view(true)}>
            Technical details
          </button>
          <span className="spacer" />
          <button
            onClick={() => downloadText(r)}
            aria-label="Export text report"
          >
            <FileText />
            Text
          </button>
          <button onClick={() => download(r)} aria-label="Export JSON report">
            <Download />
            JSON
          </button>
          <button onClick={() => window.print()}>
            <Printer />
            Print / PDF
          </button>
        </div>
      </section>
      <div className="invest">
        <div>
          <section className="panel prose">
            <h2>
              <Activity />
              What happened?
            </h2>
            <p>
              {r.errors
                ? r.total === 1
                  ? "The only event was marked error or critical."
                  : r.errors +
                    " of " +
                    r.total +
                    " events were marked error or critical. The largest group contains " +
                    count(r.groups[0].count, "event") +
                    "."
                : "No error or critical events were detected."}{" "}
              {count(r.warnings, "warning")}.{" "}
              {count(r.anomalies, "unusual minute")}.
            </p>
            <p>
              {generated ? "AI interpretation" : "Local explanation"} ·{" "}
              {f.explanation}
            </p>
            {ids(f.evidence)}
            {tech && (
              <div className="excerpt">
                <h3>Technical context</h3>
                <p>{r.anomaly_status}</p>
                <p>Normalized signature · {entries[0]?.pattern}</p>
                <p>
                  {r.groups[0]?.id || "No primary error group"} · {f.reasoning}
                </p>
              </div>
            )}
            <h3>Where did it happen?</h3>
            <p>
              {affected(r).join(", ") ||
                (r.errors
                  ? "No named error source"
                  : "No affected service")}{" "}
              · {range}
            </p>
            {entries.map((e) => (
              <div key={e.id} className="excerpt">
                {ids([e.id])} {e.service} · {e.timestamp || "Untimed"}
                <pre>{e.message}</pre>
              </div>
            ))}
            <h2>
              <Lightbulb />
              What is the likely cause?
            </h2>
            <p>{f.root_cause}</p>
            <small>
              This is a hypothesis. The capture alone cannot confirm the cause.
            </small>
            <h3>Other possibilities</h3>
            {list(f.alternatives)}
            <h3>Missing information</h3>
            {list(f.missing || [f.limitations])}
            <h2>
              <Wrench />
              How do I fix it?
            </h2>
            <ol>
              {f.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
            {f.code && (
              <>
                <div className="actions">
                  <small>Review before using · nothing runs here</small>
                  <CopyText text={f.code} />
                </div>
                <pre>{f.code}</pre>
              </>
            )}
            <h2>
              <CheckCircle />
              How do I verify the fix?
            </h2>
            {list(
              f.verification || [
                "Repeat the failing operation and compare the new logs.",
              ],
            )}
            <h2>
              <Shield />
              How can I prevent it?
            </h2>
            {list(
              f.prevention.length
                ? f.prevention
                : ["Keep time-stamped logs and compare future captures."],
            )}
          </section>
          <section className="panel">
            <h2>
              <SearchCheck />
              Why does TraceForge think this?
            </h2>
            <p>{f.reasoning}</p>
            <h3>Related error groups</h3>
            {r.groups.length === 0 && <p>No errors to group.</p>}
            {r.groups.map((g) => (
              <div className="group" key={g.id}>
                <button
                  className="plain"
                  onClick={() => inspect({ group: g.id })}
                >
                  {g.id} · {g.name || g.category} × {g.count}
                  <ArrowUpRight />
                </button>
                <pre>{g.message.slice(0, 250)}</pre>
                {ids(g.evidence.slice(0, 5))}
              </div>
            ))}
            <h3>Cross-service timing</h3>
            {!r.hypotheses.length && (
              <p>No nearby failures between known services.</p>
            )}
            {r.hypotheses.map((h, i) => (
              <div key={i}>
                {ids(h.evidence)} {h.seconds}s apart · Check shared request IDs
                before linking these failures.
              </div>
            ))}
            <div className={tech ? "" : "technical"}>
              <h3>Detection details</h3>
              <p>{r.anomaly_status}</p>
              <p>
                {r.duplicates} repeated patterns · {r.missing_time} untimed ·{" "}
                {r.rejected} rejected
              </p>
              {r.timeline
                .filter((b) => b.spike || b.anomaly)
                .map((b) => (
                  <button
                    key={b.time}
                    onClick={() => inspect({ minute: b.time })}
                  >
                    {b.time} · {b.errors} errors · {b.anomaly ? "anomaly " : ""}
                    {b.spike ? "spike " : ""} · score{" "}
                    {b.anomaly_score?.toFixed(3) ?? "unscored"}
                  </button>
                ))}
              <h3>Supporting events</h3>
              {entries.map((e) => (
                <pre key={e.id}>
                  #{e.id} · {e.level} · {e.cluster} · {e.pattern}
                </pre>
              ))}
            </div>
            <button className="screen" onClick={() => view(!tech)}>
              {tech ? "Hide" : "Show"} technical details
            </button>{" "}
            <button className="screen" onClick={() => inspect({})}>
              Explore all events
            </button>
          </section>
        </div>
        <div>
          <Panel title="AI investigation">
            <b>{generated ? "AI generated" : "Local ML + rules"}</b>
            <p>
              {ai?.provider || r.origin} · {ai?.model || "Local engine"}
            </p>
            <small>
              Consent ·{" "}
              {ai?.consent
                ? "Granted for this run"
                : "Not recorded or declined"}
            </small>
            <p>{r.reason}</p>
            <h3>Representative events</h3>
            {ids(r.representatives || f.evidence)}
            <h3>Provider request</h3>
            {ai?.attempted_ids?.length ? (
              <>
                {count(ai.attempted_ids.length, "event")}{" "}
                {ids(ai.attempted_ids)}
                <small>
                  {generated || ai.response_received
                    ? "Response received"
                    : "Attempted · delivery unconfirmed"}
                </small>
              </>
            ) : (
              "No event request"
            )}
            <h3>Limits</h3>
            <p>{f.limitations}</p>
            {cfg.provider !== "local" && (
              <Consent
                key={JSON.stringify([r.id, cfg.provider, cfg.ai_access_required])}
                again
                cfg={cfg}
                busy={busy}
                run={run}
                input={{
                  sample: r.sample,
                  format: "json",
                  logs: JSON.stringify(original),
                }}
              />
            )}
          </Panel>
          <Panel title="Retrieved sources" detail={String(r.sources.length)}>
            <small>
              General guidance. These references cannot prove what happened.
            </small>
            {!r.sources.length && <p>No relevant document matched.</p>}
            {r.sources.map((c) => (
              <div className="source" key={c.id}>
                <h3>
                  <BookOpen />
                  {c.title}
                </h3>
                <small>
                  {c.id} · {f.references.includes(c.id) ? "Cited" : "Retrieved"}
                </small>
                <p>{c.text}</p>
                {c.url && (
                  <a href={c.url} target="_blank" rel="noreferrer">
                    Official reference ↗
                  </a>
                )}
              </div>
            ))}
          </Panel>
        </div>
      </div>
    </article>
  );
}
