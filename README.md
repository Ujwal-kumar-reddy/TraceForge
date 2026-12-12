# TraceForge 3.0.4

[3.0.4 grounding audit and verification](docs/RELEASE-3.0.4.md)

[3.0.3 Groq recovery and verification](docs/RELEASE-3.0.3.md)

[3.0.2 Groq compatibility and verification](docs/RELEASE-3.0.2.md)

[3.0.1 bug fix and verification](docs/RELEASE-3.0.1.md)

**Find the problem. Fix it faster.** [Release report and measurements](docs/RELEASE-3.md) · [Investigation](docs/screenshots/investigation.png) · [Python diagnosis](docs/screenshots/python.png) · [Mobile](docs/screenshots/mobile.png)

A local-first investigation workspace for application logs and stack traces. Upload a capture, inspect unusual minutes, follow a recurring failure back to its original event, and export a cited investigation. The included React frontend runs from the Python server. The default workflow works without a provider account, GPU or model download.

![TraceForge overview with 219 parsed sample events](docs/screenshots/overview.png)

## Publish on GitHub and Render

Update the existing GitHub repository and Render service using the [deployment guide](docs/RENDER.md). Public demo analysis and exports work without provider credentials. The server enables optional, access-code-protected Groq when configured.

## Run on Windows

1. Install **64-bit Python 3.12** with the Windows Python launcher. Extract the entire ZIP into a writable folder.
2. Open **Start-TraceForge.cmd**. The first run creates a virtual environment and installs the Python dependencies. Internet access is required for installation.
3. Open **http://127.0.0.1:8000**. The initial overview runs the supplied synthetic sample through the real analysis engine. It leaves history empty.
4. Choose **New Analysis → Upload**, select **samples/mixed.json**, then **Analyze capture**. Inspect event #2, its source cards and the HTTP 503 four seconds later. Export the text report for a human reader or the JSON report for reprocessing.
5. Press Ctrl+C in the server window to stop. Reopen the launcher to use the same local database.

Equivalent PowerShell commands from the folder containing this README:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

If the port is occupied, change both the command and browser URL to port 8001. Local startup uses the built assets in `frontend/dist`. Node is needed only for frontend development. Linux setup uses `python3.12 -m venv .venv` and `.venv/bin/python` in the same commands.

## Problem and workflow

A single upstream failure can produce several errors across services. Raw frequency, a stack trace and an LLM explanation each answer different questions. TraceForge retains the redacted events, builds groups and time windows, retrieves related references, and attaches the working hypothesis to specific event and document IDs.

| Workspace | What it does |
|---|---|
| Overview | Counts events, errors, warnings, dense clusters and anomalous minutes for the selected capture. Inspect observed-minute activity with the pointer or keyboard slider. Click a signature to filter the explorer. |
| New Analysis | Accepts pasted text, multiline traces, LOG, TXT, CSV, JSON arrays/objects and JSON lines. The file picker reads text locally. |
| Log explorer | Searches messages, categories and cluster IDs. Filters by severity, service and UTC time. Sorts, paginates and expands all accepted events. |
| Error Analyzer | Shows the primary finding, alternatives, severity reasoning, affected components, specific checks, illustrative code when applicable, supporting events, temporal relationships and retrieved source excerpts. |
| Knowledge base | Inspect source notes, import TXT/Markdown or paste a runbook, add documents and delete entries. Changes affect future retrieval. Saved reports retain their evidence snapshots. |
| Investigations | Search, reopen, export or delete saved reports. |
| Settings | Choose a provider and model, test connectivity, adjust expected anomaly fraction, toggle retention and select an accessible high-contrast theme. |

## Architecture

```mermaid
flowchart TD
    UI["React + TypeScript"] --> API["FastAPI • validation and limits"]
    API --> P["Parse and redact"]
    P --> ML["Window statistics, Isolation Forest, TF-IDF and DBSCAN"]
    ML --> R["Primary signature and evidence IDs"]
    KB["SQLite documents"] --> V["Chunk and vectorize"]
    R --> V
    V --> L["Local diagnosis"]
    V --> G["Consented provider call"]
    G --> C["Validate schema and references"]
    C --> S["Investigation snapshot"]
    L --> S
    S --> UI
    S --> H["SQLite history when enabled"]
```

**Implementation choices.** React 18, TypeScript, Vite and Lucide icons power the UI. Custom CSS and SVG plotting keep the responsive console, chart interactions and visual states small. Python 3.12, FastAPI, Pydantic, NumPy, scikit-learn, httpx and SQLite power the backend. Standard-library SQLite transactions suit a local single-process workspace. Exact sparse vector search suits the bounded knowledge base and provides a no-download path on a typical laptop. PostgreSQL storage, dense transformer embeddings, FAISS and Ollama are future extensions.

