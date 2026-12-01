"""Chroma works in a new tab of the user's own browser instead of opening a window of its own.

Playwright attaches to the running Chrome (`connect_over_cdp("chrome")`), which the user allows once at
chrome://inspect/#remote-debugging and confirms in Chrome each time Chroma connects. Only tabs Chroma
opens are ever driven or closed. The connection is kept for a while after the last of them closes
(`LINGER_S`), so one Allow covers a whole run: the effect check, the plan approval and the build.

A Chroma tab keeps the size the user's browser gives it: nothing is emulated, scaled or resized, so the page
looks exactly as it would on their device. Callers therefore never call `set_viewport_size` on it (that would
resize the user's window) and take screenshots with `scale="css"` (a high-density screen would otherwise give
two image pixels per CSS pixel). `view_size` tells the rest of a run what size that is (chromaswarm/frame.py).

`CHROMASWARM_BROWSER`: `chrome` (default), another Chromium channel or a DevTools URL, or `window` to keep
Chroma's own browser window.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
import weakref
from pathlib import Path
from typing import Any

from playwright.async_api import Browser, CDPSession, Dialog, Page, Playwright, async_playwright

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_MS = 120_000  # the user has to notice Chrome's prompt and press “Allow”
LINGER_S: float = 30 * 60  # how long the connection outlives Chroma's last tab (0 = drop it at once)
SETUP_URL = "chrome://inspect/#remote-debugging"


def target() -> str:
    return os.environ.get("CHROMASWARM_BROWSER", "").strip() or "chrome"


def enabled() -> bool:
    return target().lower() != "window"


def port_file() -> Path:
    """Where Chrome writes its port and browser address while remote debugging is on."""
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Google/Chrome/DevToolsActivePort"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data/DevToolsActivePort"
    return Path.home() / ".config/google-chrome/DevToolsActivePort"


def endpoint() -> str:
    """What to connect to. For Chrome, the exact address from its port file (Playwright's own channel lookup
    reads only the port); without the file the channel name goes through, and Playwright says it is missing."""
    name = target()
    if name != "chrome":
        return name
    with contextlib.suppress(OSError, ValueError):
        port, path = port_file().read_text(encoding="utf-8").split()[:2]
        if path.startswith("/devtools/"):
            return f"ws://127.0.0.1:{int(port)}{path}"
    return name


def hint(headed: bool = True) -> str:
    """Said before a step that opens a tab, so the permission prompt in Chrome does not go unnoticed."""
    if not (headed and enabled()):
        return ""
    return "Chroma sẽ mở tab mới trong Chrome của bạn: nếu Chrome hỏi cho phép gỡ lỗi từ xa, hãy bấm Cho phép (Allow)."


def explain(error: BaseException) -> str:
    text = str(error)
    if "file not found" in text or "ECONNREFUSED" in text:
        return (f"Chrome chưa bật gỡ lỗi từ xa (mở {SETUP_URL} và chọn “Allow remote debugging for this browser instance”; "
                "đã bật mà vẫn báo thế này thì chạy backend từ Terminal của bạn: tiến trình khác có thể không đọc được "
                "thư mục dữ liệu của Chrome)")
    if "403" in text or "Connection rejected" in text:
        return "Chrome từ chối kết nối (hộp thoại cho phép đã bị huỷ hoặc chặn)"
    if "Timeout" in text or "<ws connecting>" in text:  # the port is there, Chrome never accepted
        return "Chrome không phản hồi kịp (chưa bấm Cho phép, hoặc một tab đang mở hộp thoại chờ bạn trả lời)"
    return (text.strip().splitlines() or [type(error).__name__])[0][:160]


_tabs: weakref.WeakKeyDictionary[Page, CDPSession] = weakref.WeakKeyDictionary()


def in_tab(page: Any) -> bool:
    """Is this page a Chroma tab in the user's browser (not a window or headless page of Chroma's own)?"""
    try:
        return page in _tabs
    except TypeError:  # test doubles without weak references
        return False


class UserBrowser:
    """The single connection to the user's browser and the tabs Chroma opened there."""

    def __init__(self) -> None:
        self.problem = ""  # why the last tab could not be opened
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._open: set[Page] = set()
        self._lock: asyncio.Lock | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pending: set[asyncio.Task] = set()
        self._idle: asyncio.Task | None = None  # drops the unused connection when it runs out

    def _guard(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._loop is not loop:  # a new event loop (tests, a CLI run): the old connection died with its loop
            self._pw = self._browser = self._idle = None
            self._open = set()
            self._lock, self._loop = asyncio.Lock(), loop
        assert self._lock
        return self._lock

    def note(self) -> str:
        return (f"Không mở được tab trong Chrome của bạn: {self.problem}. Lần này Chroma dùng cửa sổ riêng."
                if self.problem else "")

    async def open_tab(self) -> Page | None:
        """A new tab, brought to the front, at the size the browser gives it. None when the browser cannot be
        reached (`problem` says why): the caller then opens its own window."""
        if not enabled():
            return None
        async with self._guard():
            self._stay()
            page: Page | None = None
            try:
                browser = await self._connect()
                page = await browser.contexts[0].new_page()  # the user's own profile: a tab, never a new window
                self._open.add(page)
                cdp = await page.context.new_cdp_session(page)
                _tabs[page] = cdp
                # A tab the user switches away from keeps animating, so timings and screenshots stay right.
                await cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
                await page.bring_to_front()
                page.on("close", self._closed)
                self.problem = ""
                return page
            except Exception as e:  # noqa: BLE001 — never stops a build: Chroma's own window is the fallback
                self.problem = explain(e)
                log.warning("no tab in the user's browser (%s): %s", target(), e)
                if page:
                    self._open.discard(page)
                    with contextlib.suppress(Exception):
                        await page.close()
                if not self._open:
                    await self._disconnect()  # a connection that cannot open a tab is of no use
                return None

    async def view_size(self) -> tuple[int, int] | None:
        """The size (CSS px) of a tab in the user's browser, as Chroma's tabs will have it. None when no tab opens."""
        page = await self.open_tab()
        if page is None:
            return None
        try:
            await asyncio.sleep(1.0)  # Chrome's "controlled by automated software" bar takes its place
            width, height = await page.evaluate("() => [innerWidth, innerHeight]")
            return (int(width), int(height)) if width >= 320 and height >= 320 else None
        finally:
            await self.close_tab(page)

    async def close_tab(self, page: Page) -> None:
        """Close a tab Chroma opened (anything else is left alone)."""
        if not in_tab(page):
            return
        with contextlib.suppress(Exception):
            await page.close()
        await self._release(page)

    async def close(self) -> None:
        """Close Chroma's tabs and disconnect now."""
        for page in list(self._open):
            await self.close_tab(page)
        async with self._guard():
            self._stay()
            await self._disconnect()

    def _stay(self) -> None:
        """Cancel the pending disconnect (the connection is wanted, or about to be dropped anyway)."""
        if self._idle:
            self._idle.cancel()
            self._idle = None

    async def _drop_later(self, after: float) -> None:
        await asyncio.sleep(after)
        async with self._guard():
            self._idle = None
            if not self._open:
                await self._disconnect()

    async def _connect(self) -> Browser:
        if self._browser and self._browser.is_connected():
            return self._browser
        await self._disconnect()
        self._pw = await async_playwright().start()
        # no_defaults: nothing of Playwright's (focus, media, download overrides) is applied to the user's tabs.
        self._browser = await self._pw.chromium.connect_over_cdp(endpoint(), no_defaults=True, timeout=CONNECT_TIMEOUT_MS)
        # Without a listener Playwright closes every dialog of every tab it sees, the user's own included.
        self._browser.contexts[0].on("dialog", self._dialog)
        return self._browser

    async def _disconnect(self) -> None:
        browser, pw = self._browser, self._pw
        self._browser = self._pw = None
        self._open = set()
        with contextlib.suppress(Exception):
            if browser:
                await browser.close()  # over CDP this only disconnects: the browser and its tabs stay
        with contextlib.suppress(Exception):
            if pw:
                await pw.stop()

    async def _release(self, page: Page) -> None:
        async with self._guard():
            if page in self._open:
                self._open.discard(page)
                if not self._open:
                    self._stay()
                    if LINGER_S > 0:
                        self._idle = asyncio.ensure_future(self._drop_later(LINGER_S))
                    else:
                        await self._disconnect()

    def _spawn(self, work) -> None:
        task = asyncio.ensure_future(work)
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    def _closed(self, page: Page) -> None:  # the user closed Chroma's tab
        if page in self._open:
            self._spawn(self._release(page))

    def _dialog(self, dialog: Dialog) -> None:
        if dialog.page not in self._open:
            return  # the user's own tab: they answer it
        answer = dialog.accept() if dialog.type == "beforeunload" else dialog.dismiss()

        async def settle() -> None:
            with contextlib.suppress(Exception):
                await answer

        self._spawn(settle())


user_browser = UserBrowser()
