"""Start a disposable server, exercise the built frontend, and save actual captures."""

import os
from pathlib import Path
import subprocess, sys, tempfile, time, socket
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def exercise():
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
            env=env,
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
                page.goto(base)
                expect(page.get_by_text("219", exact=True)).to_be_visible()
                shot = Path(
                    os.getenv(
                        "TRACEFORGE_SCREENSHOT_DIR", ROOT / "docs" / "screenshots"
                    )
                )
                shot.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(shot / "overview.png"), full_page=True)
                page.get_by_label("Inspect minute", exact=True).fill("16")
                page.get_by_role("button", name="New investigation").click()
                page.locator("input[type=file]").set_input_files(
                    str(ROOT / "samples" / "mixed.json")
                )
                page.get_by_role("button", name="Analyze capture").click()
                expect(
                    page.get_by_role("heading", name="MongoDB connection failure")
                ).to_be_visible()
                expect(page.get_by_text("SOURCE EXCERPTS")).to_be_visible()
                expect(
                    page.get_by_role("heading", name="AI investigation")
                ).to_be_visible()
                page.screenshot(path=str(shot / "investigation.png"), full_page=True)
                with page.expect_download() as dl:
                    page.get_by_role("button", name="Export JSON report").click()
                assert dl.value.suggested_filename.endswith(".json")
                with page.expect_download() as txt:
                    page.get_by_role("button", name="Export text report").click()
                assert (
                    "MongoDB connection failure" in Path(txt.value.path()).read_text()
                )
                nav = page.get_by_role("navigation")
                nav.get_by_role("button", name="Log explorer").click()
                page.get_by_label("All levels").select_option("ERROR")
                page.get_by_label("Search events").fill("503")
                expect(page.locator("details")).to_have_count(1)
                page.locator("summary").click()
                expect(page.locator("pre")).to_contain_text("HTTP 503")
                nav.get_by_role("button", name="Knowledge base").click()
                page.get_by_label("Document title").fill("Browser runbook")
                page.get_by_label("Reference text").fill(
                    "Verify browser worker health."
                )
                page.get_by_role("button", name="Add to index").click()
                page.get_by_text("Browser runbook", exact=True).click()
                page.locator("details[open]").get_by_role(
                    "button", name="Delete source"
                ).click()
                expect(page.get_by_text("Browser runbook", exact=True)).to_have_count(0)
                nav.get_by_role("button", name="Settings").click()
                page.get_by_label("Appearance").select_option("contrast")
                page.get_by_role("button", name="Save settings").click()
                expect(page.locator("html")).to_have_attribute("data-theme", "contrast")
                page.get_by_role("button", name="Test connection").click()
                expect(page.get_by_text("Local engine available.")).to_be_visible()
                nav.get_by_role("button", name="History").click()
                page.get_by_label("Search investigations").fill("MongoDB")
                page.get_by_role("button", name="MongoDB connection failure").click()
                expect(
                    page.get_by_role("heading", name="Supporting events")
                ).to_be_visible()
                nav.get_by_role("button", name="History").click()
                page.get_by_label("Delete investigation").click()
                expect(page.get_by_text("No matching investigations.")).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                page.goto(base)
                expect(page.get_by_text("Sample capture", exact=True)).to_be_visible()
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                page.screenshot(path=str(shot / "mobile.png"), full_page=True)
                page.get_by_label("Open navigation").click()
                nav.get_by_role("button", name="Error analyzer").click()
                expect(
                    page.get_by_role("heading", name="Capture input")
                ).to_be_visible()
                assert not errors, errors
                print(
                    "PASS: desktop and mobile Chromium; upload, report, export, explorer, documents, settings, history, deletion and mobile navigation. Browser",
                    browser.version,
                )
                browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    exercise()
