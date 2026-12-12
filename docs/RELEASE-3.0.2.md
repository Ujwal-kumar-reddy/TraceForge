# TraceForge 3.0.2

Prepared in the existing `main` checkout at `7e14b57`. The public Render
service served v3.0.1 during the verification. No commit, tag, push or
deployment was performed.

## Rejection and request audit

In v3.0.1, the displayed provider rejection could correspond to upstream
HTTP 400, 404 or 422. The adapter discarded the provider error code and
validation information. The exact production status and rejection reason
are unavailable from the reported UI result.

The previous GPT-OSS request sent the raw Pydantic `Finding` schema to Groq
in strict Structured Outputs mode. Groq documents a JSON Schema subset.
The generated `title` annotations and the `minItems: 1` constraint on
`verification`, `missing`, `evidence` and `steps` are outside the shape in its
strict-mode guide. Their contribution to the reported production rejection
is unverified. The previous request also specified `reasoning_effort: low`.
Groq documents that value as supported for GPT-OSS. The revised request uses
the provider default to match the documented structured-output example and
keeps the documented `max_completion_tokens` budget.

| Finding schema element | Groq request in 3.0.2 |
| --- | --- |
| Root object | All 16 properties are required, with `additionalProperties: false`. There are no nested object properties, object-valued array items, definitions or references. |
| Text | `title`, `category`, `explanation`, `root_cause`, `reasoning`, `limitations` are strings. The finding's `title` field remains required. |
| Text arrays | `verification`, `missing`, `alternatives`, `components`, `steps`, `prevention`, `references` have string items. |
| Evidence | `evidence` is an array of integer IDs. |
| Severity | A string enum with `info`, `warning`, `error` and `critical`. |
| Code | A required field with the documented string-or-null type syntax. |

GPT-OSS 20B and 120B still use `json_schema` with `strict: true`,
without provider streaming or tools. TraceForge requests nonempty lists in
the prompt and still enforces all four minimum lengths in the authoritative
local schema. Redaction, source and evidence membership checks, grounding,
consent, access-code authorization, rate limits and local fallback still
apply. Other model overrides retain their existing JSON-object mode.

[Groq Structured Outputs](https://console.groq.com/docs/structured-outputs) ·
[GPT-OSS 20B model card](https://console.groq.com/docs/model/openai/gpt-oss-20b) ·
[Groq API reference](https://console.groq.com/docs/api-reference)

## Diagnostics

The server log includes the upstream HTTP status, request format,
allowlisted error category and code, and any recognized request field or
schema keyword. It can distinguish schema rejection from a provider code
such as `json_validate_failed`, which indicates provider-side generation
validation. Provider messages, failed generations, credentials, access
codes, and request or response payloads are excluded.

## Verification

- Windows Python 3.12 in the existing `.venv312` passed all 105 tests.
  Starlette emitted one TestClient deprecation warning.
- Mock HTTP transport tests checked the complete wire schema, the four
  unchanged local minimum lengths, and sanitized diagnostics for upstream
  HTTP 400 responses. The mocks do not establish the historical production
  rejection or live Groq compatibility.
- `npm run build` passed TypeScript checking and rebuilt the versioned
  frontend bundle. Browser smoke covered the local investigation workflow
  and the gated public demo using fixture credentials.
- Neither a minimal genuine Groq request nor full genuine inference was run.
  The app could not load a securely configured local Groq API key.

## Production verification

1. In an environment with `GROQ_API_KEY` supplied by its secret store, test
   one minimal strict structured-output request against GPT-OSS 20B using
   the [official example](https://console.groq.com/docs/structured-outputs).
   Use synthetic input and confirm HTTP 200 plus a schema-valid result.
2. After an authorized deployment to the existing service, confirm
   `/openapi.json` shows v3.0.2 and `/api/settings` reports Groq,
   GPT-OSS 20B, the public-demo gate and disabled retention.
3. Paste a synthetic error such as `ERROR [api] HTTP 503`. Run local
   analysis, then choose **Re-run with AI**. Grant consent and enter the code
   in the UI. Success requires **AI generated**, a response received, and
   evidence links that point to events actually present in the capture.
   If sources are cited, verify that they refer to retrieved sources.
4. If the run falls back, copy only the sanitized `stage=http` log line
   from Render, including `status`, `format`, `category`, `code`, `field`
   and `schema_keyword`. A provider-side generation validation code
   indicates a different failure from rejection of the request schema.
