import json
import re
from typing import Literal
import httpx
from pydantic import BaseModel, Field
from .catalog import match
from .knowledge import retrieve
from .ingest import redact


class Finding(BaseModel):
    title: str
    category: str
    explanation: str
    root_cause: str
    evidence: list[int] = Field(min_length=1)
    alternatives: list[str]
    components: list[str]
    severity: Literal["info", "warning", "error", "critical"]
    reasoning: str
    steps: list[str]
    code: str | None
    prevention: list[str]
    references: list[str]
    limitations: str


from .providers import PROVIDERS, ProviderFailure, request


def diagnose(report, docs, provider, model, consent, *, access_denied=False):
    groups = report["groups"]
    selected = [g["evidence"][0] for g in groups[:8]]
    if not selected:
        first = next(
            (r for r in report["logs"] if r["level"] == "WARN"), report["logs"][0]
        )
        selected = [first["id"]]
    by_id = {r["id"]: r for r in report["logs"]}
    rows = [by_id[i] for i in selected]
    primary = rows[0]
    sig = match(primary["service"] + " " + primary["message"]) if groups else None
    category, title, cause, step, alt = sig or (
        "Unclassified",
        "Unclassified failure",
        "The cause is unresolved from this evidence.",
        "Inspect the first application frame and upstream events.",
        "Several independent failures may share a time window.",
    )
    if not groups:
        category, title, cause, step, alt = (
            "Activity",
            "Warnings observed" if report["warnings"] else "No error events detected",
            "No root cause established.",
            "Check surrounding logs if a symptom persists.",
            "The collected window may omit the failing request.",
        )
    citations = (
        retrieve(" ".join([primary["message"][:900], category, title]), docs)
        if groups
        else []
    )
    severity = primary["level"].lower()
    severity = {"warn": "warning", "debug": "info", "trace": "info"}.get(
        severity, severity
    )
    snippet = None
    if category == "Python":
        snippet = 'import importlib.util\nimport sys\n\nprint(sys.executable)\nprint(importlib.util.find_spec("PACKAGE_NAME"))'
    if (
        category == "Python"
        and "from sklearn.cross_validation import train_test_split"
        in primary["message"]
    ):
        snippet = "from sklearn.model_selection import train_test_split"
        step = "Replace the obsolete train_test_split import and rerun the same interpreter."
    if category == "Java" and "NullPointerException" in primary["message"]:
        snippet = '// Example at a required input boundary; adapt the name and type.\nObjects.requireNonNull(input, "input is required");'
    observation = f"Event #{primary['id']} ({primary['service']})"
    if sig:
        explanation = f"{observation} matches the {title.lower()} signature. {cause}"
    else:
        explanation = f"{observation} has {primary['level']} severity. No more specific error signature matched."
    if category == "MongoDB" and "ECONNREFUSED" in primary["message"]:
        explanation = f"{observation} records a refused TCP connection during MongoDB server selection. The driver could not reach a listening endpoint at that address."
        cause = "The MongoDB listener may be stopped or the application may be using the wrong host or port."
        if "127.0.0.1" in primary["message"] or "localhost" in primary["message"]:
            step = "Check where the application runs. If it is in a separate container, loopback points to that container. Confirm the database service hostname and port from the application environment."
    if snippet == "from sklearn.model_selection import train_test_split":
        cause = "The stack frame imports train_test_split from the obsolete sklearn.cross_validation namespace."
    f = Finding(
        title=title,
        category=category,
        explanation=explanation,
        root_cause=cause,
        evidence=[primary["id"]],
        alternatives=[alt],
        components=[primary["service"]],
        severity=severity,
        reasoning="Based on the primary event level. User impact is unknown.",
        steps=[
            step,
            "Repeat the failing operation and compare the resulting evidence.",
        ],
        code=snippet,
        prevention=["Add a regression check for the confirmed failure mode."]
        if groups
        else [],
        references=[c["id"] for c in citations],
        limitations="The primary finding covers one signature. Other clusters may have independent causes.",
    )
    origin = "Local ML + rules"
    reason = "External analysis disabled for this run."
    status = "local" if provider == "local" else "consent_required"
    if status == "consent_required":
        reason = "AI consent was not given for this provider. Local findings shown."
    if access_denied:
        status = "access_denied"
        reason = (
            "The public demo requires a valid AI access code. Local findings shown."
        )
    elif provider in PROVIDERS and consent:
        try:
            payload = {
                "events": [
                    {
                        "id": r["id"],
                        "service": r["service"],
                        "message": r["message"][:1600],
                        "level": r["level"],
                        "cluster": r["cluster"],
                        "anomalous_minute": r["anomaly"],
                    }
                    for r in rows
                ],
                "documents": citations,
                "ml_findings": {
                    "total_events": report["total"],
                    "error_events": report["errors"],
                    "anomalous_minutes": report["anomalies"],
                    "anomaly_method": report["anomaly_status"],
                    "clusters": [
                        {
                            "id": g["id"],
                            "count": g["count"],
                            "evidence_id": g["evidence"][0],
                        }
                        for g in groups[:8]
                    ],
                },
                "schema": Finding.model_json_schema(),
            }
            result = Finding.model_validate_json(
                redact_output(request(provider, model, payload))
            )
            if not set(result.evidence) <= set(selected) or not set(
                result.references
            ) <= {c["id"] for c in citations}:
                raise ValueError("Unknown evidence reference.")
            if re.search(r"https?://", result.model_dump_json(), re.I):
                raise ValueError("Unexpected URL.")
            status = "generated"
            f, origin, reason = (
                result,
                provider + " / " + model,
                "Validated provider response.",
            )
        except ProviderFailure as exc:
            status = exc.status
            reason = str(exc) + " Local findings shown."
        except (ValueError, KeyError, IndexError, TypeError, httpx.HTTPError):
            status = "invalid_response"
            reason = "The provider response failed validation. Local findings shown."
    return dict(
        finding=f.model_dump(),
        sources=citations,
        origin=origin,
        reason=reason,
        ai={"provider": provider, "model": model or None, "status": status},
    )


def redact_output(raw):
    def clean(value):
        if isinstance(value, str):
            return redact(value)
        if isinstance(value, list):
            return [clean(v) for v in value]
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        return value

    return json.dumps(clean(json.loads(raw)))
