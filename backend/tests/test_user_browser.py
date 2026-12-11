"""Chroma works in a new tab of the user's own browser (playwright_engine/user_browser.py).

The "user's browser" here is a throwaway headless Chromium with a DevTools port, its window a size of its own,
holding one tab of the "user" (and, in one test, a cookie that stands for their sign-in).
"""

from __future__ import annotations

import asyncio
import contextlib
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.async_api import async_playwright

from chromaswarm import frame
from chromaswarm.agents.planner import Section
from chromaswarm.build.runtime import LocalBuildRuntime
from chromaswarm.clone.motion_check import inspect_motion, summary
from chromaswarm.playwright_engine import user_browser as tabs
from chromaswarm.playwright_engine.swarm import SwarmOverlay

PAGE = """<!doctype html><meta charset=utf-8><title>Trang thử</title>
<style>body{margin:0;font:16px sans-serif} #b{position:absolute;left:1280px;top:820px;width:120px;height:48px}
#b:hover{background:rgb(255,0,0)} section{height:1200px}</style>
<section data-swarm-section=hero><h1>Xin chào</h1><button id=b>Theo dõi</button></section>
<script>b.onclick = () => { window.clicked = true; fetch('/clicked') }</script>"""


class Site(BaseHTTPRequestHandler):
    seen: list[tuple[str, str]] = []

    def do_GET(self):
        Site.seen.append((self.path, self.headers.get("Cookie") or ""))
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PAGE.encode())

    def log_message(self, *_):
        pass


@pytest.fixture
def site():
    Site.seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@contextlib.asynccontextmanager
