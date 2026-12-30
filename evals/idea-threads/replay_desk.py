"""Offline Chromium replay. Run with the target Sheaf install and Python Playwright."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from sheaf_ai import __version__
from sheaf_ai.threads import desk
from sheaf_ai.threads.store import ThreadStore


@contextmanager
def _session(browser, store, *, demo=False):
    with desk.local_server(store, demo=demo) as (server, url):
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        errors = []
        page = browser.new_page(viewport={"width": 1120, "height": 940})
        try:
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(6000)
            page.goto(url)
            expect(page.locator("#discover")).to_be_enabled()
            yield page
            assert not errors, errors
        finally:
            page.close()
            server.shutdown()
            worker.join(timeout=5)


def _find(page, text):
    page.fill("#query", text)
    page.click("#discover")
    expect(page.locator("#resultInfo")).to_be_visible()


def _preview(page, output, name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if output:
        page.screenshot(path=output / f"{name}.png", full_page=True)


def _demo(browser, output):
    with TemporaryDirectory() as root:
        store = ThreadStore(Path(root))
        desk.seed(store)
        desk.seed_collection(store.root)
        with _session(browser, store, demo=True) as page:
            expect(page.locator("#quote")).to_contain_text("菜谱")
            page.click("#dismiss")
            page.click("#undo")
            page.click("#keep")
            expect(page.locator("#decision")).to_contain_text("立场未确认")
            page.click("#saved")
            expect(page.locator("#quote")).to_contain_text("菜谱")
            for text in ("点击量", "样本"):
                page.click("#next")
                expect(page.locator("#quote")).to_contain_text(text)
            page.click("#next")
            expect(page.locator("#resultInfo")).to_contain_text("没有找到")
            page.click("#expand")
            expect(page.locator("#quote")).to_contain_text("网页")
            _preview(page, output, "analogy")
            for width in [320, 390]:
                page.set_viewport_size({"width": width, "height": 844})
                _preview(page, output, f"analogy-{width}")
            page.click("#excerptOnly")
            expect(page.locator("#status")).to_contain_text("已摘录")
            _find(page, "最慢的那 1%")
            expect(page.locator("#matches blockquote")).to_contain_text("网页")
            assert len(store.export()) == 1  # Only the earlier cooking analogy.


def _persistent(browser, output):
    with TemporaryDirectory() as root:
        path = Path(root)
        desk.seed_collection(path)
        with _session(browser, ThreadStore(path)) as page:
            page.click("#libraryInfo summary")
            expect(page.locator("#libraryPath")).to_have_text(str(path.resolve()))
            page.click("#add")
            page.fill("#note", "尚未归类 <img src=x onerror=alert(1)>")
            page.click("#save")
            expect(page.locator("#editor")).to_be_hidden()
            _find(page, desk._DELIVERY)
            expect(page.locator("#suggestion")).to_be_hidden()
            page.click("#expand")
            expect(page.locator("#resultInfo")).to_contain_text("没有找到")
            expect(page.locator("#keep")).to_contain_text("摘录并保留联系")
            page.click("#keep")
            expect(page.locator("#decision")).to_contain_text("立场未确认")
            _preview(page, output, "saved")
        with _session(browser, ThreadStore(path)) as page:
            for text in ("尚未归类", "最慢的那 1%"):
                _find(page, text)
                expect(page.locator("#matches blockquote")).to_contain_text(text)
                expect(page.locator("#matches img")).to_have_count(0)
                expect(page.locator("#expand")).to_be_visible()
            _preview(page, output, "reopened")
            page.fill("#query", desk._DELIVERY)
            page.click("#saved")
            expect(page.locator("#decision")).to_contain_text(desk._DELIVERY)
            _find(page, "单独保留")
            expect(page.locator("#matches .match")).to_have_count(0)
            page.click("#expand")
            page.click("#matches .excerptOnly")
            expect(page.locator("#status")).to_contain_text("已摘录")
            _find(page, "单独保留")
            expect(page.locator("#matches blockquote")).to_contain_text("单独保留")
            (path / "raw" / "2026-11_demo.txt").unlink()
            _find(page, "最慢的那 1%")
            expect(page.locator("#partial")).to_be_visible()
            expect(page.locator("#matches .match")).to_have_count(0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    print(f"Sheaf {__version__} from {desk.__file__}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            _demo(browser, args.screenshots)
            _persistent(browser, args.screenshots)
        finally:
            browser.close()
    print("PASS: demo, narrow screens, both capture actions, restart, source loss")