**Upgrade from the supplied archive.** Preserves the sample format, demo capture, local server, history and JSON export. The original minute detector and clustering are retained and refactored. New parsing handles raw traces and missing times, the explorer includes all accepted rows, and report summaries have their own database columns. This ZIP includes a new database schema. The supplied v1 ZIP contained no database. Existing user-created v1 databases need a separate migration and should be kept with the original application.

## Input and analysis details

- Text example: `2026-05-14T08:01:04Z ERROR [catalog] MongoServerSelectionError: connect ECONNREFUSED 127.0.0.1:27017`.
- Text supports ISO timestamps, levels, bracketed services, service=name, a lowercase service followed by a capitalized message after timestamp and level, and common HTTP access logs. Structured events accept `timestamp/time`, `level/severity`, `service/component`, and `message/msg/error`. CSV uses the same column names and requires a message column. Missing severity is inferred conservatively from known signatures and exception vocabulary.
- Event IDs are assigned in input order. Naive timestamps are treated as UTC. Events with absent or invalid timestamps remain inspectable and are excluded from time-based statistics. Indented continuations join the preceding event. Malformed JSON-line records are counted. Free-form text can represent a legitimate unclassified event.
- Limits are 2,000,000 decoded UTF-8 bytes, 5,000 lines or records, and 20,000 characters per event or assembled trace. The backend also caps raw JSON request bytes. Split larger captures by time or service.
- **Normalization and duplicates.** Numeric identifiers and common hex identifiers are normalized. A duplicate means a repeated normalized pattern within this capture. Both original redacted messages remain available.
- **Similar failures.** First isolate failure families, preserving HTTP status codes and missing module names. Mask correlation IDs and embedded timestamps. Exact matches use a single-pattern fast path. Character n-gram TF-IDF creates sparse vectors over unique error patterns. Cosine DBSCAN uses ε=0.45 and min_samples=2. Pattern frequency supplies sample weights so repeated events contribute density. C identifiers are density clusters. S identifiers are individual noise points. These are capture-local IDs.
- **Anomaly detection.** Each observed UTC minute contributes volume, severity, failure wording and log-template features. A capture-local Isolation Forest scores later minutes against an earlier reference. Small or constant references use empirical upper-tail scores instead. Reference minutes are unscored. Fewer than 10 timestamped minutes leave the detector without a baseline. The default reference tail fraction is 3% for new workspaces. Previously saved workspace settings are retained. Scores are rankings on a model scale.
- **Spikes.** Compare error counts to the preceding 5–30 observed minute buckets. Flag counts above the historical median plus the larger of 3 and 3 × 1.4826 × MAD. This operational heuristic is independent of the forest. Gaps in logging do not create artificial zero buckets.
- **Temporal relationships.** For an error, find a recent error in another service up to 120 seconds earlier. Keep up to 50 example links per report. Correlation supports a follow-up trace or request-ID check. It cannot establish a dependency.
- **Error categories.** Deterministic rules cover Python imports, Java null references, JavaScript-style TypeErrors, React rendering/hooks, MongoDB and PostgreSQL connectivity, deadlocks, Docker process failures, memory exhaustion, HTTP response codes, API authentication, DNS and network failures. The highest-frequency signature supplies the primary hypothesis. Weak or unknown signatures stay unresolved.

## RAG and provider configuration

The knowledge base starts with sixteen project-authored reference notes linked to official Python, Node.js, MongoDB, PostgreSQL, Java, React, Docker, scikit-learn and MDN pages. These are short source-based summaries. The application does not crawl those sites at runtime.

1. Ingest the text and retain its title, document ID and optional built-in source URL.
2. Chunk by word boundaries into up to 120 words with a stride of 95. Assign a document-and-chunk ID.
3. Fit a character 3–5-gram TF-IDF embedding space on the current chunks. Project the leading failure into that same space.
4. Rank by cosine similarity. Curated sources need a matching topic and similarity of at least 0.065. Custom chunks need a shared non-generic term and at least 0.16 similarity. Return zero to three chunks. The score is lexical similarity. Identifiers and error names match well, while paraphrases may be missed.
5. With per-run consent, send bounded representative events, retrieved chunks and the output schema to the selected provider alongside ML counts and cluster findings. The request schema lists the available event and source IDs. On return, validate those IDs, the structured fields and the grounding of the prose against the same context. The frontend resolves source links from server-owned metadata. Server diagnostics identify failed grounding checks by fixed reason code.
6. Without consent, a key, or a valid provider response, show a labelled **Local ML + rules** diagnosis, with the reason recorded in the report. Reference validation checks provenance. It cannot establish that a generated explanation is true.

