"""Reproduce the time-held-out BGL minute-level experiment. Run from project root."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from backend.engine import forest

URL = "https://raw.githubusercontent.com/logpai/loghub/master/BGL/BGL_2k.log"
SHA = "2a819ea540909db682005c9cf948387a40729b5c2e9f19d430e29ce704825496"


def evaluate(data):
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("Unexpected dataset checksum. Obtain the documented snapshot.")
    buckets = defaultdict(lambda: [0, 0, 0, False])
    for line in data.decode().splitlines():
        label, unix, _, _, _, _, _, _, severity, _ = line.split(maxsplit=9)
        b = buckets[int(unix) // 60]
        b[0] += 1
        b[1] += severity in {"ERROR", "FATAL", "SEVERE", "FAILURE"}
        b[2] += severity in {"WARN", "WARNING"}
        b[3] |= label != "-"
    times = sorted(buckets)
    cut = int(0.70 * len(times))
    x = np.array([buckets[t][:3] for t in times])
    truth = [buckets[t][3] for t in times[cut:]]
    pred = forest(x[:cut], x[cut:], 0.10)
    p, r, f, _ = precision_recall_fscore_support(
        truth, pred, average="binary", zero_division=0
    )
    return dict(
        dataset="LogHub BGL 2k",
        sha256=SHA,
        events=sum(b[0] for b in buckets.values()),
        train_minutes=cut,
        test_minutes=len(truth),
        first_test_utc=datetime.fromtimestamp(
            times[cut] * 60, timezone.utc
        ).isoformat(),
        labeled_positive_test_minutes=sum(truth),
        confusion_tn_fp_fn_tp=confusion_matrix(truth, pred, labels=[False, True])
        .ravel()
        .tolist(),
        precision=p,
        recall=r,
        f1=f,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    print(json.dumps(evaluate(parser.parse_args().path.read_bytes()), indent=2))
