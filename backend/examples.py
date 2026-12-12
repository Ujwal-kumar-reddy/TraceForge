"""Synthetic examples always pass through the normal analyzer."""


def spike():
    lines = []
    for minute in range(30):
        for i in range(5):
            lines.append(
                f"2026-12-12T10:{minute:02}:{i:02}Z INFO [api] Request complete"
            )
        if minute in (15, 16, 17):
            for i in range(20):
                lines.append(
                    f"2026-12-12T10:{minute:02}:{i + 5:02}Z ERROR [orders] HTTP 503 request_id=req-{minute}-{i}"
                )
    return "\n".join(lines)
