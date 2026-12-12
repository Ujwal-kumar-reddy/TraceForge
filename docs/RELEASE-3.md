# TraceForge 3.0 release and verification report

This release upgrades the available 2.2 source tree in place. It contains the complete source and built web app. The working copy had no Git metadata. No remote, repository, commit, push or deployment was created. Keep the existing checkout and Render service.

## Delivered workflow

- **Start** with the guided tour, drag and drop, paste, or one of seven labelled samples. All samples use the analysis pipeline. File reading stays in the browser until submission. Backend progress comes from real processing callbacks over NDJSON. Fast steps may appear together if a proxy buffers output.
- **Understand** the capture with six metrics, time series for events, errors and anomaly scores, severity and service breakdowns, and error group bars. Explore keyboard-selectable minutes and filter the underlying records. The explorer sorts, searches, paginates 50 records per page, expands and copies redacted messages.
- **Investigate** the main failure with simple or expanded technical detail. The report separates observations, possible explanations, alternatives, missing details, checks, verification and prevention. Evidence links open individual events. Text, JSON and browser Print / PDF exports work locally. A syntax-specific example is `ModuleNotFoundError: No module named 'pandas'`. The report checks the interpreter, suggests `python -m pip show pandas` and a conditional installation, then verifies the import. Only recognized package mappings get install commands. Nothing executes the suggested commands.
- **Protect data** with session-only captures by default. Local SQLite history is opt-in and sample runs never enter it. The one-time migration retains old reports and custom notes, resets new report retention to off, and adds new built-in topics. The public demo disables history and shared edits. The browser remembers tour dismissal only. Data still goes to the analysis server, so use synthetic inputs on public hosts.
- **Use AI deliberately.** Groq keeps `openai/gpt-oss-20b` as the server default. OpenAI and Gemini remain available locally. Consent is per request. A public Groq call also requires a separate access code. Re-run uses the redacted, parsed capture and fresh consent. Reports distinguish representative IDs, attempted provider IDs and cited IDs. A timeout cannot establish delivery. The model gets up to eight representatives with messages truncated at 1,600 characters each, selected sources, whole-capture totals and ML context. Server counts stay separate from generated prose. The strict schema, cited event check, component validation, document allowlist and unsupported-detail checks reject common false assertions and fall back to local rules. No unvalidated provider links are rendered.

## What changed and why

Plain text once recognized only bracketed services. The reported database and payment lines now yield two known services and a three-second link. Unknown services are excluded from dependency suggestions. Time proximity alone does not show causation. Structured aliases, epoch times, HTTP access records and bracketed levels broaden ingestion.

The old global cosine cutoff admitted unrelated notes. Curated retrieval now requires topic evidence as well as vector similarity. Custom sources require lexical overlap. A word boundary prevents matching ENOTFOUND inside ModuleNotFoundError. The corpus grew from 9 to 16 project-authored summaries linked to primary documentation. The primary error drives retrieval. An unrelated secondary failure may need its own analysis.

Shared character sequences previously let DBSCAN join HTTP 404 with 503. The new grouping step partitions signatures before clustering, masks request, trace and span IDs, and uses separate module names. Exact duplicates reuse a weighted singleton shortcut. Distinct patterns still use character TF-IDF and cosine DBSCAN. Error-group counts include singletons. The benchmark normalization and anomaly scoring logic remain separate.

## Measurements

| Development check | 2.2 | 3.0 |
|---|---:|---:|
| Document precision | 7/31 (22.6%) | 14/14 (100%) |
| Document recall | 7/14 (50%) | 14/14 (100%) |
| Adjusted Rand index | 0.588 | 1.000 |

These are manually labelled, synthetic regression cases, not independent production estimates. The same 13 queries, including an expected abstention, were scored before and after. Each returned chunk is counted, with relevance judged by document title. The new corpus includes sources unavailable in 2.2, so coverage and ranking both contribute. Eight clustering messages represent four pairs. See `evaluation/before.json`, `after.json` and `regression.py`. Run `python -m evaluation.regression` from the project root. For comparison, run the same script against the archived 2.2 code.

**Synthetic anomaly regression.** `samples/spike.log` contains 30 minutes × five normal events plus 20 errors in each of three minutes, giving 210 events and 60 errors. The unchanged empirical-tail detector used a 12-minute reference and flagged only **10:15, 10:16 and 10:17 UTC**, score 0.690196 each. No hardcoded predictions. These minutes test the short-capture path. The model needs ten observed minutes, uses the first 40% (at least eight) as a reference, and cannot flag that reference. Its first three quarters estimate template frequencies and the rest fit the scoring rule. With at least 12 variable fit windows the Isolation Forest can learn splits. A score measures unusualness within a capture. An error-free volume burst also produced a flag in the regression suite, so always inspect the records.

**LogHub BGL 2k replay.** Downloaded the publisher sample and matched its stored SHA-256. The original dated split has 690 training, 275 validation and 415 test minutes. Only three validation minutes were positive. An alert tag other than a dash establishes the target and never enters the features. Feature fitting uses training data only. Threshold selection uses validation only. This reuses the previous chronological holdout for reproducibility, not a new blind test. No test labels were used to change thresholds or select another model.

