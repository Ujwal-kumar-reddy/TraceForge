"""Capture-local anomaly features and detectors shared with the offline benchmark."""

from collections import Counter
from dataclasses import dataclass, field
import math
import re
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler
from sklearn.svm import OneClassSVM

VARIABLE = re.compile(
    r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b"
    r"|\b0x[0-9a-f]+\b|\b[0-9a-f]{12,}\b|\b(?:\d{1,3}\.){3}\d{1,3}\b"
    r"|(?:[A-Z]:\\|(?<!\w)/)[^\s,;:)]+",
    re.I,
)
NUMBER = re.compile(
    r"(\b(?:http(?:/\d(?:\.\d)?)?|status(?:_code)?|response)[ :=]+)(\d{3})\b|\b\d+\b",
    re.I,
)
FAILURE = re.compile(
    r"\b(?:fail(?:ed|ure)?|fatal|panic|deadlock|timeout|timed out|killed|unrecoverable|"
    r"refused|terminated|unavailable|denied|corrupt(?:ed|ion)?|aborted|"
    r"\w*exception|out of memory)\b",
    re.I,
)


def template(text):
    first = next((line for line in text.splitlines() if line.strip()), "")
    # Stack frames move independently of exception families. Keep the terminal exception line.
    if first.lstrip().startswith("Traceback"):
        first = next(
            (
                line
                for line in reversed(text.splitlines())
                if line and not line[0].isspace()
            ),
            first,
        )
    first = VARIABLE.sub(" <var> ", first.lower())
    first = NUMBER.sub(lambda m: m[0] if m.group(1) else "<n>", first)
    return " ".join(first.split())[:600]


@dataclass
class Minute:
    total: int = 0
    errors: int = 0
    warnings: int = 0
    critical: int = 0
    failure_text: int = 0
    templates: Counter[str] = field(default_factory=Counter)

    def add(self, message, level):
        self.total += 1
        self.errors += level in {"ERROR", "CRITICAL", "FATAL", "SEVERE", "FAILURE"}
        self.warnings += level in {"WARN", "WARNING"}
        self.critical += level in {"CRITICAL", "FATAL", "FAILURE"}
        self.failure_text += bool(FAILURE.search(message))
        self.templates[template(message)] += 1


class Features:
    """Frequency reference is fitted on earlier windows only."""

    def __init__(self, reference):
        self.frequency = Counter()
        for minute in reference:
            self.frequency.update(minute.templates)

    def transform(self, minutes):
        rows = []
        for m in minutes:
            n = max(m.total, 1)
            unseen = sum(
                count for key, count in m.templates.items() if key not in self.frequency
            )
            rare = sum(
                count for key, count in m.templates.items() if self.frequency[key] <= 2
            )
            rarity = (
                sum(
                    count / math.sqrt(1 + self.frequency[key])
                    for key, count in m.templates.items()
                )
                / n
            )
            rows.append(
                [
                    math.log1p(n),
                    m.errors / n,
                    m.warnings / n,
                    m.critical / n,
                    m.failure_text / n,
                    len(m.templates) / n,
                    unseen / n,
                    rare / n,
                    rarity,
                    math.log1p(m.errors),
                ]
            )
        return np.asarray(rows, dtype=float)


class RobustTail:
    """One-sided empirical tails. Give more weight to failure-bearing windows."""

    def fit(self, x):
        self.sorted = np.sort(x, axis=0)
        return self

    def score(self, x):
        # Midrank for ties, zero contribution on constant-at-baseline dimensions.
        n = len(self.sorted)
        tails = []
        for i in (0, 1, 3, 4, 6, 8, 9):
            baseline = self.sorted[:, i]
            left = np.searchsorted(baseline, x[:, i], side="left")
            right = np.searchsorted(baseline, x[:, i], side="right")
            # For the smallest interactive reference, keep a strict exceedance
            # distinguishable from a tie even with the score floor.
            prior = 0.5 if n < 4 else 1
            p = (prior + n - (left + right) / 2) / (n + prior)
            tails.append(np.maximum(0, -np.log10(p) - 0.5))
        volume, errors, critical, wording, unseen, rarity, error_count = tails
        signal = np.maximum.reduce([errors, critical, wording, error_count])
        novelty = np.maximum(unseen, rarity)
        return (
            np.maximum(volume, signal)
            + 0.5 * novelty
            + 0.5 * np.minimum(signal, novelty)
        )


def fit_detector(name, x):
    if name == "robust_tail":
        return RobustTail().fit(x).score
    if name == "isolation_forest":
        model = IsolationForest(n_estimators=100, random_state=42, n_jobs=1).fit(x)
    elif name == "one_class_svm":
        # Deterministic sampling bounds quadratic kernel work on large corpora.
        subset = x[np.linspace(0, len(x) - 1, min(len(x), 3000), dtype=int)]
        model = make_pipeline(RobustScaler(), OneClassSVM(nu=0.1, gamma="scale")).fit(
            subset
        )
    else:
        raise ValueError(f"Unknown detector: {name}")
    return lambda query: -model.score_samples(query)


def operating_threshold(reference_scores, fraction):
    return float(np.quantile(reference_scores, 1 - fraction, method="higher"))


# The application uses a separate profile for every capture. No BGL artefacts
# or labels are required at runtime.
DEFAULT_FRACTION = 0.03
DETECTOR = "isolation_forest"


def score_capture(minutes, fraction):
    """Return unscored reference entries followed by (score, flag) pairs."""
    if len(minutes) < 10:
        return [None] * len(minutes), "Requires at least 10 observed minutes."
    end = max(8, int(0.4 * len(minutes)))
    split = int(0.75 * end)
    feature_space = Features(minutes[:split])
    reference = feature_space.transform(minutes[split:end])
    small_or_constant = len(reference) < 12 or len(np.unique(reference, axis=0)) < 2
    detector = "robust_tail" if small_or_constant else DETECTOR
    score = fit_detector(detector, reference)
    label = (
        "Empirical tails" if small_or_constant else "Template-aware Isolation Forest"
    )
    cutoff = operating_threshold(score(reference), fraction)
    return (
        [None] * end
        + [
            (float(value), bool(value > cutoff))
            for value in score(feature_space.transform(minutes[end:]))
        ],
        f"{label}. Scored {len(minutes) - end} minutes against the first {end} observed minutes. Reference minutes are unscored.",
    )
