import { useState } from "react";
import { Download, Trash2, FileText, Plus } from "lucide-react";
import {
  api,
  count,
  download,
  type Report,
  type History,
  type Config,
  type Doc,
} from "./types";
export type Act = (fn: () => Promise<void>) => Promise<void>;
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
    <Panel title="Saved investigations" detail={count(hist.length, "report")}>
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
              {new Date(h.created).toLocaleString()} · {count(h.total, "event")}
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
            <option value="graphite">Garden light</option>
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
