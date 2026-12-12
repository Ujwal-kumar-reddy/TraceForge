import json
import logging
import re
from typing import Literal
from pydantic import BaseModel, Field, ValidationError
from .catalog import match
from .knowledge import retrieve
from .ingest import redact
from .providers import PROVIDERS, ProviderFailure, request

log = logging.getLogger("traceforge.diagnosis")


class Finding(BaseModel):
    model_config = {"extra": "forbid", "strict": True}
    verification: list[str] = Field(min_length=1)
    missing: list[str] = Field(min_length=1)
    title: str
    category: str
    explanation: str
    root_cause: str
    evidence: list[int] = Field(min_length=1)
    alternatives: list[str]
    components: list[str]
    severity: Literal["info", "warning", "error", "critical"]
    reasoning: str
    steps: list[str] = Field(min_length=1)
    code: str | None
    prevention: list[str]
    references: list[str]
    limitations: str


def diagnose(
    report,
    docs,
    provider,
    model,
    consent,
    *,
    access_denied=False,
    progress=lambda stage: None,
):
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
    if groups:
        progress("Retrieving relevant knowledge")
    citations = (
        retrieve(" ".join([primary["message"][:900], category, title]), docs)
        if groups
        else []
    )
    progress("Generating investigation")
    severity = primary["level"].lower()
    severity = {"warn": "warning", "debug": "info", "trace": "info"}.get(
        severity, severity
    )
    snippet = None
    verify = "Repeat the affected operation and check that it succeeds without the original error."
    prevention = "Add a regression check for the confirmed failure mode."
    if category == "HTTP":
        verify = "Retry the same method and route with authorized test data. Check the expected status and response body."
        prevention = (
            "Test the route, authentication and failure responses in integration tests."
        )
    if category in {"Networking", "MongoDB", "PostgreSQL"}:
        verify = "Retry from the same runtime and compare latency and error counts against the failing window."
        prevention = "Monitor connection latency, timeouts and saturation separately."
    if category == "Java":
        verify = "Replay the failing input and a missing-value case. Check the result and absence of the null exception."
        prevention = "Test missing inputs at the component boundary."
    if category == "Node.js":
        verify = "Start the same entry point from a clean install and verify module resolution."
    if category == "Python":
        prevention = "Test imports in a clean environment built from the project's locked dependencies."
        module = re.search(
            r"\bNo module named\s+['\"]?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\b",
            primary["message"],
            re.I | re.ASCII,
        )
        if module:
            name = module[1]
            top = name.split(".")[0]
            step = f"Check whether {name} belongs to this project. Verify the active interpreter and trusted distribution name in your dependency manifest before installing anything. Import and distribution names can differ."
            snippet = 'python -c "import sys; print(sys.executable)"'
            distributions = {
                "sklearn": "scikit-learn",
                "PIL": "Pillow",
                "yaml": "PyYAML",
                "cv2": "opencv-python",
            }
            if top in distributions or top in {
                "pandas",
                "numpy",
                "requests",
                "flask",
                "scipy",
                "fastapi",
                "matplotlib",
                "torch",
                "django",
            }:
                dist = distributions.get(top, top)
                snippet += f"\npython -m pip show {dist}"
                if "." not in name:
                    snippet += f"\npython -m pip install {dist}"
            verify = f"""In the same trusted environment run python -c "import {name}" and repeat the failing operation."""
    if (
        category == "Python"
        and "from sklearn.cross_validation import train_test_split"
        in primary["message"]
    ):
        snippet = "from sklearn.model_selection import train_test_split"
        verify = "Run the new import in the active interpreter and repeat the training script."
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
        verification=[verify],
        missing=[
            "Surrounding request context and a reproducible failure are needed to confirm a cause."
        ],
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
        prevention=[prevention] if groups else [],
        references=[c["id"] for c in citations],
        limitations="The primary finding covers one signature. Other clusters may have independent causes.",
    )
    submitted = []
    response_received = False
    origin = "Local ML + rules"
    reason = "External analysis disabled for this run."
    status = "local" if provider == "local" else "consent_required"
    if status == "consent_required":
        reason = "AI consent was not given for this provider. Local findings shown."
    if access_denied:
        log.warning(
            "Analysis denied provider=%s stage=authorization reason=access_code", provider
        )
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
                        "timestamp": r["timestamp"],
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
                    "affected_services": len(report["affected"]),
                    "total_groups": len(groups),
                    "representative_count": len(rows),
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
            submitted = selected
            raw = request(provider, model, payload)
            response_received = True
            result = Finding.model_validate(redact_output(json.loads(raw)))
            if not set(result.evidence) <= set(selected) or not set(
                result.references
            ) <= {c["id"] for c in citations}:
                raise ValueError("Unknown evidence reference.")
            if re.search(r"https?://", result.model_dump_json(), re.I):
                raise ValueError("Unexpected URL.")
            validate_claims(result, payload["events"])
            status = "generated"
            f, origin, reason = (
                result,
                provider + " / " + model,
                "Validated provider response.",
            )
        except ProviderFailure as exc:
            if not exc.attempted:
                submitted = []
            response_received = exc.response_received
            status = exc.status
            reason = str(exc) + " Local findings shown."
        except (json.JSONDecodeError, RecursionError):
            log.warning("Provider response failed provider=%s stage=json", provider)
            status = "invalid_response"
            reason = "The provider returned invalid JSON. Local findings shown."
        except ValidationError:
            log.warning("Provider response failed provider=%s stage=schema", provider)
            status = "invalid_response"
            reason = "The provider response failed finding schema validation. Local findings shown."
        except ValueError:
            log.warning("Provider response failed provider=%s stage=grounding", provider)
            status = "invalid_response"
            reason = "The provider response failed evidence validation. Local findings shown."
    return dict(
        finding=f.model_dump(),
        sources=citations,
        origin=origin,
        reason=reason,
        representatives=selected,
        ai={
            "consent": consent,
            "attempted_ids": submitted,
            "response_received": response_received,
            "provider": provider,
            "model": model or None,
            "status": status,
        },
    )


