# TraceForge 3.0.1

Prepared in the existing `main` checkout based on `764b107`. The existing
[Render service](https://traceforge-l3c6.onrender.com) still serves v3.0.
The deployment configuration is unchanged.

## Access-code failure

A synthetic 955-character value sent to production reproduced HTTP 422 and
the exact `body.ai_access_code` length error. The request failed validation
before authorization, analysis, or any Groq call. Both Analyze capture and
Re-run with AI used a shared password input that accepted arbitrary lengths.
With consent active, the UI copied that field's value into `ai_access_code`
and serialized the request verbatim. The rerun serializes report events into
`logs`. The app stores no access code or consent in browser storage. The
source of the original 955 characters could not be established.

Both buttons now block oversized input with an inline error. The request
includes the code only when AI consent is active and the deployment requires
a code. Revoking consent clears the field. Each run clears consent and the
code. The server retains its 256-character limit, constant-time comparison,
public-demo gate and local fallback. Invalid direct API requests receive a
short field-specific 422 message without submitted contents.

## Groq response failure

The v3.0 adapter requested JSON syntax through `json_object` mode. It placed
the finding schema in the prompt, so Groq could return valid JSON that failed
TraceForge's required fields, strict types, or other schema constraints. The
old response handler reported JSON parsing, schema and evidence failures
through the same generic error. The exact invalid production completion and
the specific check that rejected it could not be verified.

GPT-OSS 20B and 120B now receive the strict finding schema in the provider
request. Other Groq model overrides keep JSON-object mode and prompt schema.
The adapter reads the final assistant content and rejects incomplete or
unreadable replies. The server still redacts text and validates the full
finding schema, evidence IDs, retrieved source IDs, citations and claims
before displaying a provider finding. Invalid replies retain the local report.
[Groq Structured Outputs](https://console.groq.com/docs/structured-outputs)
and [Groq reasoning](https://console.groq.com/docs/reasoning) document these
model capabilities.

Diagnostics report the provider and failure stage, plus an HTTP status when
available. Authorization, transport, rate limit, HTTP, envelope, finding JSON,
schema and grounding failures can be distinguished without logging keys,
codes, upstream bodies, model content or log excerpts. The UI marks an
upstream response as received even when the report falls back to local
findings.

## Verification

| Check | Result |
| --- | --- |
| Production v3.0 read-only checks | Render settings showed Groq, GPT-OSS 20B, access-code gating and disabled retention. The synthetic 955-character submission reproduced the pre-fix 422 without reaching Groq. |
| Python suite on Windows | 97 passed using the existing `.venv312` (Python 3.12.10). The suite emitted one Starlette TestClient deprecation warning. |
| Provider coverage | Mock HTTP transport verified strict-schema request construction, accepted grounded output, local fallback, safe diagnostics and failure categories. Existing tests still reject invented evidence and source IDs, unsupported details and other ungrounded claims. |
| TypeScript and production build | `npm run build` passed `tsc --noEmit` and rebuilt the tracked Vite output. |
| Browser smoke | Chromium 158.0.4370.61 passed desktop and five viewport widths, local workflow, and the public Groq-gated workflow. The browser tested 955-character values in both flows, fresh consent and access-code state, exact request field mapping, wrong-code denial, session isolation and no SQLite writes. The public smoke used a fixture key and made no external inference call. |
| Genuine Groq inference | Unverified. No configured Groq API key was available in the local environment or project dotenv. A credentialed inference run is still needed to verify the production model accepts the exact schema and returns grounded output for the original capture. |

Changes are in the local working tree. No commit, tag, push or deploy was performed.
