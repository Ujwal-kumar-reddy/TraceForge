import { useState } from "react";
import {
  Activity,
  TriangleAlert,
  Percent,
  Layers3,
  RadioTower,
  Component,
  Upload,
  ClipboardPaste,
  Play,
  Route,
  X,
  Copy,
  ArrowRight,
} from "lucide-react";
import { affected, type Report, type Inspect, type Filter } from "./types";
import { Panel } from "./pages";
import { Chart } from "./chart";
export function CopyText({ text }: { text: string }) {
  const [status, set] = useState("Copy");
  return (
    <button
      aria-label={status}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          set("Copied");
        } catch {
          set("Select text to copy");
        }
        setTimeout(() => set("Copy"), 2500);
      }}
    >
      <Copy />
      {status}
    </button>
  );
}
function Bars({
  items,
  select,
}: {
  items: [string, number, string][];
  select: (v: string) => void;
}) {
  const max = Math.max(1, ...items.map((i) => i[1]));
  return (
    <div className="bars">
      {items.length ? (
        items.map(([label, n, key]) => (
          <button
            key={key}
            className={"bar " + key.replace(/[^A-Z]/g, "")}
            title={label + " · " + n + " — inspect events"}
            onClick={() => select(key)}
          >
            <span>{label}</span>
            <i>
              <i style={{ width: (n / max) * 100 + "%" }} />
            </i>
            <b>{n}</b>
          </button>
        ))
      ) : (
        <p>No errors in this capture.</p>
      )}
    </div>
  );
}
export function Overview({
  r,
  inspect,
  go,
  invite,
  tour,
  dismiss,
}: {
  r: Report;
  inspect: Inspect;
  go: (page: string, f?: Filter, mode?: string) => void;
  invite: boolean;
  tour: () => void;
  dismiss: () => void;
}) {
  const metrics = [
    ["Events", r.total, "All parsed records", Activity, {}],
    [
      "Errors",
      r.errors,
      "Error or critical",
      TriangleAlert,
      { kind: "errors" },
    ],
    [
      "Error rate",
      ((100 * r.errors) / r.total).toFixed(1) + "%",
      "Share of all events",
      Percent,
      { kind: "errors" },
    ],
    [
      "Affected services",
      affected(r).length,
      "Named error sources",
      Layers3,
      { kind: "affected" },
    ],
    [
      "Unusual minutes",
      r.anomalies,
      "Above baseline",
      RadioTower,
      { kind: "anomaly" },
    ],
    [
      "Error groups",
      r.groups.length,
      "Distinct signatures",
      Component,
      { kind: "errors" },
    ],
  ] as const;
  const services = new Map<string, number>();
  r.logs.forEach((e) => {
    if (e.cluster) services.set(e.service, 1 + (services.get(e.service) || 0));
  });
  const [scores, show] = useState(false);
  return (
    <>
      {r.sample && (
        <div className="hero">
          <div className="eyebrow">
            <Activity /> Incident investigation
          </div>
          <h1>
            Find the problem. <em>Fix it faster.</em>
          </h1>
          <p>
            Analyze logs and stack traces to see what failed, why it might have
            happened and how to fix it.
          </p>
          <div className="actions">
            <button className="primary" onClick={() => go("New Analysis")}>
              <Upload />
              Upload a log file
            </button>
            <button onClick={() => go("New Analysis", {}, "Paste")}>
              <ClipboardPaste />
              Paste an error
            </button>
            <button className="plain" onClick={() => go("Error Analyzer")}>
              <Play />
              Explore sample
            </button>
          </div>
        </div>
      )}
      <div className="heading">
        <div>
          <h1>{r.sample ? "Sample overview" : "Capture overview"}</h1>
          <small>
            {r.sample ? "Synthetic logs" : r.id.slice(0, 8)} ·{" "}
            {r.timeline.length} observed minutes · {r.missing_time} untimed ·{" "}
            {r.rejected} rejected
          </small>
        </div>
        {invite && (
          <div className="actions">
            <button className="plain" onClick={tour}>
              <Route />
              Take a tour
            </button>
            <button
              className="plain"
              aria-label="Dismiss tour invitation"
              onClick={dismiss}
            >
              <X />
            </button>
          </div>
        )}
        {!r.sample && (
          <button className="primary" onClick={() => go("New Analysis")}>
            New analysis
          </button>
        )}
      </div>
      <div className="metrics">
        {metrics.map(([label, n, hint, Icon, f]) => (
          <button
            key={label}
            title={hint}
            onClick={() =>
              label === "Error groups"
                ? document.getElementById("groups")?.scrollIntoView()
                : inspect(f)
            }
          >
            <span>
              <Icon />
              {label}
            </span>
            <strong>{n}</strong>
            <small>{hint}</small>
          </button>
        ))}
      </div>
      <div className="grid">
        <section className="panel">
          <header>
            <h2>{scores ? "Anomaly scores" : "Event activity"}</h2>
            <button onClick={() => show(!scores)}>
              {scores ? "Show events" : "Anomaly scores"}
            </button>
          </header>
          <Chart
            data={r.timeline}
            scores={scores}
            key={String(scores)}
            inspect={inspect}
          />
          {scores && (
            <small>
              {r.anomaly_status} Higher scores indicate more unusual activity.
              These are relative scores, not percentages.
            </small>
          )}
        </section>
        <Panel title="Severity distribution" detail={r.total + " events"}>
          <div className="strip">
            {Object.entries(r.levels).map(([name, n]) => (
              <button
                className={name}
                key={name}
                title={name + " · " + n}
                aria-label={"Inspect " + name}
                onClick={() => inspect({ level: name })}
                style={{ width: (100 * n) / r.total + "%" }}
              />
            ))}
          </div>
          {Object.entries(r.levels).map(([name, n]) => (
            <button
              key={name}
              className="severity plain"
              onClick={() => inspect({ level: name })}
            >
              <i className={name} />
              {name}
              <span className="spacer" />
              <small>{((100 * n) / r.total).toFixed(1)}%</small>
              <b>{n}</b>
            </button>
          ))}
        </Panel>
      </div>
      <div className="grid" id="groups">
        <Panel title="Error groups" detail="Select to inspect">
          <Bars
            items={r.groups.map((g) => [g.name || g.category, g.count, g.id])}
            select={(group) => inspect({ group })}
          />
          <button className="plain" onClick={() => go("Error Analyzer")}>
            View investigation <ArrowRight />
          </button>
        </Panel>
        <Panel title="Errors by service">
          <Bars
            items={[...services]
              .sort((a, b) => b[1] - a[1])
              .map(([s, n]) => [s, n, s])}
            select={(service) => inspect({ service, kind: "errors" })}
          />
        </Panel>
      </div>
    </>
  );
}
export function Explorer({ r, initial }: { r: Report; initial: Filter }) {
  const [f, set] = useState<
      Filter & { query?: string; start?: string; end?: string; sort?: string }
    >(initial),
    [page, paginate] = useState(0);
  const update = (k: string, v: string) => {
    set({ ...f, [k]: v });
    paginate(0);
  };
  const rows = r.logs.filter(
    (e) =>
      (!f.id || String(e.id) === f.id) &&
      (!f.minute || e.timestamp?.startsWith(f.minute)) &&
      (!f.level || e.level === f.level) &&
      (!f.category || e.category === f.category) &&
      (!f.group || e.cluster === f.group) &&
      (!f.service || e.service === f.service) &&
      (!f.start || (e.timestamp && e.timestamp >= f.start)) &&
      (!f.end || (e.timestamp && e.timestamp.slice(0, 16) <= f.end)) &&
      (!f.kind ||
        (f.kind === "anomaly"
          ? e.anomaly
          : e.cluster && (f.kind !== "affected" || e.service !== "unknown"))) &&
      (!f.query ||
        [e.message, e.category, e.service, e.cluster, "#" + e.id]
          .join(" ")
          .toLowerCase()
          .includes(f.query.toLowerCase())),
  );
  if (f.sort === "Newest") rows.reverse();
  if (f.sort === "Severity")
    rows.sort((a, b) => a.level.localeCompare(b.level));
  if (f.sort === "Service")
    rows.sort((a, b) => a.service.localeCompare(b.service));
  if (f.sort === "Input order") rows.sort((a, b) => a.id - b.id);
  function select(
    k: keyof typeof f,
    label: string,
    options: string[],
    labels = options,
  ) {
    return (
      <select
        aria-label={label}
        value={f[k] || ""}
        onChange={(e) => update(k, e.target.value)}
      >
        <option value="">{label}</option>
        {options.map((o, i) => (
          <option key={o} value={o}>
            {labels[i]}
          </option>
        ))}
      </select>
    );
  }
  return (
    <Panel title="Event stream" detail={rows.length + " of " + r.total}>
      <div className="filters">
        <input
          type="search"
          placeholder="Search events…"
          aria-label="Search events"
          value={f.query || ""}
          onChange={(e) => update("query", e.target.value)}
        />
        {select("level", "All levels", Object.keys(r.levels))}
        {select("service", "All services", Object.keys(r.services))}
        {select(
          "group",
          "All groups",
          r.groups.map((g) => g.id),
        )}
        {select("category", "All categories", [
          ...new Set(r.logs.map((e) => e.category)),
        ])}
        {select(
          "kind",
          "All activity",
          ["errors", "affected", "anomaly"],
          ["Errors & critical", "Named error sources", "Unusual minutes"],
        )}
        {select("sort", "Oldest first", [
          "Newest",
          "Severity",
          "Service",
          "Input order",
        ])}
        <label>
          From UTC
          <input
            type="datetime-local"
            value={f.start || ""}
            onChange={(e) => update("start", e.target.value)}
          />
        </label>
        <label>
          Until UTC
          <input
            type="datetime-local"
            value={f.end || ""}
            onChange={(e) => update("end", e.target.value)}
          />
        </label>
        {f.id && <span>Event #{f.id}</span>}
        {f.minute && <span>{f.minute} UTC</span>}
        <button
          onClick={() => {
            set({});
            paginate(0);
          }}
        >
          Clear all filters
        </button>
      </div>
      {rows.slice(50 * page, 50 * page + 50).map((e) => (
        <details key={e.id} open={!!f.id || undefined}>
          <summary className="record">
            <span>
              #{e.id} · {e.timestamp?.replace("T", " ") || "Untimed"}
            </span>
            <b className={"badge " + e.level}>{e.level}</b>
            <b>{e.service}</b>
            <code>{e.message.slice(0, 120)}</code>
            <span>
              {e.cluster} {e.anomaly ? "· Unusual" : ""}
            </span>
          </summary>
          <pre>{e.message}</pre>
          <p>
            {e.category} · {e.duplicate ? "Repeated" : "First occurrence"} ·{" "}
            {e.anomaly ? "Unusual minute" : "No anomaly flag"}
          </p>
          <small>Pattern · {e.pattern}</small>
          <CopyText text={e.message} />
        </details>
      ))}
      {!rows.length ? (
        <p>No matching events. Clear filters to see the full capture.</p>
      ) : (
        <div className="actions pager">
          <button disabled={!page} onClick={() => paginate(page - 1)}>
            Previous
          </button>
          {page + 1} / {Math.ceil(rows.length / 50)}
          <button
            disabled={50 * (page + 1) >= rows.length}
            onClick={() => paginate(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </Panel>
  );
}
