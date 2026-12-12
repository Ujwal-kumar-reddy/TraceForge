from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from hmac import compare_digest
from threading import Lock, BoundedSemaphore
from typing import Literal
from queue import Queue
from threading import Thread
from fastapi.responses import StreamingResponse
import json, logging, os, sqlite3, time, uuid
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from . import store
from .diagnosis import diagnose
from .providers import ProviderFailure, has_key, provider_model, request as ask
from .engine import analyze
from .anomaly import DEFAULT_FRACTION
from .ingest import redact
from .knowledge import SEEDS

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
PUBLIC_DEMO = (
    os.getenv("TRACEFORGE_PUBLIC_DEMO") == "1" or os.getenv("RENDER") == "true"
)
EXTERNAL_HOST = os.getenv("RENDER_EXTERNAL_HOSTNAME", "")
EXTERNAL_URL = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
DEMO_DOCUMENTS = [
    dict(id=i, title=title, url=url, body=body)
    for i, (title, url, body) in enumerate(SEEDS, start=1)
]


@asynccontextmanager
async def lifespan(app):
    if not PUBLIC_DEMO:
        store.init()
    yield


app = FastAPI(title="TraceForge", version="3.0.3", lifespan=lifespan)
log = logging.getLogger("traceforge")
slots = BoundedSemaphore(2)
calls = deque()
lock = Lock()