async def users_chrome(monkeypatch):
    """Yields `observe()`: the user's own view of their browser (a second DevTools client)."""
    async with async_playwright() as pw:
        profile = tempfile.mkdtemp()
        proc = subprocess.Popen(
            [pw.chromium.executable_path, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
             "--no-first-run", "--no-default-browser-check", "--window-size=900,640", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = Path(profile, "DevToolsActivePort")
            for _ in range(200):
                if port_file.exists() and "\n" in port_file.read_text():
                    break
                time.sleep(0.05)
            port, path = port_file.read_text().split("\n")[:2]
            endpoint = f"ws://127.0.0.1:{port}{path}"
            monkeypatch.setenv("CHROMASWARM_BROWSER", endpoint)
            dialogs: list = []  # what the "user" sees: left up until they answer

            async def observe():
                browser = await pw.chromium.connect_over_cdp(endpoint, no_defaults=True)
                # A person leaves a dialog up; a second Playwright client without a listener would close it.
                browser.contexts[0].on("dialog", lambda dialog: dialogs.append(dialog))
                return browser, browser.contexts[0]

            observe.dialogs = dialogs
            yield observe
        finally:
            await tabs.user_browser.close()
            proc.terminate()
            proc.wait(10)
            shutil.rmtree(profile, ignore_errors=True)


def size(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])


def jpeg_width(data: bytes) -> int:
    i = 2
    while data[i + 1] not in (0xC0, 0xC2):
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return struct.unpack(">H", data[i + 7:i + 9])[0]


def test_a_chroma_tab_keeps_the_browsers_own_size_and_leaves_the_users_tab_alone(monkeypatch, site):
    async def run():
        async with users_chrome(monkeypatch) as observe:
            _, theirs = await observe()
            user_tab = theirs.pages[0]
            await user_tab.goto(site)

            page = await tabs.user_browser.open_tab()
            assert page is not None, tabs.user_browser.problem
            assert tabs.in_tab(page) and len(page.context.browser.contexts) == 1  # their context: a tab, no new window
            await page.goto(site)
            # nothing is emulated: the same size as the user's own tab, so no squeezed page and no blank strip
            own = await user_tab.evaluate("[innerWidth, innerHeight, devicePixelRatio]")
            assert await page.evaluate("[innerWidth, innerHeight, devicePixelRatio]") == own and own[0] != 1440
            assert await page.evaluate("visualViewport.scale") == 1
            assert size(await page.screenshot(scale="css")) == (own[0], own[1])
            wide = await page.evaluate("document.documentElement.scrollWidth")
            assert size(await page.screenshot(full_page=True, scale="css"))[0] == wide  # one image pixel per CSS pixel
            assert await page.evaluate("[innerWidth, innerHeight]") == own[:2]  # a screenshot resizes nothing

            # the swarm overlay is installed in Chroma's tab only, also after the user's tab navigates
            await SwarmOverlay.attach(page, instant=True)
            await user_tab.reload()
            assert await user_tab.evaluate("typeof window.__chromaSwarm") == "undefined"

            # a dialog in the user's tab stays for them to answer; one in Chroma's tab is closed
            assert await asyncio.wait_for(page.evaluate("confirm('của Chroma')"), 5) is False
            await user_tab.bring_to_front()  # the user switches to their tab (timers of a hidden one are slowed)
            await user_tab.evaluate("() => setTimeout(() => { window.answer = confirm('của người dùng') }, 20)")
            await asyncio.sleep(0.5)  # the dialog is up: the tab answers nothing until somebody closes it
            pending = asyncio.ensure_future(user_tab.evaluate("window.answer"))
            await asyncio.sleep(0.8)
            assert not pending.done()
            await observe.dialogs[-1].accept()  # the user answers it
            assert await asyncio.wait_for(pending, 5) is True

            connection = tabs.user_browser._browser
            await tabs.user_browser.close_tab(page)
            assert page.is_closed() and connection.is_connected()  # kept: the next tab needs no new Allow
            second = await tabs.user_browser.open_tab()
            assert second is not None and tabs.user_browser._browser is connection
            monkeypatch.setattr(tabs, "LINGER_S", 0.2)
            await tabs.user_browser.close_tab(second)
            await asyncio.sleep(0.8)
            assert tabs.user_browser._browser is None and not connection.is_connected()  # ...but not for ever
            again, context = await observe()
            assert [p.url for p in context.pages] == [site]
            await again.close()

    asyncio.run(run())


def test_no_browser_to_reach_is_reported_not_raised(monkeypatch):
    async def run():
        monkeypatch.setenv("CHROMASWARM_BROWSER", "ws://127.0.0.1:9/devtools/browser")
        assert await tabs.user_browser.open_tab() is None
        assert "chrome://inspect" in tabs.user_browser.note()
        monkeypatch.setenv("CHROMASWARM_BROWSER", "window")
        assert await tabs.user_browser.open_tab() is None and not tabs.hint()

    asyncio.run(run())
    tabs.user_browser.problem = ""


def test_chrome_is_reached_at_the_address_it_wrote_down(monkeypatch, tmp_path):
    port_file = tmp_path / "DevToolsActivePort"
    monkeypatch.setattr(tabs, "port_file", lambda: port_file)
    monkeypatch.setenv("CHROMASWARM_BROWSER", "chrome")
    assert tabs.endpoint() == "chrome"  # no file: Playwright reports that remote debugging is off
    port_file.write_text("9222\n/devtools/browser/abc-123\n")
    assert tabs.endpoint() == "ws://127.0.0.1:9222/devtools/browser/abc-123"
    monkeypatch.setenv("CHROMASWARM_BROWSER", "msedge")
    assert tabs.endpoint() == "msedge"
    # the two failures the user can act on are told apart (both messages name the port file in their log)
    off = Exception("Could not connect to chrome: DevToolsActivePort file not found at /x/DevToolsActivePort")
    waiting = Exception("Could not connect to chrome.\n - <ws preparing> reading /x/DevToolsActivePort\n - <ws connecting> ws://x")
    assert "chrome://inspect" in tabs.explain(off) and "Cho phép" in tabs.explain(waiting)
    refused = Exception("WebSocket error: ws://127.0.0.1:9222/devtools/browser/x 403 Forbidden\nConnection rejected\n<ws connecting>")
    assert "từ chối" in tabs.explain(refused)


def test_the_run_is_laid_out_at_the_size_of_the_users_browser_view(monkeypatch, site, tmp_path):
    async def run():
        async with users_chrome(monkeypatch) as observe:
            browser, theirs = await observe()
            own = tuple(await theirs.pages[0].evaluate("[innerWidth, innerHeight]"))
            await browser.close()
            size_ = await tabs.user_browser.view_size()
            assert size_ == own
            frame.use(size_)
            # the effect check measures at that size, in the tab as the browser sizes it
            report = await inspect_motion(site, {}, headed=True)
            assert report.controls and frame.viewport() == {"width": own[0], "height": own[1]}
            # Master QA tests the other widths in a hidden page: the tab is never resized
            runtime = LocalBuildRuntime(tmp_path, headed=True, speed=40, motion=False)
            s = runtime._s("s1")
            await runtime._open_window(s, "s1", site)
            s.url = site
            sizes: list = []
            await s.page.expose_function("__resized", lambda w: sizes.append(w))
            await s.page.add_init_script("addEventListener('resize', () => window.__resized([innerWidth, innerHeight]))")
            try:
                spec_type = SimpleNamespace(typography=None)
                result = await runtime.master_qa("s1", spec_type)
                assert [t.test for t in result.tests] == [1, 2, 3, 4]
                assert all(tuple(x) == own for x in sizes), sizes
                assert tuple(await s.page.evaluate("[innerWidth, innerHeight]")) == own
                assert s.page.url == site  # back on the built page after the clicks
                # numbers and photos come from a hidden page at the frame, whatever the user's window becomes
                async with runtime._reading(s) as view:
                    assert view.page is not s.page and not tabs.in_tab(view.page)
                    assert view.page.viewport_size == frame.viewport()
                s.base_url = site
                await runtime._ensure_page("s1")
                sections = [Section.model_construct(id="hero", name="Hero", motion=[])]
                boxes = {"hero": {"top": 0, "left": 0, "width": own[0], "height": 400}}
                compared = await runtime.compare("s1", site, sections, boxes, shots=tmp_path / "shots")
                assert [x["id"] for x in compared["sections"]] == ["hero"]
                # Chroma never resizes the tab: the width never changes (Chrome itself may move its infobar when a
                # second tab opens, which comes and goes with the height)
                assert all(x[0] == own[0] for x in sizes), sizes
                assert tuple(await s.page.evaluate("[innerWidth, innerHeight]")) == own
                shots = sorted((tmp_path / "shots").glob("*.jpg"))
                assert len(shots) == 2 and {jpeg_width(f.read_bytes()) for f in shots} == {own[0]}
            finally:
                await runtime.close("s1")
                frame.use(None)

    asyncio.run(run())


def test_effect_check_runs_in_a_tab_but_never_clicks_in_it(monkeypatch, site):
    async def run():
        async with users_chrome(monkeypatch) as observe:
            browser, theirs = await observe()
            await theirs.add_cookies([{"name": "who", "value": "signed-in", "url": site}])
            await browser.close()
            report = await inspect_motion(site, {"hero": {"top": 0, "height": 1200, "width": 1440}}, headed=True)
            assert report.browser_note == "" and report.controls
            opened = [cookie for path, cookie in Site.seen if path == "/"]
            assert any("signed-in" in c for c in opened)  # the page was read in the user's browser
            clicks = [cookie for path, cookie in Site.seen if path == "/clicked"]
            assert clicks and not any("signed-in" in c for c in clicks)  # ...the buttons pressed elsewhere
            assert any((c.get("action") or {}).get("kind") for c in report.controls)
            assert "cửa sổ riêng" not in summary(report)
            again, context = await observe()
            assert len(context.pages) == 1  # Chroma's tab is closed again
            await again.close()

    asyncio.run(run())


def test_the_build_page_is_a_tab_reopened_if_closed_and_handed_back(monkeypatch, site, tmp_path):
    async def run():
        async with users_chrome(monkeypatch):
            runtime = LocalBuildRuntime(tmp_path, headed=True, speed=20, motion=False)
            s = runtime._s("s1")
            await runtime._open_window(s, "s1", site)
            s.url = site
            try:
                first = s.page
                assert tabs.in_tab(first) and s.browser is None and runtime.browser_note("s1") == ""
                # an extension's errors and the hydration warnings it causes are not the build's
                await first.evaluate("() => { console.error('A tree hydrated but some attributes did not match');"
                                     " console.error('lỗi thật của trang') }")
                await first.wait_for_timeout(300)
                assert s.console_errors == ["lỗi thật của trang"]

                await first.close()
                await runtime._ensure_page("s1")
                assert s.page is not first and tabs.in_tab(s.page) and s.page.url == site

                await runtime.handover("s1", [{"label": "Xong", "value": {"choice": "done"}}])
                assert await s.page.evaluate("document.querySelector('chromaswarm-handover') !== null")
            finally:
                page = s.page
                await runtime.close("s1")
            assert page.is_closed()

    asyncio.run(run())


def test_chromas_own_window_follows_its_size_like_a_tab(monkeypatch, site, tmp_path):
    """When the user's browser cannot be reached, Chroma's own window has no fixed viewport either: maximising or
    resizing it reflows the page (no blank band beside a 1440px page). Nothing resizes it; the other widths and
    every number come from hidden pages at the frame, as with a tab."""
    async def run():
        monkeypatch.setenv("CHROMASWARM_BROWSER", "window")
        runtime = LocalBuildRuntime(tmp_path, headed=True, speed=40, motion=False)
        s = runtime._s("s1")
        s.pw = await async_playwright().start()
        # stands for the visible window Chroma launches (headless here), its window a size of its own
        s.browser = await s.pw.chromium.launch(headless=True, args=["--window-size=900,640"])
        await runtime._open_window(s, "s1", site)
        s.url = site
        try:
            assert not tabs.in_tab(s.page) and s.page.viewport_size is None and runtime._follows_window(s)
            own = tuple(await s.page.evaluate("[innerWidth, innerHeight]"))
            assert own[0] != frame.width()  # the window's width, not the frame's
            sizes: list = []
            await s.page.expose_function("__resized", lambda w: sizes.append(w))
            await s.page.add_init_script("addEventListener('resize', () => window.__resized([innerWidth, innerHeight]))")
            result = await runtime.master_qa("s1", SimpleNamespace(typography=None))
            assert [t.test for t in result.tests] == [1, 2, 3, 4]
            assert all(tuple(x) == own for x in sizes), sizes  # the breakpoints were tested out of sight
            assert s.page.viewport_size is None and tuple(await s.page.evaluate("[innerWidth, innerHeight]")) == own
            async with runtime._reading(s) as view:
                assert view.page is not s.page and view.page.viewport_size == frame.viewport()
            await runtime.handover("s1", [{"label": "Xong", "value": {"choice": "done"}}])
            assert s.page.viewport_size is None  # the same window is handed over: nothing to swap
        finally:
            await runtime.close("s1")

    asyncio.run(run())
