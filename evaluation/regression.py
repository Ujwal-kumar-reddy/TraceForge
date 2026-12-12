"""Small, manually labelled diagnostic fixtures, independent of the BGL benchmark."""

import json
from backend.engine import analyze
from backend.knowledge import SEEDS
from backend.diagnosis import diagnose
from sklearn.metrics import adjusted_rand_score

CASES = [
    ("ModuleNotFoundError: No module named 'pandas'", ["Python import exceptions"]),
    ("ERROR database Connection timeout", ["Socket timeouts"]),
    (
        "ERROR [api] MongoServerSelectionError: connect ECONNREFUSED 127.0.0.1:27017",
        ["MongoDB driver connections", "Node.js system errors"],
    ),
    ("java.lang.NullPointerException", ["Java null references"]),
    ("ERROR HTTP 503 Service Unavailable", ["HTTP response status codes"]),
    ("Invalid hook call", ["React hook call rules"]),
    ("ERROR PostgreSQL deadlock detected", ["PostgreSQL locking"]),
    ("Error: Cannot find module 'express'", ["Node.js modules"]),
    ("ERROR authentication failed", ["HTTP authentication"]),
    ("ERROR Docker container exited with code 1", ["Docker process exit"]),
    ("TypeError: Cannot read properties of undefined", ["JavaScript type errors"]),
    (
        "ERROR PostgreSQL connection timeout",
        ["PostgreSQL connection parameters", "Socket timeouts"],
    ),
    ("ERROR [worker] unexplained problem", []),
]


def run():
    docs = [dict(id=i, title=t, url=u, body=b) for i, (t, u, b) in enumerate(SEEDS, 1)]
    results = []
    correct = returned = expected = 0
    for raw, targets in CASES:
        r = analyze(raw)
        titles = [c["title"] for c in diagnose(r, docs, "local", "", False)["sources"]]
        results.append(dict(input=raw, expected=targets, returned=titles))
        correct += len(set(titles) & set(targets))
        returned += len(titles)
        expected += len(targets)
    messages = [
        "HTTP 503 request_id=abcdefgus",
        "HTTP 503 request_id=xyzqdojs",
        "HTTP 404 request_id=abcdefgus",
        "HTTP 404 request_id=xyzqdojs",
        "timeout trace_id=abcfdoij",
        "timeout trace_id=qqqoiods",
        "connection refused",
        "connection refused",
    ]
    r = analyze("\n".join("ERROR [api] " + m for m in messages))
    labels = [e["cluster"] for e in r["logs"]]
    print(
        json.dumps(
            dict(
                precision=correct / returned,
                recall=correct / expected,
                correct=correct,
                returned=returned,
                expected=expected,
                cluster_ARI=adjusted_rand_score([0, 0, 1, 1, 2, 2, 3, 3], labels),
                groups=labels,
                cases=results,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    run()