For Groq locally, copy `.env.example` to `.env`, set `GROQ_API_KEY`, and restart. In **Settings**, select **Groq** and save. Use **Test connection** for a small provider request that contains zero log excerpts. Leave model override blank to use `GROQ_MODEL` or its default `openai/gpt-oss-20b`. OpenAI and Gemini remain available through their existing keys.

In **New Analysis**, check the consent box to send selected redacted events, retrieved chunks and computed ML findings for that run. The **AI investigation** panel displays the provider, model, result provenance and links to the report’s supporting events and sources. Provider errors leave the rule-based report available. Groq calls are limited to five per rolling minute and 30 per rolling hour per server process, with an output token cap. If Groq rejects a strict completion with HTTP 400 `json_validate_failed`, TraceForge can retry once in JSON-object mode with the same redacted context and the full finding schema in the prompt. The retry counts as a provider call and uses the same local validation. On a public deployment, the application additionally requires an operator-issued access code and keeps the report session-only.

| Environment variable | Purpose |
|---|---|
| GROQ_API_KEY | Server-side Groq bearer credential |
| GROQ_MODEL | Server default model for Groq, initially openai/gpt-oss-20b |
| TRACEFORGE_GROQ_DEMO_TOKEN | Random access code of 24–256 characters for Groq in public demo mode |
| OPENAI_API_KEY | Server-side bearer credential for the OpenAI chat adapter |
| GEMINI_API_KEY | Server-side credential for the Gemini generateContent adapter |
| TRACEFORGE_PUBLIC_DEMO | Set to 1 for session-only server mode. Render also enables this automatically. |
| TRACEFORGE_DB | Local SQLite path, default data/workspace.sqlite3 |

## Storage and API

`cases` stores the ID, UTC creation time, title, total, error count and complete redacted JSON snapshot. `docs` stores the retrieval corpus. `config` stores workspace preferences. Transactions commit complete records together. Summary reads avoid loading capture payloads. Turning off retention keeps new reports in browser memory until refresh or navigation to another capture. Existing reports remain under Investigations. The local database has no application-level encryption.

Interactive API schema runs at **http://127.0.0.1:8000/docs**. Routes below use the `/api` prefix.

| Method | Route | Contract |
|---|---|---|
| POST | /analyze | JSON with logs, optional format (text/json/csv), and consent (default false). Returns events, aggregates, groups, finding, sources and origin. Use ?stream=true for newline-delimited stage messages and a final report or error. Use sample=true to exclude a demo from history. Send consent_provider and, on gated deployments, ai_access_code only for the selected run. |
| GET | /spike, /sample, /preview | Raw sample or computed unsaved preview |
| GET | /reports | Saved summaries in descending creation order |
| GET, DELETE | /reports/{id} | Read or delete a complete investigation |
| GET | /reports/{id}/export | Download saved JSON |
| GET, POST | /documents | List notes or add a title and body |
| DELETE | /documents/{id} | Remove a document from future retrieval |
| GET, PUT | /settings | Read or replace provider, model, fraction, retain and theme preferences |
| POST | /connection | Test supplied settings without log evidence |

Local PowerShell example:

```powershell
$body = @{logs="ERROR [catalog] MongoServerSelectionError: connect ECONNREFUSED 127.0.0.1:27017"; consent=$false} | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -ContentType "application/json" -Uri "http://127.0.0.1:8000/api/analyze" -Body $body
$result.finding
```

For this input the local engine returns category **MongoDB**, title **MongoDB connection failure**, evidence **[1]**, one error, one singleton and zero anomalous minutes. It suggests verifying the listener and connection address. That diagnosis is a hypothesis for the operator to check. For a grounded correction example, analyze `samples/import-failure.txt`. The supplied stack frame identifies the obsolete import and TraceForge recommends `from sklearn.model_selection import train_test_split`.

## Evaluation

On the larger disjoint BGL holdout, TraceForge 2.1 improved minute-level F1 from **0.557 to 0.811** with the validation-selected template-aware Isolation Forest. On the original sparse 415-minute holdout, the template-aware approach showed weak discrimination. See [the experiment report](docs/ANOMALY-EVALUATION.md) for both comparisons, confusion matrices, leakage checks, thresholds, commands and deployment differences.

Run `python -m evaluation.regression` for the diagnostic fixtures. Retrieval precision rose from 7/31 to 14/14 and recall from 7/14 to 14/14 on 13 development cases. Clustering adjusted Rand index rose from 0.588 to 1 on eight synthetic messages. The new 210-event spike sample flagged only 10:15–10:17 UTC with the empirical fallback. These are small regression checks. See the release report for the BGL replay.

