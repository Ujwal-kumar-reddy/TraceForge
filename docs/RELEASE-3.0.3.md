# TraceForge 3.0.3

Prepared in the existing `main` checkout at `05a0a36`. The public Render
service still served v3.0.2 during verification. Changes are unstaged.

## Confirmed failure

The supplied production diagnostic for `ERROR [api] HTTP 503` was
`status=400 format=json_schema category=generation_validation code=json_validate_failed`.
Groq classified the failure as validation of generated JSON. TraceForge
v3.0.2 handled the code through its generic request-rejection path and
immediately returned local findings.

The same synthetic capture produced one representative event, one retrieved
chunk, ML counts and a closed schema with 16 required fields when the request
was captured offline. The schema has typed arrays, a severity enum and a
required nullable code field. The request had a 4,096-token completion cap,
provider-default reasoning, and no tools or provider streaming. The system
prompt asked for one JSON object, supplied evidence and source IDs, and
tentative causal claims. Groq lists GPT-OSS 20B as supporting strict JSON
Schema and JSON-object mode. The historical diagnostic supplies no finish
reason, token usage or invalid field, so the contribution of reasoning,
truncation and schema complexity remains unverified.

A local test reproduced a separate prompt/validator interaction. The totals
guard interpreted “Event #1 records” as a numeric count. The recovery prompt
asks for citation punctuation such as `Event #<id>: <observation>`. The
grounding validator is unchanged.

[GPT-OSS 20B model card](https://console.groq.com/docs/model/openai/gpt-oss-20b) ·
[Structured Outputs and JSON Object Mode](https://console.groq.com/docs/structured-outputs) ·
[Groq reasoning](https://console.groq.com/docs/reasoning)

## Recovery and safety

The initial strict request retains the v3.0.2 schema, prompt, model,
reasoning configuration and token cap. Only an exact HTTP 400
`json_validate_failed` on that strict request can trigger one retry in
JSON-object mode. The retry sends the same redacted event excerpts,
ML findings and retrieved chunks to the same endpoint and model, with the
full local finding schema in the prompt. The access code stays on the server.
A request-format rejection or an error on an initial JSON-object request does
not trigger this recovery.

The per-run consent notice discloses the possible second transmission.
The retry consumes the existing provider rate budget and uses the existing
per-call timeout. The result still passes output redaction, full schema
validation, required nonempty lists, evidence/source membership checks and
the existing grounding checks. A failed recovery leaves the local report.
The AI investigation panel distinguishes Groq generation validation from a
request rejection. Diagnostics log fixed labels that exclude provider
bodies, failed generations, uploaded data, API keys and access codes.

## Verification

- Windows Python 3.12 in the existing `.venv312`: **115 passed**, with one
  Starlette TestClient deprecation warning.
- Mock HTTP tests reproduced the exact error and exercised recovery, the
  one-retry bound, unchanged provider data scope, the original rate budget,
  and rejection of malformed, incomplete, schema-invalid and ungrounded
  output. They checked private-data exclusions in logs and reports.
- TypeScript checks, the Vite production build and Chromium browser smoke
  passed. Browser checks used local servers and fixture credentials.
- A secure Groq API key was unavailable locally. Neither probe nor full
  inference was executed against Groq. Production recovery is unverified.

## Secure live verification

Load `GROQ_API_KEY` from the environment’s secret store. Run the Python
below from the checkout using the existing `.venv312`. It submits only
synthetic data and prints statuses. It checks a minimal strict request
first, then the full finding pipeline for the production reproduction.

```python
import json
import logging
import os

from backend import diagnosis, main, providers

logging.basicConfig(level=logging.WARNING, format="%(message)s")
if not providers.has_key("groq"):
    raise SystemExit("No configured Groq API key.")

model = "openai/gpt-oss-20b"
schema = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}},
    "required": ["ok"],
    "additionalProperties": False,
}
url, headers, body = providers.groq_request(
    model, os.environ["GROQ_API_KEY"].strip(), {"schema": schema}
)
body["messages"] = [{"role": "user", "content": 'Return the JSON object {"ok": true}.'}]
try:
    raw = providers.send_completion("groq", url, headers, body, providers.chat_content)
except providers.ProviderFailure as exc:
    raise SystemExit("Minimal strict probe: " + exc.status) from None
result = json.loads(raw)
if not isinstance(result, dict) or set(result) != {"ok"} or result["ok"] is not True:
    raise SystemExit("Minimal strict probe did not return the expected object.")
print("Minimal strict probe: passed")

report = diagnosis.diagnose(
    main.analyze("ERROR [api] HTTP 503"), main.DEMO_DOCUMENTS, "groq", model, True
)
print("Full incident analysis:", report["ai"]["status"])
if report["ai"]["status"] != "generated":
    raise SystemExit(1)
```

After an authorized deployment to the existing Render service, confirm
`/openapi.json` reports `3.0.3`. Paste `ERROR [api] HTTP 503` into the
existing UI, grant Groq consent and enter the access code. Verify
**AI generated** and check the event and source links against the report.
If strict generation fails first, Render should log the initial
`json_validate_failed` followed by one `stage=recovery format=json_object`
line. If recovery fails, verify **Local ML + rules** and inspect only the
sanitized diagnostic.
