# Explaining TraceForge in an interview

## A 60-second introduction

“TraceForge helps me investigate a noisy application log. I can paste a stack trace or import a file. The system assigns stable event IDs, redacts common secrets, groups repeated errors, and flags unusual time windows. I can open a failure and see the exact events and reference material behind a proposed diagnosis. Everything runs locally by default. If I enable an external model, it receives selected evidence and retrieved documentation and returns a structured finding. I also measured the volume detector on a chronological public-data holdout and documented where it fails.”

## Five-minute demonstration

1. Open **Overview**. Point to the sample label and distinguish *events*, *error events*, *density clusters* and *anomalous minutes*. Hover over the flat baseline and then the three-minute burst. Click the database timeout signature to inspect its matching events.
2. Import **samples/mixed.json**. The capture has four events across three services, including a MongoDB refusal and an HTTP 503 four seconds later. Show why the loopback address is worth checking if the client runs in a container. The trace does not prove that the database caused the gateway response.
3. Open the MongoDB reference excerpt and its source. Export a text investigation, then reopen it from Investigations if you enabled local history before import. The report stores the original retrieved chunks so that later knowledge-base changes do not rewrite the evidence.
4. Analyze **samples/import-failure.txt**. The failing code imports train_test_split from an obsolete namespace. The source-supported correction is specific because the input includes the import statement.
5. For a privacy demonstration, choose a cloud provider, leave consent clear, and run an analysis. The result records local provenance. With a valid key, the consented path uses the provider. Without one, the fallback remains labelled. Turning off retention keeps the next report out of history.

## Questions worth preparing

**Is the model trained?** The anomaly detector learns its reference from early capture windows. The TF-IDF vocabulary for clustering is fit on error templates from the current capture. DBSCAN discovers clusters without labels. The offline experiment separately fits its forest on earlier minutes and evaluates later minutes. Error categories and the default explanations come from authored diagnostic rules. Groq, OpenAI and Gemini provide optional external inference; this project does not train a foundation model.

**Why both ML and a language model?** Counts, event IDs and density clusters are reproducible observations. A language model can connect supplied symptoms and documentation into readable troubleshooting steps. Each finding records its origin and referenced evidence so an engineer can inspect it.

**What is retrieval doing?** The application chunks notes into overlapping segments, constructs TF-IDF vectors, projects the failure into the document vector space, and ranks chunks by cosine similarity with topic and minimum-overlap gates. The provider sees the selected chunks. Source URLs are taken from trusted built-in metadata. Uploaded runbooks use local IDs. A short note about a rare internal component can be added and immediately retrieved.

**Why DBSCAN?** The number of error families is unknown. DBSCAN supports density-based groups and isolated noise. Exact repeated templates are collapsed with sample weights. A singleton remains visible, which matters when a rare crash is the incident. Unrelated failures with similar wording can still merge.

**Why can the anomaly detector miss an incident?** Reference data may start during the incident, and a new service deployment can make novel templates normal. The larger BGL holdout improved from F1 0.557 to 0.811, while the sparse 2k holdout remained difficult. Both are from the same machine. See the experiment report for exact confusion matrices and why XGBoost remains an offline comparison.

**How did you prevent evaluation leakage?** Entire minutes are disjoint by chronological cutoff. The ground-truth alert token supplies only the target. The forest and decision threshold use training minutes. The UI builds its own early reference before scoring later windows. A deployment study should also hold out environments, check repeated patterns across services, and keep threshold tuning separate from a final test period.

**How do you handle trust?** Provider endpoints and keys are server-side. Logs and notes are untrusted prompt data; the provider has no tools. Schema and ID checks reject invented references. React renders text and code as inert content. Local privacy still depends on redaction quality and the operator's decision about sharing.

**How does persistence behave?** A report and its evidence are committed in one SQLite transaction. Lightweight list queries use summary columns. The full snapshot supports later exports. SQLite fits the single-user installation. At larger scale use a job queue, PostgreSQL indexed event tables and a persistent vector index.

**What would you improve first?** Build an independently labelled incident corpus with service-aware baselines and semantic message features. Evaluate anomaly, retrieval and diagnosis quality separately. For retrieval, measure recall@k against human-selected sources. For diagnosis, have engineers grade factual support and usefulness against known incident resolutions. Add live-provider integration tests under an explicit test budget.

## Resume bullets

- Built a local-first debugging platform using React, TypeScript, FastAPI and SQLite, supporting multiline stack traces, structured log imports, searchable investigations and downloadable evidence reports.
- Implemented Isolation Forest minute-level anomaly detection, frequency-weighted TF-IDF/DBSCAN error clustering, robust spike detection and cross-service temporal correlation. Evaluated the detector on a chronological LogHub BGL holdout.
- Developed an offline document retrieval pipeline with overlapping chunks and cosine search, plus consent-gated Groq, OpenAI and Gemini adapters, schema-validated findings, citation checks and a deterministic fallback.
- Tested parsing, persistence, retrieval, API limits and provider contracts with pytest and exercised the upload-to-export workflow in desktop and mobile Chromium viewports.