The synthetic checkout sample remains a functional demonstration. Its 219 events and 69 errors appear immediately. The first 12 observed minutes establish the reference, and the three later burst minutes are flagged. See `samples` for example captures and `tests` for the regression suite.

## Build, test and Docker

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
npm ci
npm run build
cd ..
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests/browser_smoke.py
```

Node 22 is suitable for frontend development. Run the Python server on port 8000 and `npm run dev` in `frontend` for Vite's development proxy. The browser smoke test starts a disposable server and database, tests the compiled UI, and writes screenshots. To use an existing Chromium executable, set `CHROMIUM_PATH` to its path.

With Docker Desktop running, use `docker compose up --build`, open **http://127.0.0.1:8000**, then `docker compose down` to stop. The image uses the prebuilt frontend, runs as an unprivileged user and stores SQLite in a named volume. Compose reads optional provider credentials from the local environment or .env. The supplied workflow rebuilds the UI and runs backend and browser tests on GitHub Actions.

## Verification and delivery status

| Area | Result for this release |
|---|---|
| Local installation | Installed pinned Python dependencies in a clean Linux Python 3.12 environment. |
| Backend and ML | 89 pytest cases passed. One upstream TestClient deprecation warning. Full transcript in docs/pytest-results.txt. |
| Frontend | Strict TypeScript check and Vite production build passed. Build output in docs/frontend-build.txt. |
| Browser | Chromium at 360, 390, 768, 1024 and 1440 px passed upload, export, filters, navigation, document management, settings and history flows. Screenshots are real captures in docs/screenshots. Mobile checks used viewport emulation. |
| External inference | OpenAI, Gemini and Groq request/response shapes tested with mocked HTTP transport. Live authentication, quota, model availability and generated quality require a configured key. |
| Deployment | Windows launcher, Compose and CI configuration supplied. Native Windows execution, Docker execution and hosted CI were unverified. |
| Outstanding | Multi-user authentication, streaming ingestion, persistent cross-capture learning, dense retrieval and PostgreSQL storage remain future work. |

## Privacy and operating limits

Run on loopback for a single trusted operator. Host validation and cross-origin write checks, request and record limits, rate limits on analysis/provider tests, a two-run concurrency cap, parameterized SQL, bounded provider timeouts, React text rendering and reference validation are implemented. Raw text is analyzed as data. No log content, shell suggestion or code snippet is executed. Provider endpoints are fixed. Secrets such as common credential fields, bearer tokens and credentialed URLs are redacted before persistence and inference. Custom secrets, personal data and application-specific formats can pass through: inspect sensitive material before enabling external analysis. Retrieved runbook excerpts are included in the consent notice.

The application has no tenancy, authentication, encryption at rest or general proof against prompt injection. Prompts label evidence as untrusted, and the model has no tools. A model can still draw an incorrect conclusion. Local rules can conflate messages. TF-IDF similarity is vocabulary-dependent, DBSCAN has unfavorable worst-case memory use, and missing minutes are unobserved. Data-changing browser requests must originate from the same origin. The application is scoped to a local workspace.

## Repository guide

- `backend/ingest.py` — parsing and redaction
- `backend/engine.py`, `catalog.py` — ML, statistics and diagnostic signatures
- `backend/knowledge.py`, `providers.py`, `diagnosis.py` — document retrieval, LLM adapters and structured findings
- `backend/store.py`, `main.py` — persistence, limits and API
- `frontend/src`, `frontend/dist` — typed React source and ready-to-serve build
- `evaluation`, `samples`, `tests` — public-data evaluation, synthetic captures and tests
- [Interview walkthrough and resume bullets](docs/INTERVIEW.md)

**Verification boundaries.** Windows launch and Docker instructions are supplied for local use. This release was executed on Linux. A hosted GitHub Actions run, native Windows run, Docker build and live provider request were not executed for this delivery. One dependency deprecation warning appears in the passing pytest transcript. External APIs use separate developer credentials. A ChatGPT or Gemini consumer subscription does not configure the adapters.

### Upgrade a local 2.2 workspace

Stop the old server and back up its data folder. Keep your original database path, existing environment file and repository metadata. Replace the generated frontend/dist directory with the included one. Copy the remaining project files over their matching paths. The first start adds seven new reference notes to the local database. Existing reports and custom notes remain available. **Local history for new runs is off by default, including after migration.** To retain future non-sample reports, explicitly enable Save new investigations under Settings. Public mode never writes them. Previously saved reports retain their old findings. Rerun from the original input to obtain updated results.
