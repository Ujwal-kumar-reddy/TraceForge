import { useState } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  Download,
  Search,
  Trash2,
  Upload,
  FileText,
  Plus,
} from "lucide-react";
import {
  api,
  download,
  downloadText,
  type Report,
  type History,
  type Config,
  type Doc,
} from "./types";
import { Chart } from "./chart";
type Act = (fn: () => Promise<void>) => Promise<void>;
export function Panel({
  title,
  detail,
  children,
}: {
  title: string;
  detail?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="panel">
      <header>
        <h2>{title}</h2>
        {detail && <small>{detail}</small>}
      </header>
      {children}
    </section>
  );
}
export function Overview({
  r,
  hist,
  open,
  inspect,
}: {
  r: Report;
  hist: History[];
  open: (id: string) => void;
  inspect: (id: string) => void;
}) {
  const metrics = [
    ["Total events", r.total, "Parsed records"],
    ["Errors", r.errors, r.warnings + " warnings"],
    [
      "Anomalous minutes",
      r.anomalies,
      r.timeline.some((bucket) => bucket.anomaly_score !== undefined)
        ? `${r.timeline.filter((bucket) => bucket.anomaly_score != null).length} minutes scored`
        : r.timeline.length
          ? "Legacy model"
          : "No timed events",
    ],
    [
      "Error clusters",
      r.groups.filter((g) => g.id.startsWith("C")).length,
      "DBSCAN groups",
    ],
  ];
  return (
    <>
      <div className="metrics">
        {metrics.map(([k, v, s], i) => (
          <div key={k}>
            <span>{k}</span>
            <strong className={i === 1 ? "warm" : ""}>
              {Number(v).toLocaleString()}
            </strong>
            <small>{s}</small>
          </div>
        ))}
      </div>
      <div className="split">
        <Panel title="Event activity" detail="OBSERVED MINUTES · UTC">
          <Chart data={r.timeline} />
        </Panel>
        <Panel title="Severity profile" detail="EVENTS">
          <div className="dist">
            {Object.entries(r.levels)
              .sort((a, b) => b[1] - a[1])
              .map(([k, v]) => (
                <div key={k}>
                  <div>
                    <span className={"level " + k}>{k}</span>
                    <b>{v}</b>
                  </div>
                  <meter min="0" max={r.total} value={v} className={k} />
                </div>
              ))}
          </div>
        </Panel>
      </div>
      <Panel
        title="Failure signatures"
        detail={r.groups.length + " SIGNATURES"}
      >
        {r.groups.length ? (
          r.groups.slice(0, 5).map((g, i) => (
            <button
              className="signature"
              key={g.id}
              onClick={() => inspect(g.id)}
            >
              <small>{String(i + 1).padStart(2, "0")}</small>
              <div>
                <b>{g.message.split("\n")[0]}</b>
                <small>
                  {Object.keys(g.services).join(", ")}　/　{g.category}
                </small>
              </div>
              <span>{g.count} events</span>
              <ChevronRight size={15} />
            </button>
          ))
        ) : (
          <p className="empty">No error signatures in this capture.</p>
        )}
      </Panel>
      <Panel title="Recent investigations" detail="SAVED LOCALLY">
        {hist.length ? (
          hist.slice(0, 4).map((h) => (
            <button className="signature" key={h.id} onClick={() => open(h.id)}>
              <FileText size={16} />
              <div>
                <b>{h.title}</b>
                <small>{new Date(h.created).toLocaleString()}</small>
              </div>
              <ArrowUpRight size={16} />
            </button>
          ))
        ) : (
          <p className="empty">
            Saved investigations will appear here after your first analysis.
          </p>
        )}
      </Panel>
    </>
  );
}
export function Analyzer({
  cfg,
  done,
  act,
  busy,
}: {
  cfg: Config;
  done: (r: Report) => Promise<void>;
  act: Act;
  busy: boolean;
}) {
  const [raw, set] = useState(""),
    [fmt, format] = useState("text"),
    [consent, allow] = useState(false),
    [accessCode, setAccessCode] = useState("");
  return (
    <Panel title="Capture input" detail="UP TO 2 MB · 5,000 RECORDS">
      <div className="form">
        <div className="actions">
          <label className="button">
            <Upload size={15} /> Import file
            <input
              type="file"
              accept=".txt,.log,.csv,.json,.jsonl"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f)
                  void act(async () => {
                    if (f.size > 2000000) throw Error("File exceeds 2 MB.");
                    if (!/\.(log|txt|csv|jsonl?)$/i.test(f.name))
                      throw Error("Unsupported file extension.");
                    set(await f.text());
                    format(
                      f.name.toLowerCase().endsWith(".csv")
                        ? "csv"
                        : f.name.toLowerCase().endsWith(".json")
                          ? "json"
                          : "text",
                    );
                  });
              }}
            />
          </label>
          <button
            onClick={() =>
              act(async () => {
                set(await api<string>("sample"));
                format("text");
              })
            }
          >
            Load sample
          </button>
          <select
            aria-label="Input format"
            value={fmt}
            onChange={(e) => format(e.target.value)}
          >
            <option value="text">Text / JSON lines</option>
            <option value="json">JSON</option>
            <option value="csv">CSV</option>
          </select>
        </div>
        <label>
          Log events or stack trace
          <textarea
            rows={12}
            value={raw}
            onChange={(e) => set(e.target.value)}
            placeholder="Paste a stack trace or timestamped events…"
          />
        </label>
        {cfg.provider !== "local" && (
          <small>
            {cfg.provider === "groq" ? "Groq" : cfg.provider} ·{" "}
            {cfg.ai_model || cfg.model} ·{" "}
            {cfg.ai_configured ? "Key configured" : "Server key missing"}
          </small>
        )}
        {cfg.provider !== "local" && (
          <label className="check">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => allow(e.target.checked)}
            />
            Send selected redacted events and document excerpts to{" "}
            {cfg.provider} for this run. Redaction can miss sensitive data.
          </label>
        )}
        {consent && cfg.ai_access_required && (
          <label>
            AI access code
            <input
              type="password"
              autoComplete="off"
              maxLength={256}
              value={accessCode}
              onChange={(e) => setAccessCode(e.target.value)}
            />
          </label>
        )}
        <div className="actions">
          <button
            className="primary"
            disabled={
              busy ||
              !raw.trim() ||
              (consent && cfg.ai_access_required && !accessCode)
            }
            onClick={() =>
              act(async () => {
                await done(
                  await api<Report>("analyze", "POST", {
                    logs: raw,
                    format: fmt,
                    consent,
                    consent_provider:
                      consent && cfg.provider !== "local"
                        ? cfg.provider
                        : undefined,
                    ai_access_code:
                      consent && cfg.ai_access_required
                        ? accessCode
                        : undefined,
                  }),
                );
                allow(false);
                setAccessCode("");
              })
            }
          >
            {busy ? "Processing…" : "Analyze capture"}{" "}
            <ChevronRight size={15} />
          </button>
          <small>
            {cfg.retain ? "History enabled" : "Session only"} ·{" "}
            {consent ? cfg.provider : "Local analysis"}
          </small>
        </div>
      </div>
    </Panel>
  );
}
export function Explorer({ r, initial = "" }: { r: Report; initial?: string }) {
  const [q, search] = useState(initial),
    [sev, level] = useState(""),
    [svc, service] = useState(""),
    [start, from] = useState(""),
    [end, to] = useState(""),
    [sort, order] = useState("time"),
    [page, setPage] = useState(0);
  const rows = r.logs
    .filter(
      (e) =>
        (!sev || e.level === sev) &&
        (!svc || e.service === svc) &&
        (!start || (e.timestamp && e.timestamp >= start)) &&
        (!end || (e.timestamp && e.timestamp.slice(0, 16) <= end)) &&
        (e.message + " " + e.category + " " + e.cluster)
          .toLowerCase()
          .includes(q.toLowerCase()),
    )
    .sort((a, b) =>
      sort === "level"
        ? a.level.localeCompare(b.level)
        : sort === "service"
          ? a.service.localeCompare(b.service)
          : sort === "new"
            ? (b.timestamp || "").localeCompare(a.timestamp || "")
            : (a.timestamp || "~").localeCompare(b.timestamp || "~"),
    );
  const p = Math.min(page, Math.max(0, Math.ceil(rows.length / 50) - 1));
  return (
    <Panel title="Event stream" detail={rows.length + " MATCHES"}>
      <div className="filters">
        <label className="search">
          <Search size={15} />
          <input
            aria-label="Search events"
            placeholder="Search events…"
            value={q}
            onChange={(e) => {
              search(e.target.value);
              setPage(0);
            }}
          />
        </label>
        {[
          [sev, level, "All levels", Object.keys(r.levels)],
          [svc, service, "All services", Object.keys(r.services)],
        ].map((item, i) => {
          const [v, f, label, opts] = item as [
            string,
            (x: string) => void,
            string,
            string[],
          ];
          return (
            <select
              key={i}
              aria-label={label}
              value={v}
              onChange={(e) => {
                f(e.target.value);
                setPage(0);
              }}
            >
              <option value="">{label}</option>
              {opts.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          );
        })}
        <select
          aria-label="Sort events"
          value={sort}
          onChange={(e) => order(e.target.value)}
        >
          {Object.entries({
            time: "Oldest first",
            new: "Newest first",
            level: "Level A–Z",
            service: "Service A–Z",
          }).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      <div className="filters">
        <label>
          From UTC{" "}
          <input
            type="datetime-local"
            value={start}
            onChange={(e) => from(e.target.value)}
          />
        </label>
        <label>
          To UTC{" "}
          <input
            type="datetime-local"
            value={end}
            onChange={(e) => to(e.target.value)}
          />
        </label>
      </div>
      {rows.slice(p * 50, p * 50 + 50).map((e) => (
        <details key={e.id}>
          <summary>
            <span className={"level " + e.level}>{e.level}</span>
            <small>
              #{e.id} · {e.service}
            </small>
            <span className="clip">{e.message.split("\n")[0]}</span>
            {e.anomaly && <b className="warm">∆</b>}
          </summary>
          <pre>{e.message}</pre>
          <p>
            {e.timestamp || "Time unavailable"} · {e.cluster || "Ungrouped"} ·{" "}
            {e.category}
            {e.duplicate ? " · Repeated pattern" : ""}
          </p>
        </details>
      ))}
      {!rows.length && <p className="empty">No events match these filters.</p>}
      <div className="actions padded">
        <button disabled={!p} onClick={() => setPage(p - 1)}>
          Previous
        </button>
        <small>
          Page {p + 1} / {Math.max(1, Math.ceil(rows.length / 50))}
        </small>
        <button
          disabled={(p + 1) * 50 >= rows.length}
          onClick={() => setPage(p + 1)}
        >
          Next
        </button>
      </div>
    </Panel>
  );
}
export function Incident({ r }: { r: Report }) {
  const f = r.finding;
  return (
    <>
      <div className="incident">
        <div className="eyebrow">
          {f.category}　/　{f.severity}
        </div>
        <h2>{f.title}</h2>
        <p>{f.explanation}</p>
        <small>{r.origin}</small>
      </div>
      <Panel
        title="AI investigation"
        detail={
          r.ai?.status === "generated"
            ? "LLM GENERATED"
            : r.ai
              ? "LOCAL ML + RULES"
              : "SAVED REPORT"
        }
      >
        <div className="copy">
          <p>
            <strong>
              {r.ai?.provider === "groq"
                ? "Groq"
                : r.ai?.provider === "local"
                  ? "Local analysis"
                  : r.ai?.provider || r.origin}
            </strong>
            {r.ai?.model && (
              <>
                {" "}
                · <code>{r.ai.model}</code>
              </>
            )}
          </p>
          <p>{r.reason}</p>
          <p>
            <button
              onClick={() =>
                document.getElementById("supporting-events")?.scrollIntoView()
              }
            >
              {f.evidence.length} supporting{" "}
              {f.evidence.length === 1 ? "event" : "events"}
            </button>
            {" · "}
            <button
              onClick={() =>
                document.getElementById("retrieved-sources")?.scrollIntoView()
              }
            >
              {r.sources.length} retrieved{" "}
              {r.sources.length === 1 ? "source" : "sources"}
            </button>
          </p>
          <small>Event IDs {f.evidence.map((id) => `#${id}`).join(", ")}</small>
          {r.sources.length > 0 && (
            <p>{r.sources.map((source) => source.title).join(" · ")}</p>
          )}
        </div>
      </Panel>
      <div className="split">
        <Panel title="Probable root cause">
          <div className="copy">
            <p>{f.root_cause}</p>
            <h3>Alternative hypotheses</h3>
            <ul>
              {f.alternatives.map((v, i) => (
                <li key={i}>{v}</li>
              ))}
            </ul>
            <h3>Affected components</h3>
            <p>{f.components.join(", ")}</p>
            <h3>Severity reasoning</h3>
            <p>{f.reasoning}</p>
          </div>
        </Panel>
        <Panel title="Troubleshooting">
          <div className="copy">
            <ol>
              {f.steps.map((v, i) => (
                <li key={i}>{v}</li>
              ))}
            </ol>
            {f.code && (
              <>
                <h3>Illustrative code</h3>
                <pre>{f.code}</pre>
              </>
            )}
            <h3>Prevention</h3>
            <p>{f.prevention.join(" ") || "No action suggested."}</p>
          </div>
        </Panel>
      </div>
      <Panel
        title="Related failure signatures"
        detail={r.groups.length + " SIGNATURES"}
      >
        {r.groups.length ? (
          r.groups.map((g) => (
            <details key={g.id}>
              <summary>
                <small>{g.id}</small>
                <span className="clip">{g.message.split("\n")[0]}</span>
                <small>{g.count}×</small>
              </summary>
              <pre>{g.message}</pre>
              <p>
                {g.category} · {Object.keys(g.services).join(", ")} · Evidence{" "}
                {g.evidence.map((id) => "#" + id).join(", ")}
              </p>
            </details>
          ))
        ) : (
          <p className="empty">No error signatures in this capture.</p>
        )}
      </Panel>
      <div id="supporting-events">
        <Panel title="Supporting events" detail="REDACTED INPUT">
          {r.logs
            .filter((e) => f.evidence.includes(e.id))
            .map((e) => (
              <div className="copy" key={e.id}>
                <small>
                  EVENT #{e.id} · {e.service}
                </small>
                <pre>{e.message}</pre>
              </div>
            ))}
        </Panel>
      </div>
      <Panel title="Related failures" detail="GROUPED SIGNATURES">
        {r.groups.map((g) => (
          <details key={g.id}>
            <summary>
              {g.id} · {g.category} · {g.count} events
            </summary>
            <pre>{g.message}</pre>
            <p>Example events {g.evidence.join(", ")}</p>
          </details>
        ))}
        {!r.groups.length && <p className="empty">No related errors.</p>}
      </Panel>
      <Panel title="Temporal evidence">
        <Chart data={r.timeline} />
        <p className="padded">
          {r.hypotheses.length
            ? r.hypotheses
                .slice(0, 3)
                .map(
                  (h) =>
                    "#" + h.evidence.join(" → #") + " (" + h.seconds + "s)",
                )
                .join("　·　") + " · Verify shared request IDs."
            : "No cross-service error pair within two minutes."}
        </p>
      </Panel>
      <div id="retrieved-sources">
        <Panel title="Retrieved documentation" detail="SOURCE EXCERPTS">
          {r.sources.map((c) => (
            <div className="copy" key={c.id}>
              <small>
                CHUNK {c.id} ·{" "}
                {f.references.includes(c.id) ? "REFERENCED" : "RETRIEVED"}
              </small>
              <h3>
                {c.url ? (
                  <a href={c.url} target="_blank" rel="noreferrer">
                    {c.title} ↗
                  </a>
                ) : (
                  c.title
                )}
              </h3>
              <p>{c.text}</p>
            </div>
          ))}
          {!r.sources.length && (
            <p className="empty">No matching source found.</p>
          )}
        </Panel>
      </div>
      <Panel title="Limits of this capture">
        <p className="copy">
          {f.limitations}　{r.missing_time} events without a timestamp.{" "}
          {r.rejected} malformed records skipped. Anomaly calculation:{" "}
          {r.anomaly_status}.
        </p>
      </Panel>
      <div className="actions">
        <button onClick={() => downloadText(r)}>
          <Download size={15} />
          Export text report
        </button>
        <button onClick={() => download(r)}>
          <Download size={15} />
          Export JSON report
        </button>
      </div>
    </>
  );
}
export function Archive({
  hist,
  open,
  del,
  act,
}: {
  hist: History[];
  open: (id: string) => void;
  del: (id: string) => void;
  act: Act;
}) {
  const [q, set] = useState("");
  const items = hist.filter((h) =>
    (h.title + " " + h.id).toLowerCase().includes(q.toLowerCase()),
  );
  return (
    <Panel title="Saved investigations" detail={hist.length + " REPORTS"}>
      <div className="filters">
        <input
          placeholder="Search investigations…"
          value={q}
          onChange={(e) => set(e.target.value)}
          aria-label="Search investigations"
        />
      </div>
      {items.map((h) => (
        <div key={h.id} className="signature">
          <button className="plain" onClick={() => open(h.id)}>
            {h.title}
            <small>
              {new Date(h.created).toLocaleString()} · {h.total} events
            </small>
          </button>
          <button
            aria-label="Export investigation"
            onClick={() =>
              act(async () => download(await api<Report>("reports/" + h.id)))
            }
          >
            <Download size={15} />
          </button>
          <button aria-label="Delete investigation" onClick={() => del(h.id)}>
            <Trash2 size={15} />
          </button>
        </div>
      ))}
      {!items.length && <p className="empty">No matching investigations.</p>}
    </Panel>
  );
}
export function Knowledge({
  docs,
  refresh,
  act,
  readOnly = false,
}: {
  docs: Doc[];
  refresh: () => Promise<void>;
  act: Act;
  readOnly?: boolean;
}) {
  const [title, t] = useState(""),
    [body, b] = useState("");
  return (
    <>
      {!readOnly && (
        <Panel title="Add a document">
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              void act(async () => {
                await api("documents", "POST", { title, body });
                await refresh();
                t("");
                b("");
              });
            }}
          >
            <label>
              Document title
              <input
                required
                maxLength={120}
                value={title}
                onChange={(e) => t(e.target.value)}
              />
            </label>
            <label>
              Reference text
              <textarea
                required
                maxLength={20000}
                rows={4}
                value={body}
                onChange={(e) => b(e.target.value)}
              />
            </label>
            <div className="actions">
              <button className="primary">
                <Plus size={14} /> Add to index
              </button>
              <label className="button">
                Import TXT / MD
                <input
                  type="file"
                  accept=".txt,.md"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f)
                      void act(async () => {
                        if (f.size > 20000)
                          throw Error("Reference limit is 20 KB.");
                        b(await f.text());
                        t(f.name);
                      });
                  }}
                />
              </label>
            </div>
          </form>
        </Panel>
      )}
      <Panel title="Indexed sources" detail={docs.length + " DOCUMENTS"}>
        {docs.map((d) => (
          <details key={d.id}>
            <summary>
              <FileText size={15} />
              {d.title}
            </summary>
            <p>{d.body}</p>
            <div className="actions padded">
              {d.url && (
                <a href={d.url} target="_blank" rel="noreferrer">
                  Official reference ↗
                </a>
              )}
              {!readOnly && (
                <button
                  onClick={() => {
                    if (confirm("Delete this source from future retrieval?"))
                      void act(async () => {
                        await api("documents/" + d.id, "DELETE");
                        await refresh();
                      });
                  }}
                >
                  Delete source
                </button>
              )}
            </div>
          </details>
        ))}
      </Panel>
    </>
  );
}
export function Settings({
  cfg,
  save,
  act,
}: {
  cfg: Config;
  save: (s: Config) => Promise<void>;
  act: Act;
}) {
  const [s, set] = useState(cfg),
    [status, msg] = useState("");
  return (
    <Panel title="Workspace preferences">
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          void act(async () => {
            await save(s);
            msg("Settings saved.");
          });
        }}
      >
        <label>
          Analysis provider
          <select
            value={s.provider}
            onChange={(e) => set({ ...s, provider: e.target.value, model: "" })}
          >
            <option value="local">Local ML + rules</option>
            <option value="openai">OpenAI</option>
            <option value="gemini">Gemini</option>
            <option value="groq">Groq</option>
          </select>
        </label>
        {s.provider !== "local" && (
          <label>
            Model override
            <input
              value={s.model}
              placeholder={
                s.provider === cfg.provider && cfg.ai_model
                  ? cfg.ai_model
                  : s.provider === "groq"
                    ? "openai/gpt-oss-20b"
                    : s.provider === "gemini"
                      ? "gemini-2.5-flash"
                      : "gpt-4o-mini"
              }
              onChange={(e) => set({ ...s, model: e.target.value })}
            />
            <small>Set the provider key in the server’s .env file.</small>
          </label>
        )}
        <label>
          Reference tail fraction ({Math.round(s.fraction * 100)}%)
          <input
            type="range"
            min=".01"
            max=".30"
            step=".01"
            value={s.fraction}
            onChange={(e) => set({ ...s, fraction: +e.target.value })}
          />
        </label>
        <small>
          The fraction sets a cutoff from reference scores. It can flag any
          number of later minutes.
        </small>
        <label>
          Appearance
          <select
            value={s.theme}
            onChange={(e) => set({ ...s, theme: e.target.value })}
          >
            <option value="graphite">Graphite</option>
            <option value="contrast">High contrast</option>
          </select>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={s.retain}
            onChange={(e) => set({ ...s, retain: e.target.checked })}
          />
          Save new investigations in local history
        </label>
        <div className="actions">
          <button className="primary">Save settings</button>
          <button
            type="button"
            onClick={() =>
              act(async () =>
                msg(
                  (await api<{ message: string }>("connection", "POST", s))
                    .message,
                ),
              )
            }
          >
            Test connection
          </button>
        </div>
        <small role="status">{status}</small>
      </form>
    </Panel>
  );
}