def redact_output(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [redact_output(item) for item in value]
    if isinstance(value, dict):
        return {key: redact_output(item) for key, item in value.items()}
    return value


# Keep observed facts server-owned. Reject common unsupported specifics even
# inside speculation. Free-form prose still requires human review.
SPECIFIC = re.compile(
    r"\b(?:E[A-Z_]{4,}|[45]\d\d|[A-Z]+\d{3,}|[\w.]+(?:Error|Exception)|[\w.-]+-service)\b|(?:[A-Z]:\\|/)[\w.\\/-]+|\b(?:\d{1,3}\.){3}\d{1,3}\b",
    0,
)
TECH = re.compile(
    r"\b(?:payment gateway|gateway|postgres(?:ql)?|mysql|redis|mongodb|sqlite|oracle|kubernetes|docker|nginx|aws|azure|react|django|flask|spring|java|python|node\.js|kafka|rabbitmq|[\w.-]+-service)\b",
    re.I,
)


def validate_claims(f, events):
    cited = [r for r in events if r["id"] in f.evidence]
    if not any(re.search(rf"#{i}\b", f.explanation) for i in f.evidence):
        raise ValueError("Uncited explanation")
    services = {r["service"] for r in cited}
    if not set(f.components) <= services:
        raise ValueError("Unknown component")
    context = " ".join(
        r["service"] + " " + r["level"] + " " + r["message"] for r in cited
    ).lower()
    prose = " ".join(
        [
            f.title,
            f.category,
            f.explanation,
            f.root_cause,
            *f.alternatives,
            f.reasoning,
            *f.steps,
            *f.verification,
            *f.prevention,
            *f.missing,
            f.limitations,
            f.code or "",
        ]
    )
    if not all(
        t.strip()
        for t in (
            f.title,
            f.category,
            f.explanation,
            f.root_cause,
            *f.steps,
            *f.verification,
            *f.missing,
        )
    ):
        raise ValueError("Empty finding")
    if re.search(
        r"\b(?:confirmed cause|definitely|guaranteed|certainly|root cause is|confirmed that)\b|\b\d+\s+(?:total |affected |error )?(?:events?|services?|groups?|errors?|logs?|records?)\b",
        prose,
        re.I,
    ):
        raise ValueError("Unsupported certainty or totals")
    for ref in re.findall(r"(?:#|event\s+)(\d+)", prose, re.I):
        if int(ref) not in f.evidence:
            raise ValueError("Unknown inline reference")
    for ref in re.findall(r"\b\d+:\d+\b", prose):
        if ref not in f.references and ref not in context:
            raise ValueError("Unknown source")
    for token in SPECIFIC.findall(prose) + TECH.findall(prose):
        if not re.search(r"(?<!\w)" + re.escape(token.lower()) + r"(?!\w)", context):
            raise ValueError("Unsupported detail")
