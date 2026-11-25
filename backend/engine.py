from collections import Counter, defaultdict
from datetime import datetime
import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from .ingest import parse
from .catalog import match
from .anomaly import DEFAULT_FRACTION, Minute, score_capture, template


def forest(train, test, fraction):
    model = IsolationForest(
        n_estimators=100, contamination=fraction, random_state=42, n_jobs=1
    )
    return model.fit(train).predict(test) == -1


def cluster(errors):
    patterns = Counter(r["pattern"] for r in errors)
    if not patterns:
        return []
    texts = list(patterns)
    vectors = TfidfVectorizer(
        analyzer="char", ngram_range=(1, 4), max_features=6000
    ).fit_transform(texts)
    # Bound peak memory for cosine distances while preserving DBSCAN neighborhoods.
    from sklearn import config_context

    with config_context(working_memory=32):
        labels = DBSCAN(eps=0.45, min_samples=2, metric="cosine").fit_predict(
            vectors, sample_weight=[patterns[t] for t in texts]
        )
    lookup = {t: int(v) for t, v in zip(texts, labels)}
    grouped = defaultdict(list)
    for r in errors:
        label = lookup[r["pattern"]]
        key = f"C{label + 1:03}" if label >= 0 else f"S{r['id']:04}"
        r["cluster"] = key
        grouped[key].append(r)
    result = []
    for key, items in grouped.items():
        result.append(
            dict(
                id=key,
                count=len(items),
                message=items[0]["message"],
                services=dict(Counter(r["service"] for r in items)),
                first=items[0]["timestamp"],
                last=items[-1]["timestamp"],
                severity="CRITICAL"
                if any(r["level"] == "CRITICAL" for r in items)
                else "ERROR",
                evidence=[r["id"] for r in items[:4]],
                category=items[0]["category"],
            )
        )
    return sorted(result, key=lambda g: -g["count"])


def analyze(raw, fmt="text", fraction=DEFAULT_FRACTION):
    rows, rejected = parse(raw, fmt)
    rows.sort(key=lambda r: (r["timestamp"] is None, r["timestamp"] or "", r["id"]))
    seen = Counter()
    buckets = defaultdict(Minute)
    errors = []
    history = {}
    correlations = []
    for r in rows:
        is_error = r["level"] in ("ERROR", "CRITICAL")
        if is_error:
            errors.append(r)
        signature = match(r["service"] + " " + r["message"]) if is_error else None
        r.update(
            pattern=template(r["message"]),
            category=signature[0]
            if signature
            else ("Unclassified" if is_error else "Activity"),
            cluster=None,
        )
        r["duplicate"] = seen[r["pattern"]] > 0
        seen[r["pattern"]] += 1
        if r["timestamp"]:
            t = r["timestamp"][:16]
            buckets[t].add(r["message"], r["level"])
            if is_error:
                now = datetime.fromisoformat(r["timestamp"])
                if len(correlations) < 50:
                    for service, (then, prev) in reversed(history.items()):
                        delta = (now - then).total_seconds()
                        if delta > 120:
                            break
                        if service != r["service"]:
                            correlations.append(
                                dict(
                                    title="Cross-service errors within two minutes",
                                    evidence=[prev, r["id"]],
                                    seconds=delta,
                                    recommendation="Compare request IDs and service dependencies to verify a link.",
                                )
                            )
                            break
                history.pop(r["service"], None)
                history[r["service"]] = (now, r["id"])
    groups = cluster(errors)
    ts = sorted(buckets)
    counts = np.asarray([buckets[t].errors for t in ts])
    scores, anomaly_status = score_capture([buckets[t] for t in ts], fraction)
    timeline = []
    for i, (t, scored) in enumerate(zip(ts, scores)):
        preceding = counts[max(0, i - 30) : i]
        spike = False
        if len(preceding) >= 5:
            med = np.median(preceding)
            mad = np.median(np.abs(preceding - med))
            spike = counts[i] > med + max(3, 3 * 1.4826 * mad)
        minute = buckets[t]
        timeline.append(
            dict(
                time=t,
                total=minute.total,
                errors=minute.errors,
                warnings=minute.warnings,
                anomaly=scored[1] if scored else False,
                anomaly_score=scored[0] if scored else None,
                spike=bool(spike),
            )
        )
    abnormal = {b["time"] for b in timeline if b["anomaly"]}
    for r in rows:
        r["anomaly"] = (r["timestamp"] or "")[:16] in abnormal
    return dict(
        total=len(rows),
        errors=len(errors),
        warnings=sum(r["level"] == "WARN" for r in rows),
        levels=dict(Counter(r["level"] for r in rows)),
        services=dict(Counter(r["service"] for r in rows)),
        duplicates=sum(r["duplicate"] for r in rows),
        rejected=rejected,
        anomalies=len(abnormal),
        timeline=timeline,
        groups=groups,
        hypotheses=correlations,
        logs=rows,
        anomaly_status=anomaly_status,
        missing_time=sum(not r["timestamp"] for r in rows),
    )
