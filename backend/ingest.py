import csv
import io
import json
import re
from datetime import datetime, timezone
from .catalog import match

STAMP = r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?"
HEAD = re.compile(
    rf"^(?:({STAMP})\s+)?(?:(INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL|DEBUG|TRACE)\b[ :]+)?(?:\[([^\]]+)\]\s*)?(.*)$",
    re.I,
)
SECRET = re.compile(
    r"""(?ix)(["']?(?:password|passwd|token|api[_-]?key|secret|authorization|cookie|set-cookie)["']?\s*[:=]\s*)(?:"[^"]*"|'[^']*'|(?:bearer\s+|basic\s+)?[^\s,;]+)"""
)


def redact(s):
    # A cookie header can carry multiple semicolon-separated session values.
    s = re.sub(r"(?im)^(\s*(?:set-cookie|cookie)\s*:\s*).+$", r"\1[redacted]", str(s))
    s = SECRET.sub(r"\1[redacted]", str(s))
    s = re.sub(r"(://)[^\s/@]+:[^\s/@]+@", r"\1[redacted]@", s)
    return re.sub(
        r"\b(?:gsk_[A-Za-z0-9_-]{12,}|sk-[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)\b",
        "[redacted]",
        s,
    )


def parse(raw, fmt="text"):
    if len(raw.encode()) > 2_000_000 or len(raw.splitlines()) > 5000:
        raise OverflowError("Limit is 2 MB and 5,000 lines or records.")
    if "\x00" in raw:
        raise ValueError("Binary input is unsupported.")
    rows, rejected = [], 0

    def add(msg, stamp=None, level=None, service=None):
        nonlocal rejected
        if not isinstance(msg, str) or not msg.strip():
            rejected += 1
            return
        if len(rows) >= 5000:
            raise OverflowError("Limit is 5,000 records.")
        if len(msg) > 20000:
            raise OverflowError("Maximum event message length is 20,000 characters.")
        msg = redact(msg)
        t = None
        if stamp:
            try:
                d = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
                t = (
                    (d if d.tzinfo else d.replace(tzinfo=timezone.utc))
                    .astimezone(timezone.utc)
                    .replace(tzinfo=None)
                    .isoformat()
                )
            except (ValueError, OverflowError):
                pass
        level = {"WARNING": "WARN", "FATAL": "CRITICAL"}.get(
            str(level).upper(), str(level).upper()
        )
        if level not in ("DEBUG", "TRACE", "INFO", "WARN", "ERROR", "CRITICAL"):
            level = (
                "ERROR"
                if match(msg)
                or re.search(
                    r"\b(?:error|exception|failed|traceback)\b|\w+(?:Error|Exception)\b",
                    msg,
                    re.I,
                )
                else "INFO"
            )
        rows.append(
            dict(
                id=len(rows) + 1,
                message=msg,
                service=redact(service or "unknown")[:150],
                timestamp=t,
                level=level,
            )
        )

    def obj(d):
        nonlocal rejected
        if isinstance(d, dict):
            add(
                d.get("message", d.get("msg", d.get("error"))),
                d.get("timestamp", d.get("time")),
                d.get("level", d.get("severity")),
                d.get("service", d.get("component")),
            )
        else:
            rejected += 1

    csv.field_size_limit(2_000_000)
    raw = raw.lstrip("\ufeff")
    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(raw))
        if not {"msg", "message", "error"}.intersection(reader.fieldnames or []):
            raise ValueError("CSV requires a message, msg or error column.")
        for record in reader:
            obj(record)
    elif fmt == "json" or raw.lstrip().startswith("[{"):
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            if fmt == "json":
                raise ValueError("Malformed JSON document.")
            data = None
        if data is not None:
            for record in data if isinstance(data, list) else [data]:
                obj(record)
        else:
            rejected += 1
    else:
        trace = False
        for line in raw.splitlines():
            if not line.strip():
                continue
            if line.lstrip().startswith("{"):
                try:
                    obj(json.loads(line))
                except (ValueError, RecursionError):
                    rejected += 1
                trace = False
                continue
            if rows and (
                line.startswith((" ", "\t", "Caused by:", "During handling"))
                or (trace and re.match(r"^[\w.]+(?:Error|Exception):", line))
            ):
                if len(rows[-1]["message"]) + len(line) + 1 > 20000:
                    raise OverflowError(
                        "Maximum stack trace length is 20,000 characters."
                    )
                rows[-1]["message"] += "\n" + redact(line)
                if trace:
                    rows[-1]["level"] = "ERROR"
                continue
            m = HEAD.match(line.strip())
            if m:
                t, l, s, msg = m.groups()
                add(msg, t, l, s)
                trace = "Traceback (most recent call last)" in msg
    if not rows:
        raise ValueError("No readable log events. Check the input format.")
    return rows, rejected
