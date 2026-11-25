from pathlib import Path
import pytest
from backend.engine import analyze
from backend.ingest import parse, redact
from backend.knowledge import retrieve, SEEDS

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("MongoServerSelectionError connect ECONNREFUSED 127.0.0.1:27017", "MongoDB"),
        ("psycopg connection timeout", "PostgreSQL"),
        ("java.lang.NullPointerException", "Java"),
        ("ModuleNotFoundError: No module named requests", "Python"),
        ("TypeError: Cannot read properties of undefined", "Runtime"),
        ("Too many re-renders", "React"),
        ("Docker container exited with code 1", "Docker"),
        ("OOMKilled", "Operating system"),
        ("getaddrinfo ENOTFOUND cache", "Networking"),
        ("PostgreSQL deadlock detected", "PostgreSQL"),
        ("Authentication failed", "Authentication"),
        *[(f"HTTP/1.1 {i}", "HTTP") for i in (401, 403, 404, 429, 500, 503)],
    ],
)
def test_classification(message, category):
    r = analyze(message)
    assert r["errors"] == 1 and r["logs"][0]["category"] == category
    assert r["anomalies"] == 0 and r["missing_time"] == 1


def test_old_sample():
    r = analyze((ROOT / "sample.log").read_text())
    assert (r["total"], r["errors"], len(r["timeline"])) == (219, 69, 30)
    assert sum(g["count"] for g in r["groups"]) == 69
    assert (
        r["anomalies"] > 0
        and r["hypotheses"]
        and any(b["spike"] for b in r["timeline"])
    )


def test_time_stack_and_noise():
    rows, bad = parse(
        '{"timestamp":"2026-01-01T10:00:00+05:30","level":"warning","message":"slow"}\n{bad'
    )
    assert (
        rows[0]["timestamp"] == "2026-01-01T04:30:00"
        and rows[0]["level"] == "WARN"
        and bad == 1
    )
    r = analyze((ROOT / "samples/python.txt").read_text())
    assert r["total"] == 1 and r["logs"][0]["category"] == "Python"
    assert r["logs"][0]["cluster"].startswith("S")
    r = analyze("INFO [api] job completed\nDEBUG [api] heartbeat")
    assert not r["groups"] and not r["errors"]


def test_files_large_and_simultaneous():
    r = analyze((ROOT / "samples/mixed.json").read_text(), "json")
    assert len(r["groups"]) == 2 and r["hypotheses"][0]["seconds"] == 4
    assert analyze((ROOT / "samples/requests.csv").read_text(), "csv")["warnings"] == 1
    r = analyze("\n".join(f"ERROR [api] timeout request {i}" for i in range(5000)))
    assert (
        len(r["logs"]) == 5000
        and r["groups"][0]["count"] == 5000
        and r["duplicates"] == 4999
    )
    with pytest.raises(OverflowError):
        analyze("ok\n" * 5001)


@pytest.mark.parametrize(
    ("s", "fmt"),
    [
        ("", "text"),
        ("[]", "json"),
        ("[x", "json"),
        ("messagex\na", "csv"),
        ("\x00", "text"),
    ],
)
def test_invalid(s, fmt):
    with pytest.raises(ValueError):
        analyze(s, fmt)


def test_redaction_and_retrieval():
    s = redact(
        "password=hunter2 Authorization: Bearer abc123 mongodb://bob:secret@host"
    )
    assert all(v not in s for v in ["hunter2", "abc123", "bob:secret"])
    assert "second-secret" not in redact("Cookie: session=first; other=second-secret")
    docs = [dict(id=i, title=t, url=u, body=b) for i, (t, u, b) in enumerate(SEEDS)]
    assert (
        "MongoDB"
        in retrieve("MongoDB driver connection ECONNREFUSED 27017", docs)[0]["title"]
    )
    assert retrieve("xyzzy", []) == []
    custom = [
        dict(
            id=100,
            title="Queue",
            url=None,
            body=("buffer " * 130) + " klondike queue saturation",
        )
    ]
    assert retrieve("klondike queue saturation", custom)[0]["id"] == "100:2"
