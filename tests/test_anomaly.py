from backend.anomaly import Features, Minute, score_capture, template
from backend.engine import analyze


def minute(message, level="INFO"):
    window = Minute()
    window.add(message, level)
    return window


def test_normalize_paths_identifiers_and_frames():
    assert template("Request 123 at 10.0.0.1 from /app/a.py") == template(
        "Request 987 at 192.168.0.2 from /app/b.py"
    )
    assert template("HTTP/1.1 503") != template("HTTP/1.1 404")
    assert (
        template(
            "Traceback (most recent call last):\n  File foo.py\nValueError: item 3"
        )
        == "valueerror: item <n>"
    )


def test_window_features_do_not_learn_from_scored_minutes():
    stable = minute("Heartbeat")
    failure = minute("Unexpected worker termination", "CRITICAL")
    profile = Features([stable])
    assert profile.transform([failure])[0, 6] == 1
    assert profile.transform([stable])[0, 6] == 0


def test_same_volume_failure_without_look_ahead():
    windows = [minute("Heartbeat") for _ in range(20)]
    windows[12] = minute("Worker panic", "ERROR")
    scores, _ = score_capture(windows, 0.1)
    assert all(result is None for result in scores[:8])
    assert scores[12][1]
    assert sum(result[1] for result in scores if result) == 1


def test_constant_and_short_captures():
    windows = [minute("Heartbeat") for _ in range(20)]
    scores, _ = score_capture(windows, 0.1)
    assert all(not result[1] for result in scores if result)
    assert score_capture(windows[:9], 0.1)[0] == [None] * 9
    assert analyze("ERROR [worker] TypeError")["anomalies"] == 0


def test_long_capture_uses_template_aware_forest():
    windows = [
        minute("Scheduled retry", "WARN") if i % 5 == 0 else minute("Heartbeat")
        for i in range(160)
    ]
    scores, method = score_capture(windows, 0.03)
    assert method.startswith("Template-aware Isolation Forest.")
    assert all(score is None for score in scores[:64])
    assert all(score is not None for score in scores[64:])
