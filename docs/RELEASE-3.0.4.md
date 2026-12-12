# TraceForge 3.0.4

Prepared in the existing `main` checkout at `1ac3f3f`. The public Render
service reported v3.0.3, Groq GPT-OSS 20B, and the demo access-code gate
during verification. This release is an unstaged local change.

## Confirmed failure and local reproduction

The supplied production request for `ERROR [api] HTTP 503` reached Groq and
returned content that passed TraceForge's JSON and finding-schema checks.
It was rejected at grounding. v3.0.3 logged only the stage. That line does
not identify the check that rejected the production response. The response
content was unavailable and was not needed for the local reproductions.

| Reproduced on v3.0.3 | Correction verified locally |
| --- | --- |
| The totals regex mistook “Event #1 records” and “HTTP 503 service unavailable” for counts. | An explicit event subject and an HTTP status phrase appearing in cited evidence are distinguished from counts. Numeric totals in the same finding still fail. |
| The inline source check treated a cited event's structured timestamp as an unknown source. It also used substring matching for colon-delimited values in event text. | Exact literals from cited evidence, including its timestamp at minute or second precision, are accepted as literals. An explicitly labelled source still needs a retrieved ID in the finding's references. |
| The technology check rejected “Python” for a cited `ModuleNotFoundError` even though the exception identifies the language. | The canonical exception in cited evidence supports that language name. Unrelated technology names and claims taken only from a RAG excerpt still fail. |

For the synthetic HTTP case the representative event is integer `1` with
source string `5:1`. For `ModuleNotFoundError: No module named 'pandas'`,
they are integer `1` and source string `1:1` in the public demo corpus.
A separate timed capture verifies an event whose real ID is `2` after an
earlier informational event is excluded. IDs are not renumbered. The
schema's arrays constrain event IDs and any available source IDs to the
same values sent in the provider request and checked locally. The prompt
distinguishes `#<id>` inline event citations from
`Source <document:chunk>` citations. The provider receives chunk IDs,
titles and excerpts. Source URLs and retrieval metadata stay with the
server-owned report that renders source links.

[Groq Structured Outputs](https://console.groq.com/docs/structured-outputs)

## Grounding diagnostics

The first failed check is logged as `stage=grounding reason=<code>`.
The reason is a predefined string. No provider content, uploaded content,
credentials, access codes, or actual rejected IDs appear in this log.

| Checks | Reason codes |
| --- | --- |
| Evidence or references outside the sent context | `unknown_evidence_id`, `unknown_source_id` |
| URL in a proposed finding or component | `unexpected_url` |
| Explanation missing a cited event, or prose citing another event | `missing_explanation_citation`, `uncited_inline_event_id` |
| An inline source missing from references, or an unknown colon-delimited literal | `uncited_inline_source_id` |
| Component outside cited event services, or required prose containing only whitespace | `unknown_component`, `blank_required_text` |
| Unsupported certainty, aggregate counts, concrete details, or named technologies | `unsupported_certainty`, `unsupported_total`, `unsupported_detail`, `unsupported_technology` |

Structured output, local strict schema checks, reference membership,
redaction, consent and access-code authorization still apply. An invalid
grounded response leaves the original local report. No corrective grounding
retry was added. The existing Groq JSON-generation recovery still allows
only one retry for exact HTTP 400 `json_validate_failed`, subject to the
same rate budget and consent. The claim checks enforce deterministic
constraints on generated prose and do not establish factual correctness.

## Verification

- The focused API, RAG, provider and grounding suite passed before the
  version bump. The full Windows Python suite in `.venv312` then passed
  **130 tests**, with one Starlette TestClient deprecation warning.
- Mocked transport tests accepted grounded HTTP 503 and Python findings,
  verified wire and report citation IDs, and retained the local result for
  invalid evidence, sources and unsupported claims. All listed grounding
  reasons and the existing JSON recovery are covered by automated tests.
- TypeScript, the Vite production build and Chromium smoke passed. The
  frontend changes affect version metadata and the version label.
- No securely configured local Groq API key was available. Genuine
  inference and the exact historical production grounding reason remain
  unverified.

## Secure live verification

1. Load `GROQ_API_KEY` from the environment's secret store in a local
   terminal. The [minimal strict probe](RELEASE-3.0.3.md#secure-live-verification)
   can confirm access to GPT-OSS 20B with synthetic data.
2. Start the v3.0.4 app locally. Select Groq and run both
   `ERROR [api] HTTP 503` and
   `ModuleNotFoundError: No module named 'pandas'` with explicit consent.
   Require **AI generated** with event evidence and source links that
   resolve to the capture and retrieved sources.
3. After an authorized deployment to the existing Render service, confirm
   that `/openapi.json` reports v3.0.4. Repeat both captures with consent
   and a valid demo code through the existing UI. If there is a fallback,
   capture only the sanitized `stage=grounding reason=...` log line.
