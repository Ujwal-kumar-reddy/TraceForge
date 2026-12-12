"""Start a disposable server, exercise the built frontend, and save actual captures."""

import os
from pathlib import Path
import subprocess, sys, tempfile, time, socket
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def exercise(public=False):
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = f"http://127.0.0.1:{port}"
        env = dict(os.environ, TRACEFORGE_DB=str(Path(tmp) / "browser.sqlite3"))
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.main:app",
                "--port",
                str(port),
                "--no-access-log",
            ],
            env=env
            | {
                "TRACEFORGE_PUBLIC_DEMO": "1" if public else "0",
                "RENDER": "false",
                "GROQ_API_KEY": "fixture-key" if public else "",
                "TRACEFORGE_GROQ_DEMO_TOKEN": "server-only-fixture-demo-code" if public else "",
            },
            cwd=ROOT,
        )
        try:
            for _ in range(80):
                try:
                    with urlopen(base, timeout=1):
                        break
                except OSError:
                    time.sleep(0.25)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    executable_path=os.getenv("CHROMIUM_PATH") or None,
                    args=["--no-sandbox"],
                )
                page = browser.new_page(
                    viewport={"width": 1440, "height": 1000}, device_scale_factor=1
                )
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("dialog", lambda d: d.accept())
                page.set_default_timeout(4000)
                page.goto(base)
                shot = Path(
                    os.getenv("TRACEFORGE_SCREENSHOT_DIR", ROOT / "docs/screenshots")
                )
                shot.mkdir(parents=True, exist_ok=True)

                def click(label):
                    page.get_by_role("button", name=label, exact=True).first.click()

                def nav(name):
                    if page.viewport_size["width"] <= 900:
                        click("Open navigation")
                    page.locator("nav").get_by_role(
                        "button", name=name, exact=True
                    ).click()

                def check():
                    assert page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    ), (page.url, page.viewport_size)
                    blank = page.evaluate(
                        "Array.from(document.querySelectorAll('button')).filter(b=>b.getClientRects().length&&!b.textContent.trim()&&!b.getAttribute('aria-label')).map(b=>b.outerHTML.slice(0,130))"
                    )
                    assert not blank, (page.url, blank[:2])

                def capture(name):
                    page.screenshot(path=str(shot / (name + ".png")), full_page=True)

                expect(page.get_by_text("219", exact=True)).to_be_visible()
                if public:
                    assert page.request.get(base + "/healthz").json() == {
                        "status": "ok"
                    }
                    nav("New Analysis")
                    click("Paste")
                    page.locator("textarea").fill("ERROR [database] Connection timeout")
                    analysis_requests = []
                    page.on(
                        "request",
                        lambda request: analysis_requests.append(request.post_data_json)
                        if request.method == "POST" and "/api/analyze?" in request.url
                        else None,
                    )
                    consent = page.get_by_role("checkbox", name="I agree to send", exact=False)
                    expect(page.get_by_text("Groq may receive the same data once more", exact=False)).to_be_visible()
                    code = page.get_by_label("Demo access code", exact=False)
                    first = page.get_by_role("button", name="Analyze capture", exact=True)
                    consent.check()
                    code.fill("x" * 955)
                    expect(first).to_be_disabled()
                    expect(page.get_by_role("alert")).to_contain_text("at most 256 characters")
                    assert not analysis_requests
                    consent.uncheck()
                    consent.check()
                    expect(code).to_have_value("")
                    consent.uncheck()
                    click("Analyze capture")
                    expect(
                        page.get_by_role("heading", name="Operation timed out")
                    ).to_be_visible()
                    assert analysis_requests[0]["logs"] == "ERROR [database] Connection timeout"
                    assert "ai_access_code" not in analysis_requests[0]
                    assert "consent_provider" not in analysis_requests[0]

                    rerun = page.get_by_role("button", name="Re-run with AI", exact=True)
                    expect(rerun).to_be_disabled()
                    consent.check()
                    expect(code).to_have_value("")
                    code.fill("x" * 955)
                    expect(rerun).to_be_disabled()
                    expect(page.get_by_role("alert")).to_contain_text("at most 256 characters")
                    assert len(analysis_requests) == 1
                    entered = "wrong-but-short-fixture-code"
                    code.fill(entered)
                    click("Re-run with AI")
                    expect(page.get_by_text("The public demo requires a valid AI access code.", exact=False)).to_be_visible()
                    posted = analysis_requests[1]
                    assert posted["ai_access_code"] == entered
                    assert posted["consent"] is True and posted["consent_provider"] == "groq"
                    assert posted["format"] == "json" and "Connection timeout" in posted["logs"]
                    expect(rerun).to_be_disabled()
                    assert page.evaluate("sessionStorage.length") == 0
                    assert entered not in page.evaluate("JSON.stringify(localStorage)")
                    assert not errors, errors
                    assert page.request.get(base + "/api/reports").json() == []
                    page.goto(base)
                    expect(
                        page.get_by_text("Sample capture", exact=True)
                    ).to_be_visible()
                    assert not (Path(tmp) / "browser.sqlite3").exists()
                    print(
                        "PASS public Groq-gated demo over HTTP, initial and re-run access-code validation, consent, field mapping, wrong-code denial, reload, session isolation and no SQLite writes"
                    )
                    browser.close()
                    return
                capture("overview")
                click("Take a tour")
                page.keyboard.press("Tab")
                page.keyboard.press("Escape")
                expect(page.get_by_role("dialog")).to_have_count(0)
                click("Toggle sidebar")
                click("Toggle sidebar")
                page.get_by_label("Inspect minute", exact=True).fill("16")
                page.locator(".readout").click()
                expect(page.locator("details")).to_have_count(28)
                click("Clear all filters")
                click("Next")
                expect(page.locator("details")).to_have_count(50)
                nav("Overview")
                click("Anomaly scores")
                expect(page.locator(".readout")).to_contain_text("score")
                nav("Settings")
                page.get_by_label("Appearance").select_option("contrast")
                page.get_by_label("Save new investigations").check()
                click("Save settings")
                expect(page.locator("html")).to_have_attribute("data-theme", "contrast")
                click("Test connection")
                expect(page.get_by_text("Local engine available.")).to_be_visible()
                page.get_by_label("Appearance").select_option("graphite")
                click("Save settings")
                expect(page.locator("html")).to_have_attribute("data-theme", "graphite")
                nav("New Analysis")
                upload = page.locator("input[type=file]")
                upload.set_input_files(
                    dict(name="bad.log", mimeType="text/plain", buffer=b"")
                )
                expect(page.get_by_role("alert")).to_be_visible()
                upload.set_input_files(str(ROOT / "samples/mixed.json"))
                click("Analyze capture")
                expect(
                    page.get_by_role("heading", name="MongoDB connection failure")
                ).to_be_visible()
                capture("investigation")
                for label, ext in [
                    ("Export JSON report", "json"),
                    ("Export text report", "txt"),
                ]:
                    with page.expect_download() as dl:
                        click(label)
                    assert dl.value.suggested_filename.endswith(ext)
                    assert (
                        "MongoDB connection failure"
                        in Path(dl.value.path()).read_text()
                    )
                page.emulate_media(media="print")
                assert len(page.pdf()) > 10000
                page.emulate_media(media="screen")
                click("Technical details")
                expect(
                    page.get_by_role("heading", name="Supporting events")
                ).to_be_visible()
                click("#2")
                expect(page.locator("details[open] pre")).to_contain_text(
                    "ECONNREFUSED"
                )
                click("Clear all filters")
                page.get_by_label("All levels").select_option("ERROR")
                page.get_by_label("Search events").fill("503")
                expect(page.locator("details")).to_have_count(1)
                page.locator("summary").click()
                expect(page.locator("pre")).to_contain_text("HTTP 503")
                nav("Knowledge Base")
                page.get_by_label("Document title").fill("Browser runbook")
                page.get_by_label("Reference text").fill(
                    "Verify browser worker health."
                )
                click("Add to index")
                page.get_by_text("Browser runbook", exact=True).click()
                click("Delete source")
                expect(page.get_by_text("Browser runbook", exact=True)).to_have_count(0)
                nav("Investigations")
                page.get_by_label("Search investigations").fill("MongoDB")
                page.get_by_role("button", name="MongoDB connection failure").click()
                expect(
                    page.get_by_role("heading", name="AI investigation")
                ).to_be_visible()
                nav("Investigations")
                click("Delete investigation")
                expect(page.get_by_text("No matching investigations.")).to_be_visible()
                nav("New Analysis")
                click("Samples")
                for button in page.locator(".examples button").all():
                    button.click()
                    click("Analyze capture")
                    expect(
                        page.get_by_role("heading", name="AI investigation")
                    ).to_be_visible()
                    nav("New Analysis")
                    click("Samples")
                click("Paste")
                page.locator("textarea").fill(
                    "ModuleNotFoundError: No module named 'pandas'"
                )
                click("Analyze capture")
                expect(page.locator("article")).to_contain_text("pip install pandas")
                capture("python")
                for w in (360, 390, 768, 1024, 1440):
                    page.set_viewport_size({"width": w, "height": 844})
                    for label in [
                        "Overview",
                        "New Analysis",
                        "Error Analyzer",
                        "Log Explorer",
                        "Investigations",
                        "Knowledge Base",
                        "Help & Guide",
                        "Settings",
                    ]:
                        nav(label)
                        check()
                    print("Viewport passed", w)
                nav("Investigations")
                click("Delete investigation")
                expect(page.get_by_text("No matching investigations.")).to_be_visible()
                nav("Settings")
                page.get_by_label("Save new investigations").uncheck()
                click("Save settings")
                expect(page.get_by_text("Settings saved.")).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(base)
                expect(page.get_by_text("Sample capture", exact=True)).to_be_visible()
                check()
                capture("mobile")
                assert not errors, errors
                print(
                    "PASS Chromium",
                    browser.version,
                    "navigation, tour keyboard, charts, pagination, file validation, upload, settings, history, source CRUD, evidence links, filters, downloads, print PDF rendering, all samples, paste, viewport overflow and button label checks.",
                )
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    exercise()
    exercise(True)