| Method | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---:|---:|---:|---|
| Original volume forest | .098 | .103 | .100 | 339 / 37 / 35 / 4 |
| Sample-tuned template forest | .143 | .077 | .100 | 358 / 18 / 36 / 3 |
| Empirical tails | .250 | .077 | .118 | 367 / 9 / 36 / 3 |
| One-Class SVM | .204 | 1.000 | .339 | 224 / 152 / 0 / 39 |
| Logistic regression | 0.400 | 0.513 | 0.449 | 346 / 30 / 19 / 20 |
| Random forest | .083 | .051 | .063 | 354 / 22 / 37 / 2 |
| XGBoost | 0.188 | 0.077 | 0.109 | 363 / 13 / 36 / 3 |
| Transferred 3% forest policy | .115 | 1.000 | .207 | 77 / 299 / 0 / 39 |

The first replay using two Random Forest workers against the older validation lock produced zero positive predictions. Repeating validation and scoring with one worker matched the stored validation and test files, including the 2 true positives. Parallel floating-point accumulation near tied thresholds is a possible explanation. The precise cause is unconfirmed. Single-worker scoring removes one source of variability. The CPU XGBoost wheel was version 3.1.3. The replay output is in `evaluation/v3-validation.json` and `evaluation/v3-test.json`.

The larger 5,258-minute holdout is **historical**. Its template forest found 314/349 abnormal minutes with precision .739, recall .900 and F1 .811 versus .557 baseline F1. This release did not repeat the full archive run. The detector stays unchanged because sparse samples generalize poorly and the small validation set provides little support for retuning. See [the original protocol](ANOMALY-EVALUATION.md) for complete results and reproduction commands. Substitute `v3-validation.json` as the sample lock and use the existing `evaluation/full-validation.json` for transfer.

## Verification and boundaries

- Baseline passed 49 pytest cases, Vite build and Chromium smoke. Final run passed 89 pytest cases with one upstream TestClient deprecation warning. See `baseline.txt`, `pytest-results.txt`, `frontend-build.txt` and `browser-results.txt`.
- Production TypeScript and Vite build served by FastAPI on Linux. Chromium 143 exercised all eight pages at 360, 390, 768, 1024 and 1440 CSS pixels, including overflow and button-label checks. Browser workflows covered the tour, chart drilldown, error filters, pagination, import, seven samples, paste, saved reports, documents, settings, downloads and PDF rendering. Public mode passed health, analysis, refresh and no-database checks on a separate disposable server. See [overview](screenshots/overview.png), [investigation](screenshots/investigation.png), [Python](screenshots/python.png) and [mobile](screenshots/mobile.png).
- Provider tests used mocks only. Live Groq inference, Windows execution, Docker, hosted CI and Render deployment were not run. Chromium viewport emulation does not certify WCAG compliance or cover physical devices, Safari or Firefox.
- Redaction and prose validation are heuristics. They can miss secrets or unsupported claims and can reject valid responses. Use explicit service fields for ambiguous text. Close-to-limit captures may need splitting before AI reruns because serialized redacted JSON adds metadata. No cross-tenant authentication, persistent model training or autonomous remediation is included.

## Run and deploy

From the extracted root on Windows with Python 3.12 x64 installed, run `.\Start-TraceForge.cmd` and open [localhost](http://127.0.0.1:8000). No Node installation is required for the included build. Follow [README](../README.md) for manual commands and [the existing service guide](RENDER.md) for GitHub and Render. Replace the generated frontend/dist folder as a unit. Keep your local Git metadata, environment file and database. The Render build, start commands, health path, dependency pins and provider variable names remain compatible.

## Changed paths compared with the 2.2 ZIP

- Updated · `README.md`
- Updated · `backend/catalog.py`
- Updated · `backend/diagnosis.py`
- Updated · `backend/engine.py`
- Added · `backend/examples.py`
- Updated · `backend/ingest.py`
- Updated · `backend/knowledge.py`
- Updated · `backend/main.py`
- Updated · `backend/providers.py`
- Updated · `backend/store.py`
- Updated · `docs/INTERVIEW.md`
- Added · `docs/RELEASE-3.md`
- Updated · `docs/RENDER.md`
- Added · `docs/baseline.txt`
- Updated · `docs/browser-results.txt`
- Updated · `docs/frontend-build.txt`
- Updated · `docs/pytest-results.txt`
- Updated · `docs/screenshots/investigation.png`
- Updated · `docs/screenshots/mobile.png`
- Updated · `docs/screenshots/overview.png`
- Added · `docs/screenshots/python.png`
- Added · `evaluation/after.json`
- Added · `evaluation/before.json`
- Updated · `evaluation/compare.py`
- Added · `evaluation/regression.py`
- Added · `evaluation/v3-test.json`
- Added · `evaluation/v3-validation.json`
- Added · `frontend/dist/assets/index-28S132Dh.js`
- Removed · `frontend/dist/assets/index-90VXFveI.js`
- Removed · `frontend/dist/assets/index-Cn7QyZkN.css`
- Added · `frontend/dist/assets/index-pqqX4ApD.css`
- Updated · `frontend/dist/forge.svg`
- Updated · `frontend/dist/index.html`
- Added · `frontend/dist/signal.svg`
- Updated · `frontend/index.html`
- Updated · `frontend/package-lock.json`
- Updated · `frontend/package.json`
- Updated · `frontend/public/forge.svg`
- Added · `frontend/public/signal.svg`
- Updated · `frontend/src/chart.tsx`
- Added · `frontend/src/dashboard.tsx`
- Updated · `frontend/src/main.tsx`
- Updated · `frontend/src/pages.tsx`
- Updated · `frontend/src/style.css`
- Updated · `frontend/src/types.ts`
- Added · `frontend/src/workflow.tsx`
- Added · `samples/spike.log`
- Updated · `tests/browser_smoke.py`
- Updated · `tests/test_api.py`
- Updated · `tests/test_groq.py`
- Added · `tests/test_v3.py`
