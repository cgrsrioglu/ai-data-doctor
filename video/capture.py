"""Drives the real app in a real browser and saves the screens for the demo video.

    uv run --group dev python -m video.capture

It starts the app with an empty data folder, opens the synthetic sample files and uses the configured AI model.
Nothing is staged: if the AI review fails, the script stops.
"""

import json
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import Page, sync_playwright

from ai_data_doctor.config import Settings
from ai_data_doctor.web.app import create_app

WORK = Path(__file__).parent / ".work"
SIZE = {"width": 1120, "height": 630}  # Small, so that the text is large in the video.


class Recorder:
    def __init__(self, page: Page):
        self.page, self.scenes = page, []

    def shot(self, name: str, target: str | None = None, click: bool = False) -> None:
        """Saves the visible screen and the position of the element that the cursor will point at."""
        self.page.mouse.move(2, 2)
        self.page.wait_for_timeout(250)
        self.page.screenshot(path=WORK / f"{name}.png")
        box = self.page.locator(target).first.bounding_box() if target else None
        if box:
            box = {k: round(v, 1) for k, v in box.items()}
        self.scenes.append({"name": name, "target": box, "click": click})

    def scroll_to(self, selector: str, top: int = 90) -> None:
        self.page.locator(selector).first.evaluate(
            "(e, top) => scrollTo(0, e.getBoundingClientRect().top + scrollY - top)", top
        )

    def quiet(self) -> None:
        self.page.wait_for_selector("#status", state="hidden", timeout=15000)


def record(page: Page) -> list[dict]:
    r = Recorder(page)
    sample = "li:has-text('Siparişler') button"
    page.wait_for_selector(sample)
    r.shot("start", sample, click=True)
    page.click(sample)
    page.wait_for_selector("#score")
    r.shot("score", "#score")

    card = "article:has(.tag.safe)[data-problem=date_format]"
    r.scroll_to(card)
    r.shot("finding", f"{card} table")
    page.evaluate("scrollTo(0, 0)")
    start = "text=Start AI review"
    r.shot("ask", start, click=True)
    page.click(start)
    page.wait_for_selector("dialog pre")
    r.shot("privacy", "dialog fieldset")
    page.locator("#send").scroll_into_view_if_needed()
    r.shot("send", "#send", click=True)
    page.click("#send")
    page.wait_for_selector(".steps li:has-text('Tool')", timeout=60000)
    r.scroll_to("#ai")
    r.shot("working")
    page.wait_for_selector("#ai h2", timeout=180000)
    if page.inner_text("#mode") != "Rules and AI review":
        sys.exit(f"The AI review failed: {page.inner_text('#ai')}")
    page.wait_for_selector(".steps li:has-text('Tool')")
    r.quiet()
    r.scroll_to(".steps li:has-text('review categories')", 200)
    r.shot("steps", ".steps li:has-text('review categories') strong")

    page.click("#tab-findings")
    merge = "article:has(.tag.ai)[data-problem=category_variant]:has-text('İST')"
    r.scroll_to(merge)
    r.shot("merge", f"{merge} button.primary", click=True)
    page.locator(merge).first.locator("button.primary").click()
    page.wait_for_selector("text=Repair applied")
    r.quiet()
    r.scroll_to("#approve-safe", 200)
    r.shot("safe", "#approve-safe", click=True)
    page.click("#approve-safe")
    page.wait_for_selector("text=Safe repairs applied")
    r.quiet()
    page.evaluate("scrollTo(0, 0)")
    r.shot("improved", "#score")
    page.click("#tab-results")
    page.wait_for_selector("text=The repaired file passed its check")
    r.scroll_to("#check")
    r.shot("verified", "text=Download repaired file")

    comparison = "section:has(h2:text-is('Before and after'))"
    r.scroll_to(comparison, 20)
    r.shot("compare", f"{comparison} tbody tr:nth-child(3) .after")

    page.click("#home")
    book = "li:has-text('Product workbook') button"
    page.click(book)
    page.click("text=Check these sheets")
    page.wait_for_selector("#risks")
    r.shot("excel", "#risks h2")
    return r.scenes


def main() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    data = Path(tempfile.mkdtemp())
    app = create_app(Settings(app_data_dir=data))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport=SIZE, device_scale_factor=2, reduced_motion="reduce")
        page.set_default_timeout(15000)
        page.goto(f"http://127.0.0.1:{port}")
        scenes = record(page)
        browser.close()
    server.should_exit = True
    thread.join(5)
    app.state.service.store.close()
    shutil.rmtree(data, ignore_errors=True)
    (WORK / "scenes.json").write_text(json.dumps(scenes, indent=1), encoding="utf-8")
    print(f"{len(scenes)} screens saved in {WORK}")


if __name__ == "__main__":
    main()