class BodyLimit:
    """Bound actual received bytes before FastAPI parses JSON, including chunked bodies."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "DELETE"}:
            return await self.app(scope, receive, send)
        req = Request(scope)
        origin = req.headers.get("origin")
        if origin and origin not in {str(req.base_url).rstrip("/"), EXTERNAL_URL}:
            return await JSONResponse({"detail": "Cross-origin write denied."}, 403)(
                scope, receive, send
            )
        if PUBLIC_DEMO and (req.method, req.url.path) not in {
            ("POST", "/api/analyze"),
            ("POST", "/api/connection"),
        }:
            return await JSONResponse(
                {"detail": "Public demo settings are read-only."}, 403
            )(scope, receive, send)
        parts = bytearray()
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            parts.extend(msg.get("body", b""))
            if len(parts) > 4_100_000:
                return await JSONResponse({"detail": "Request too large."}, 413)(
                    scope, receive, send
                )
            if not msg.get("more_body"):
                break

        async def replay():
            nonlocal parts
            if parts is None:
                return await receive()
            b = bytes(parts)
            parts = None
            return {"type": "http.request", "body": b, "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(BodyLimit)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        "localhost",
        "127.0.0.1",
        "[::1]",
        *([EXTERNAL_HOST] if EXTERNAL_HOST else []),
    ],
)


MAX_AI_ACCESS_CODE = 256


class Input(BaseModel):
    logs: str = Field(min_length=1, max_length=2000000)
    format: Literal["text", "json", "csv"] = "text"
    sample: bool = False
    consent: bool = False
    consent_provider: Literal["openai", "gemini", "groq"] | None = None
    ai_access_code: SecretStr = Field(
        default=SecretStr(""), max_length=MAX_AI_ACCESS_CODE
    )


class Settings(BaseModel):
    provider: Literal["local", "openai", "gemini", "groq"] = "local"
    model: str = Field(
        default="", max_length=100, pattern=r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$|^$"
    )
    fraction: float = Field(default=DEFAULT_FRACTION, ge=0.01, le=0.3)
    retain: bool = False
    theme: Literal["graphite", "contrast"] = "graphite"


class Doc(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=20000)


@app.exception_handler(RequestValidationError)
async def validation_error(req, exc):
    err = exc.errors()[0]
    if err["loc"] == ("body", "ai_access_code"):
        log.warning("Analysis authorization failed stage=request_validation")
        return JSONResponse(
            {"detail": f"Enter a demo access code of at most {MAX_AI_ACCESS_CODE} characters."},
            422,
        )
    return JSONResponse(
        {"detail": ".".join(map(str, err["loc"])) + " — " + err["msg"]}, 422
    )


@app.exception_handler(sqlite3.Error)
async def db_error(req, exc):
    log.error("Database request failed (%s)", type(exc).__name__)
    return JSONResponse(
        {
            "detail": "Workspace database is unavailable. Check path, space and permissions."
        },
        503,
    )


def limit():
    with lock:
        now = time.monotonic()
        while calls and now - calls[0] > 60:
            calls.popleft()
        if len(calls) >= 30:
            raise HTTPException(429, "Request limit reached. Retry in one minute.")
        calls.append(now)


@app.get("/healthz", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/api/spike")
def spike_sample():
    from .examples import spike

    return spike()


@app.get("/api/sample")
def sample():
    return (ROOT / "sample.log").read_text()


@app.post("/api/analyze")
def run(body: Input, response: Response, stream: bool = False):
    response.headers["Cache-Control"] = "no-store"
    limit()
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Analysis busy. Retry shortly.")
    if not stream:
        return investigate(body, lambda stage: None)
    # At most two workers, admitted by the same semaphore as regular JSON.
    # A disconnected consumer cannot block the worker or leak its slot.
    messages = Queue()

    def worker():
        try:
            report = investigate(body, lambda stage: messages.put({"stage": stage}))
            messages.put({"report": report})
        except HTTPException as exc:
            messages.put({"error": exc.detail})
        except Exception as exc:
            log.error("Analysis failed (%s)", type(exc).__name__)
            messages.put(
                {"error": "Analysis failed. Check the input and server storage."}
            )
        finally:
            messages.put(None)

    def lines():
        for message in iter(messages.get, None):
            yield json.dumps(message) + "\n"

    try:
        Thread(target=worker, daemon=True).start()
    except RuntimeError:
        slots.release()
        raise HTTPException(503, "Worker unavailable.")
    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def investigate(body, progress):
    try:
        s = config()
        try:
            report = analyze(body.logs, body.format, s["fraction"], progress)
        except OverflowError as e:
            raise HTTPException(413, str(e))
        except (ValueError, RecursionError) as e:
            raise HTTPException(422, str(e))
        provider = s["provider"]
        model = provider_model(provider, s["model"])
        consent = body.consent and body.consent_provider in (None, provider)
        access_code = public_ai_code()
        denied = (
            PUBLIC_DEMO
            and provider == "groq"
            and consent
            and not (
                access_code
                and compare_digest(
                    access_code.encode(),
                    body.ai_access_code.get_secret_value().encode(),
                )
            )
        )
        report.update(
            diagnose(
                report,
                documents(),
                provider,
                model,
                consent,
                access_denied=denied,
                progress=progress,
            )
        )
        report.update(
            id=uuid.uuid4().hex,
            created=datetime.now(timezone.utc).isoformat(),
            saved=s["retain"] and not body.sample,
            sample=body.sample,
        )
        if report["saved"]:
            with store.db() as c:
                c.execute(
                    "INSERT INTO cases VALUES(?,?,?,?,?,?)",
                    (
                        report["id"],
                        report["created"],
                        report["finding"]["title"],
                        report["total"],
                        report["errors"],
                        json.dumps(report),
                    ),
                )
        return report
    finally:
        slots.release()


@app.get("/api/preview")
def preview():
    r = analyze(sample())
    r.update(
        diagnose(r, documents(), "local", "", False),
        id="sample",
        sample=True,
        created=None,
        saved=False,
    )
    return r


@app.get("/api/reports")
def history():
    if PUBLIC_DEMO:
        return []
    with store.db() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT id,created,title,total,errors FROM cases ORDER BY created DESC"
            )
        ]


@app.get("/api/reports/{id}")
def report(id: str):
    if PUBLIC_DEMO:
        raise HTTPException(404, "Investigation not found.")
    with store.db() as c:
        row = c.execute("SELECT data FROM cases WHERE id=?", (id,)).fetchone()
    if not row:
        raise HTTPException(404, "Investigation not found.")
    return json.loads(row[0])


@app.get("/api/reports/{id}/export")
def export(id: str):
    return Response(
        json.dumps(report(id), indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="traceforge-report.json"'
        },
    )


@app.delete("/api/reports/{id}")
def remove(id: str):
    with store.db() as c:
        if not c.execute("DELETE FROM cases WHERE id=?", (id,)).rowcount:
            raise HTTPException(404, "Investigation not found.")
    return {"deleted": True}


@app.get("/api/documents")
def documents():
    return DEMO_DOCUMENTS if PUBLIC_DEMO else store.docs()


@app.post("/api/documents", status_code=201)
def add(d: Doc):
    if not d.body.strip() or not d.title.strip():
        raise HTTPException(422, "Title and text are required.")
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT count(*) FROM docs").fetchone()[0] >= 50:
            raise HTTPException(409, "Document limit is 50.")
        cur = c.execute(
            "INSERT INTO docs(title,body,url) VALUES(?,?,?)",
            (redact(d.title.strip()), redact(d.body.strip()), None),
        )
        return {"id": cur.lastrowid}


@app.delete("/api/documents/{id}")
def del_doc(id: int):
    with store.db() as c:
        if not c.execute("DELETE FROM docs WHERE id=?", (id,)).rowcount:
            raise HTTPException(404, "Document not found.")
    return {"deleted": True}


def public_ai_code():
    # Require a sufficiently long shared code to enable Groq in public demo mode.
    code = os.getenv("TRACEFORGE_GROQ_DEMO_TOKEN", "").strip()
    return code if 24 <= len(code) <= MAX_AI_ACCESS_CODE else ""


@app.get("/api/settings")
def config():
    if PUBLIC_DEMO:
        enabled = bool(public_ai_code()) and has_key("groq")
        settings = store.DEFAULT | {
            "retain": False,
            "public_demo": True,
            "provider": "groq" if enabled else "local",
            "ai_access_required": enabled,
        }
    else:
        settings = store.settings()
    provider = settings["provider"]
    return settings | {
        "ai_model": provider_model(provider, settings["model"]) or None,
        "ai_configured": has_key(provider),
    }


@app.put("/api/settings")
def configure(s: Settings):
    with store.db() as c:
        c.execute("UPDATE config SET data=? WHERE id=1", (s.model_dump_json(),))
    return config()


@app.post("/api/connection")
def connection(s: Settings):
    limit()
    if PUBLIC_DEMO and s.provider != "local":
        log.warning("Provider connection denied stage=authorization")
        raise HTTPException(403, "The public demo uses the local engine.")
    if s.provider == "local":
        return {"message": "Local engine available."}
    try:
        ask(
            s.provider,
            provider_model(s.provider, s.model),
            {"task": 'Return {"ok":true}. Connectivity check only.'},
        )
    except ProviderFailure as exc:
        raise HTTPException(
            429 if exc.status == "rate_limited" else 502, str(exc)
        ) from exc
    except (ValueError, KeyError, TypeError, IndexError):
        raise HTTPException(
            502, "Provider test failed. Check server key, model, quota and network."
        )
    return {"message": "Provider returned a response."}


app.mount(
    "/", StaticFiles(directory=str(ROOT / "frontend" / "dist"), html=True), name="ui"
)
