"""Drives the real interface in a real browser: uv run --group dev pytest -m browser

Uses installed Microsoft Edge or Chrome, so nothing is downloaded. The LLM is a local fake server.
"""

import os
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from ai_data_doctor.web.app import create_app

from .conftest import orders

pytestmark = pytest.mark.browser
SHOTS = os.environ.get("SCREENSHOT_DIR")
DAMAGED = orders(
    r2="S002; İzmir;102,50;03.04.2026",
    r3="S003;İST;103,50;04.04.2026",
    r5="S005;İzmir;N/A;06.04.2026",
    r7="S007;<img src=x onerror=alert(1)>;107,50;2026-04-08",
)


@pytest.fixture(scope="module")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as p:
        for channel in ("msedge", "chrome"):
            try:
                browser = p.chromium.launch(channel=channel)
                break
            except api.Error:
                continue
        else:
            pytest.skip("Microsoft Edge or Chrome is needed")
        yield browser
        browser.close()


@pytest.fixture
def open_app(browser, settings):
    running = []

    def start(width=1280, **changes):
        app = create_app(settings(**changes))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.02)
        port = server.servers[0].sockets[0].getsockname()[1]
        page = browser.new_page(viewport={"width": width, "height": 900}, accept_downloads=True)
        page.set_default_timeout(8000)
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on(
            "console",
            lambda m: (
                problems.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None
            ),
        )
        page.on("dialog", lambda d: d.accept())
        page.goto(f"http://127.0.0.1:{port}")
        running.append((server, thread, app, page, problems))
        return page

    yield start
    for server, thread, app, page, problems in running:
        page.close()
        server.should_exit = True
        thread.join(5)
        app.state.service.store.close()
        assert problems == []


def shot(page, name):
    if SHOTS:
        page.screenshot(path=Path(SHOTS) / f"{name}.png", full_page=True)


def no_side_scroll(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def upload(page, data=DAMAGED, name="orders.csv"):
    page.set_input_files("#file", {"name": name, "mimeType": "text/csv", "buffer": data})
    page.wait_for_selector("#score")


def test_upload_to_download_with_ai_review(open_app, llm, tmp_path):
    page = open_app()
    shot(page, "1_start")
    upload(page)
    shot(page, "2_findings")
    assert page.inner_text("#mode") == "Rules only"

    review = {
        "column": 1,
        "merges": [{"old": "İST", "meaning": "İstanbul", "relation": "abbreviation", "new": "İstanbul"}],
        "placeholders": [],
    }
    llm.calls(("review_categories", review | {"reason": "İST is a common short form of İstanbul."}))
    llm.calls(("finish", {"summary": "One city is written in two ways."}))
    page.click("text=Start AI review")
    page.wait_for_selector("dialog pre")
    shot(page, "3_privacy")
    page.click("#send")
    page.wait_for_selector("#mode:has-text('Rules and AI review')")
    page.wait_for_selector(".steps li")
    shot(page, "4_activity")

    page.click("#tab-findings")
    page.click("#approve-safe")
    page.wait_for_selector("text=Safe repairs applied")
    page.click("article[data-problem=category_variant] button:has-text('Approve')")
    page.wait_for_selector("text=Repair applied")
    page.click("#tab-results")
    page.wait_for_selector("text=The repaired file passed its check")
    shot(page, "5_results")
    with page.expect_download() as download:
        page.click("text=Download repaired file")
    text = Path(download.value.path()).read_text(encoding="utf-8")
    assert "S003;İstanbul;" in text and "S002;İzmir;" in text and "S005;İzmir;N/A;" in text
    page.click("#history button:has-text('Undo') >> nth=0")
    page.wait_for_selector("#history .tag:has-text('Undone')")
    page.click("#tab-columns")
    shot(page, "6_columns")
    no_side_scroll(page)


def test_rules_only_mode_is_clear(open_app):
    page = open_app(llm_api_key="")
    upload(page)
    assert "Rules-only mode" in page.inner_text("#ai")
    assert page.locator("text=Start AI review").count() == 0


def test_failed_review_is_explained(open_app, llm):
    page = open_app()
    upload(page)
    llm.error(429, "per day quota")
    page.click("text=Start AI review")
    page.click("#send")
    page.wait_for_selector("#mode:has-text('AI review did not finish')")
    assert "daily quota" in page.inner_text("#ai")


def test_workbook_repairs_are_locked(open_app):
    page = open_app()
    page.click("li:has-text('Product workbook') button")
    page.click("text=Check these sheets")
    page.wait_for_selector("#risks")
    assert page.locator("#approve-safe").is_disabled()
    shot(page, "7_locked")
    page.click("text=I accept these risks")
    page.wait_for_selector("#approve-safe:enabled")


def test_wrong_file_and_small_screen(open_app):
    page = open_app(width=375)
    no_side_scroll(page)
    page.set_input_files("#file", {"name": "a.csv", "mimeType": "text/csv", "buffer": b"a,b\n1,2,3\n"})
    page.wait_for_selector("#status.error")
    assert "3 values" in page.inner_text("#status")
    assert page.locator(".drop").is_visible()
    upload(page)
    no_side_scroll(page)
    shot(page, "8_mobile")
