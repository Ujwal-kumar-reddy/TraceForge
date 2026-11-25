"""Chronological BGL benchmark. Validation emits a lock; test consumes it."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    confusion_matrix,
    precision_recall_curve,
    precision_recall_fscore_support,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from backend.anomaly import Features, Minute, fit_detector, operating_threshold
from backend.engine import forest
from evaluation.bgl import SHA

LOCAL = ("robust_tail", "isolation_forest", "one_class_svm")
FRACTIONS = (0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.125, 0.15, 0.2, 0.25, 0.3)
SUPERVISED = (
    "logistic_regression",
    "random_forest",
    "xgboost",
    "logistic_without_severity",
)


def load_minutes(lines, exclude):
    buckets = {}
    audit = Counter()
    for line in lines:
        fields = line.split(maxsplit=9)
        if len(fields) < 9 or not fields[1].isdigit():
            audit["malformed_lines"] += 1
            continue
        t = int(fields[1]) // 60
        if t in exclude:
            audit["excluded_sample_minute_events"] += 1
            continue
        label, level = fields[0].decode(), fields[8].decode()
        msg = (
            fields[9].decode("utf-8", errors="replace").strip()
            if len(fields) == 10
            else ""
        )
        if not msg:
            audit["empty_messages"] += 1
        if t not in buckets:
            buckets[t] = (Minute(), Counter())
        minute, labels = buckets[t]
        minute.add(msg, level)
        labels[label] += 1
    times = sorted(buckets)
    return (
        times,
        [buckets[t][0] for t in times],
        [buckets[t][1] for t in times],
        dict(audit),
    )


def metrics(y, pred):
    p, r, f, _ = precision_recall_fscore_support(
        y, pred, average="binary", zero_division=0
    )
    return dict(
        precision=p,
        recall=r,
        f1=f,
        tn_fp_fn_tp=confusion_matrix(y, pred, labels=[False, True]).ravel().tolist(),
    )


def choose_threshold(y, scores):
    p, r, thresholds = precision_recall_curve(y, scores)
    f1 = 2 * p[:-1] * r[:-1] / np.maximum(p[:-1] + r[:-1], 1e-12)
    return float(thresholds[np.flatnonzero(f1 == f1.max())[-1]])


def supervised(name, x, y):
    cols = (
        [0, 4, 5, 6, 7, 8]
        if name == "logistic_without_severity"
        else list(range(x.shape[1]))
    )
    if name.startswith("logistic"):
        model = make_pipeline(
            StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000)
        )
    elif name == "random_forest":
        model = RandomForestClassifier(
            n_estimators=120,
            max_depth=10,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=2,
        )
    else:
        model = XGBClassifier(
            n_estimators=120,
            max_depth=4,
            learning_rate=0.08,
            scale_pos_weight=float((~y).sum() / y.sum()),
            random_state=42,
            n_jobs=2,
        )
    model.fit(x[:, cols], y)
    return lambda query: model.predict_proba(query[:, cols])[:, 1]


def detector_scores(train, other, y):
    # Leave the final quarter of training out of the template profile, then fit on
    # its out-of-reference features. Validation and test share the same profile.
    split = max(1, int(0.75 * len(train)))
    feature_space = Features(train[:split])
    x_fit = feature_space.transform(train[split:])
    x_other = feature_space.transform(other)
    y_fit = y[split:]
    scores = {}
    for name in LOCAL:
        score = fit_detector(name, x_fit)
        scores[name] = score(x_fit), score(x_other)
    for name in SUPERVISED:
        score = supervised(name, x_fit, y_fit)
        scores[name] = None, score(x_other)
    return scores


def describe(times, labels):
    start = datetime.fromtimestamp(times[0] * 60, timezone.utc).isoformat()
    end = datetime.fromtimestamp(times[-1] * 60, timezone.utc).isoformat()
    return dict(
        minutes=len(times),
        events=sum(sum(c.values()) for c in labels),
        positives=sum(len(c) > 1 or "-" not in c for c in labels),
        start=start,
        end=end,
    )


def run(sample, full, phase, lock_file, transfer_lock=None):
    raw = sample.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected sample digest.")
    if full:
        sample_times = {
            int(line.split(maxsplit=2)[1]) // 60 for line in raw.splitlines()
        }
        with ZipFile(full) as archive, archive.open("BGL.log") as stream:
            times, minutes, labels, audit = load_minutes(stream, sample_times)
        cut, end = int(0.6 * len(times)), int(0.8 * len(times))
    else:
        times, minutes, labels, audit = load_minutes(raw.splitlines(), set())
        cut, end = int(0.5 * len(times)), int(0.7 * len(times))
    y_train = np.array([len(x) > 1 or "-" not in x for x in labels[:cut]])
    start, stop = (cut, end) if phase == "validate" else (end, len(times))
    y = np.array([len(x) > 1 or "-" not in x for x in labels[start:stop]])
    if len(np.unique(y)) != 2:
        raise ValueError("The evaluation partition needs both classes.")
    scores = detector_scores(minutes[:cut], minutes[start:stop], y_train)
    result = {
        "dataset": "full_excluding_sample_minutes" if full else "2k_sample",
        "sha256": hashlib.file_digest(full.open("rb"), "sha256").hexdigest()
        if full
        else SHA,
        "train": describe(times[:cut], labels[:cut]),
        "loader_audit": audit,
        "partition": describe(times[start:stop], labels[start:stop]),
    }
    if phase == "validate":
        choices = {}
        for name, (reference, vals) in scores.items():
            if name in LOCAL:
                candidates = [
                    (fraction, operating_threshold(reference, fraction))
                    for fraction in FRACTIONS
                ]
                fraction, threshold = max(
                    candidates,
                    key=lambda v: (metrics(y, vals > v[1])["f1"], -abs(v[0] - 0.1)),
                )
                vals_metrics = metrics(y, vals > threshold)
            else:
                fraction, threshold = None, choose_threshold(y, vals)
                vals_metrics = metrics(y, vals >= threshold)
            choices[name] = dict(
                fraction=fraction, threshold=threshold, metrics=vals_metrics
            )
        result["candidates"] = choices
        result["local_winner"] = max(LOCAL, key=lambda n: choices[n]["metrics"]["f1"])
        result["supervised_winner"] = max(
            SUPERVISED, key=lambda n: choices[n]["metrics"]["f1"]
        )
        lock_file.write_text(json.dumps(result, indent=2) + "\n")
        return result
    lock = json.loads(lock_file.read_text())
    if lock["sha256"] != result["sha256"] or lock["train"] != result["train"]:
        raise ValueError("The validation lock refers to a different corpus or split.")
    result.update(
        local_winner=lock["local_winner"], supervised_winner=lock["supervised_winner"]
    )
    result["candidates"] = {
        name: metrics(
            y,
            vals > lock["candidates"][name]["threshold"]
            if name in LOCAL
            else vals >= lock["candidates"][name]["threshold"],
        )
        for name, (_, vals) in scores.items()
    }

    if transfer_lock:
        transfer = json.loads(transfer_lock.read_text())
        name = transfer["local_winner"]
        fraction = transfer["candidates"][name]["fraction"]
        reference, vals = scores[name]
        threshold = operating_threshold(reference, fraction)
        result["transferred_policy"] = dict(
            detector=name, fraction=fraction, metrics=metrics(y, vals > threshold)
        )

    def volumes(records):
        return np.array([[m.total, m.errors, m.warnings] for m in records])

    baseline_end = end
    result["baseline_v2"] = metrics(
        y, forest(volumes(minutes[:baseline_end]), volumes(minutes[start:stop]), 0.1)
    )
    result["baseline_equal_fit_period"] = metrics(
        y, forest(volumes(minutes[:cut]), volumes(minutes[start:stop]), 0.1)
    )
    prefix = {key for m in minutes[:end] for key in m.templates}
    result["test_template_overlap"] = sum(
        any(k in prefix for k in m.templates) for m in minutes[start:stop]
    )
    result["test_all_templates_unseen"] = len(y) - result["test_template_overlap"]
    result["label_counts"] = Counter()
    for counts in labels[start:stop]:
        result["label_counts"].update(counts)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("validate", "test"))
    parser.add_argument("sample", type=Path)
    parser.add_argument("lock", type=Path)
    parser.add_argument("--full", type=Path)
    parser.add_argument("--transfer-lock", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            run(args.sample, args.full, args.phase, args.lock, args.transfer_lock),
            indent=2,
        )
    )
