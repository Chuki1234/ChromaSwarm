"""B8-B10 runtime: owns the per-session resources the graph must not checkpoint
(workspace on disk, `next dev` process, Playwright browser + swarm overlay).

`BuildRuntime` is the interface the graph nodes call; `LocalBuildRuntime` is
the real implementation. Tests inject a fake with the same methods.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlparse
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol
from urllib.parse import urlsplit

from playwright.async_api import Browser, Page, Playwright, async_playwright
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout
from pydantic import BaseModel

from chromaswarm import frame
from chromaswarm.agents.planner import Section
from chromaswarm.attachments import AttachmentStore
from chromaswarm.design.dept import TokenChange, TokenFile, fix_contrast, repair
from chromaswarm.developer.content import PageCopy, copy_for
from chromaswarm.developer.order import order_file
from chromaswarm.developer.site import SiteInfo, site_file
from chromaswarm.developer.source_assets import ASSET_ROUTE
from chromaswarm.developer.nextjs import routes_file
from chromaswarm.developer.nextjs import (WorkspaceFile, content_file, heal_file, images_file, match_file, motion_file,
                                         page_file, render_section, scaffold, skeleton, style_file, style_pages,
                                         wireframe_file)
from chromaswarm.clone import components as cmp
from chromaswarm.clone import motion as motion_probe
from chromaswarm.clone.motion_check import build_report as motion_report
from chromaswarm.clone.reader import analyse as analyse_reference
from chromaswarm.playwright_engine.style_dna_scraper import SETTLE_JS
from chromaswarm.mcp_motion.client import MotionEffect, build_effects
from chromaswarm.mcp_motion.server import pick_effect
from chromaswarm.developer.workspace import STYLE_PATH, TOKENS_PATH, DevServer, Workspace
from chromaswarm.playwright_engine import user_browser as tabs
from chromaswarm.engines.design_spec import DesignSpec
from chromaswarm.playwright_engine.swarm import Agent, ColorReading, Finding, SwarmOverlay, design_pass
from chromaswarm.clone.fidelity import Fidelity, score, snapshot_page
from chromaswarm.playwright_engine.style_dna_scraper import open_settled
from chromaswarm.qa.critic import Critique, critique
from chromaswarm.qa.master import QaReport, run_master_qa
from chromaswarm.state_machine.pipeline_state import Step

log = logging.getLogger(__name__)


class SectionCheck(BaseModel):
    section: str
    changes: list[TokenChange] = []
    open: list[Finding] = []
    # Clone factory: 1:1 match of this section's components before / after the crews tuned them.
    match_before: float | None = None
    match_after: float | None = None
    tuned: int = 0
    components: int = 0
    crews: list[str] = []


class IntegrationReport(BaseModel):
    missing: list[str] = []
    console_errors: list[str] = []
    open: list[Finding] = []
    network_warnings: list[dict] = []

    @property
    def ok(self) -> bool:
        return not self.missing and not self.console_errors


HandoverChoice = Callable[[str, dict], Awaitable[None]]


class BuildRuntime(Protocol):
    async def install_design_system(self, session: str, tokens_css: str, keep_existing: bool = False) -> None: ...
    async def start_app(self, session: str, project: str, spec: DesignSpec, route: str = "/") -> str: ...
    async def write_section(self, session: str, written: list[Section], copy: PageCopy,
                            page: str = "", route: str = "/") -> None: ...
    async def motion(self, session: str, section: Section, spec: DesignSpec, page: str = "") -> list[MotionEffect]: ...
    async def handover(self, session: str, options: list[dict]) -> None: ...
    async def check_section(self, session: str, section_id: str, spec: DesignSpec) -> SectionCheck: ...
    async def integrate(self, session: str, planned: list[str]) -> IntegrationReport: ...
    async def heal(self, session: str, rules: list[str], contrast: list[dict]) -> list[TokenChange]: ...
    async def master_qa(self, session: str, spec: DesignSpec, creative: bool = False) -> QaReport: ...
    # optional: async def critique(self, session: str, context: str = "") -> Critique | None
    # optional: async def fidelity(self, session: str, reference_url: str, shots: Path | None = None) -> Fidelity | None
    async def close(self, session: str) -> None: ...


_HYDRATION = "Hydration failed"  # React's hydration-mismatch error text


@dataclass
class _Session:
    workspace: Workspace
    server: DevServer
    pw: Playwright | None = None
    browser: Browser | None = None  # holds the build page when it is not a tab: Chroma's own window, or headless
    page: Page | None = None  # the build page the user watches
    url: str = ""
    browser_note: str = ""  # why the build runs in its own window instead of a tab (said once)
    overlay: SwarmOverlay | None = None
    console_errors: list[str] = field(default_factory=list)
    base_url: str | None = None
    route: str = "/"
    handed_over: bool = False
    # Template content per page: section id -> (section, its words), in page order (content/<page>.ts).
    content: dict[str, dict[str, tuple[Section, dict]]] = field(default_factory=dict)
    # Designer passes (Clone): wireframe (greys + skeleton copy) -> colour -> content. Photos wait for content.
    wireframe: bool = False
    source_snapshot: bool = False
    clone_mode: bool = False
    source_sections: list[str] = field(default_factory=list)  # the saved page's sections that are built
    source_missing: set[str] = field(default_factory=set)  # paths the original itself fails to serve
    source_backend_reads: set[str] = field(default_factory=set)  # observed GET endpoints, payloads excluded
    source_experience: dict = field(default_factory=dict)
    network_warnings: list[dict] = field(default_factory=list)
    source_url: str = ""  # the original page, which Master QA judges the saved copy against
    source_baseline: QaReport | None = None  # Master QA's findings on the original (read once)
    photos: list[str] = field(default_factory=list)
    # Clone: the reference's components / boxes per section (from B2) and match.css blocks per page+section.
    ref_components: dict[str, list[dict]] = field(default_factory=dict)
    ref_boxes: dict[str, dict] = field(default_factory=dict)
    ref_names: dict[str, str] = field(default_factory=dict)
    ref_page: str = ""
    match: dict[str, dict[str, dict[str, str]]] = field(default_factory=dict)
    shot_pages: dict[int, Page] = field(default_factory=dict)  # clean tabs for the section eye, by width
    checker: Browser | None = None  # hidden browser for checks; closed when the checks of a step pass
    fluid: bool = False  # Chroma's own visible window: no fixed viewport, it follows the window (like a user tab)
    page_bg: str | None = None


CREATE_ONLY = {"app/heal.css", "app/motion.css", "app/match.css", "app/style.css", "content/motion.ts"}  # accumulate across pages and heal loops


HANDOVER_BAR_JS = r"""(options) => {
  document.querySelector('chromaswarm-handover')?.remove();
  const host = document.createElement('chromaswarm-handover');
  const root = host.attachShadow({ mode: 'open' });
  root.innerHTML = `<style>
    :host { all: initial; }
    .bar { position: fixed; right: 24px; bottom: 24px; z-index: 2147483647; display: flex; flex-direction: column;
      gap: 8px; padding: 16px; border-radius: 12px; background: rgb(17 17 17 / .94); color: #fff;
      font: 500 13px/1.4 ui-sans-serif, system-ui, sans-serif; box-shadow: 0 8px 24px rgb(0 0 0 / .2); max-width: 320px; }
    p { margin: 0 0 4px; color: rgb(255 255 255 / .75); }
    button { min-height: 44px; padding: 10px 16px; border-radius: 8px; border: 1px solid rgb(255 255 255 / .25);
      background: transparent; color: #fff; font: inherit; text-align: left; cursor: pointer; }
    button:hover { background: rgb(255 255 255 / .1); }
    button:focus-visible { outline: 2px solid #F5B400; outline-offset: 2px; }
    button.primary { background: #F5B400; border-color: #F5B400; color: #111; }
    button.primary:hover { filter: brightness(1.08); }
    button:disabled { opacity: .5; cursor: default; }
    h2 { margin: 0; font-size: 15px; font-weight: 600; color: #fff; }
    textarea { min-height: 72px; padding: 10px 12px; border-radius: 8px; border: 1px solid rgb(255 255 255 / .35);
      background: rgb(255 255 255 / .06); color: #fff; font: inherit; resize: vertical; }
    textarea:focus-visible { outline: 2px solid #F5B400; outline-offset: 2px; }
    .status { color: #F5B400; }
  </style><div class="bar" role="region" aria-label="Bàn giao ChromaSwarm">
    <h2>Đã bàn giao trang</h2>
    <p>Dùng thử ngay tại đây, rồi chọn bước tiếp theo:</p></div>`;
  const bar = root.querySelector('.bar');
  const lock = (msg) => {
    bar.querySelectorAll('button, textarea').forEach(x => x.disabled = true);
    const s = document.createElement('p'); s.className = 'status'; s.setAttribute('role', 'status'); s.textContent = msg;
    bar.appendChild(s);
  };
  for (const o of options) {
    const b = document.createElement('button');
    b.textContent = o.label;
    if (o.primary) b.className = 'primary';
    if (o.feedback) {
      // Refine: the feedback is written right here, no need to switch to the Studio.
      b.onclick = () => {
        if (bar.querySelector('textarea')) return;
        const t = document.createElement('textarea');
        t.placeholder = o.placeholder || '';
        t.setAttribute('aria-label', o.label);
        const send = document.createElement('button');
        send.className = 'primary'; send.textContent = o.submit || 'OK';
        send.onclick = () => {
          const text = t.value.trim();
          if (!text) { t.focus(); return; }
          lock(o.sent || '');
          window.__chromaswarmChoice({ ...o.value, feedback: text });
        };
        b.after(t, send);
        t.focus();
      };
    } else {
      b.onclick = () => { lock(o.sent || ''); window.__chromaswarmChoice(o.value); };
    }
    bar.appendChild(b);
  }
  document.body.appendChild(host);
}"""


OUTLINE_JS = r"""() => {
  const line = (el, depth) => {
    const cls = [...el.classList].filter(c => !c.startsWith('swarm')).slice(0, 4).join('.');
    const kids = depth < 3 ? [...el.children].filter(k => !['SCRIPT', 'STYLE', 'svg', 'path'].includes(k.tagName)).slice(0, 6) : [];
    const me = '  '.repeat(depth) + el.tagName.toLowerCase() + (cls ? '.' + cls : '');
    return [me, ...kids.map(k => line(k, depth + 1))].join('\n');
  };
  return [...document.querySelectorAll('[data-swarm-section]')].map(sec => {
    const r = sec.getBoundingClientRect();
    return `## ${sec.dataset.swarmSection} (${Math.round(r.height)}px high)\n` + line(sec, 0).slice(0, 900);
  }).join('\n');
}"""


# For a section's own picture: sticky / fixed elements outside it (the header) are laid out in place,
# so they never cover the section the reviewer is judging.
UNSTICK_JS = r"""(id) => {
  const target = document.querySelector(`[data-swarm-section="${id}"]`);
  for (const el of document.querySelectorAll('body *')) {
    if (target && (target.contains(el) || el.contains(target))) continue;
    const pos = getComputedStyle(el).position;
    if (pos === 'sticky' || pos === 'fixed') el.style.setProperty('position', 'static', 'important');
  }
}"""


class LocalBuildRuntime:
    def __init__(self, root: Path, headed: bool = True, speed: float = 1.5, motion: bool = True):
        self.root = root
        self.headed = headed
        self.speed = speed
        self.motion_enabled = motion
        self.on_choice: HandoverChoice | None = None  # set by the server: B12 choice made in the browser window
        self._sessions: dict[str, _Session] = {}

    def _s(self, session: str) -> _Session:
        if session not in self._sessions:
            ws = Workspace(self.root / session / "app")
            self._sessions[session] = _Session(workspace=ws, server=DevServer(ws))
        return self._sessions[session]

    # -------------------------------------------------------------- B8
    async def install_design_system(self, session: str, tokens_css: str, keep_existing: bool = False) -> None:
        ws = self._s(session).workspace
        if keep_existing and (ws.root / TOKENS_PATH).exists():
            return  # heal loop: keep the Design department's earlier token repairs
        ws.write(Step.B8_DESIGN, WorkspaceFile(path=TOKENS_PATH, content=tokens_css))

    # -------------------------------------------------------------- B9
    def use_source_snapshot(self, session: str, snapshot: dict, sections: list[str]) -> None:
        """Import captured source DOM/assets directly; template/sample generation must not replace them."""
        s = self._s(session)
        source = self.root / session / "artifacts" / "source"
        if not (source / "index.html").is_file():
            raise ValueError("Không có bundle nguồn; cần đọc lại URL trước khi dựng.")
        for path in source.rglob("*"):
            if path.is_file() and not path.is_symlink():
                rel = path.relative_to(source).as_posix()  # clone/source.py: root/<path> keeps the original address
                to = "public/" + rel[len("root/"):] if rel.startswith("root/") else "public/reference/" + rel
                s.workspace.copy_file(Step.B9_DEVELOP, path, to)
        skipped = set(snapshot.get("sections", [])) - set(sections)
        if skipped:
            entry = s.workspace.root / "public/reference/index.html"
            css = "".join(f'[data-swarm-section={json.dumps(sid)}]{{display:none!important}}' for sid in skipped)
            s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path="public/reference/index.html",
                              content=entry.read_text().replace("</head>", f"<style>{css}</style></head>")))
        s.workspace.remove_file(Step.B9_DEVELOP, "app/page.tsx")
        s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path="app/reference/assets/[...path]/route.js", content=ASSET_ROUTE))
        s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path="app/route.ts", content='''import { readFile } from "node:fs/promises";
import { join } from "node:path";
export const dynamic = "force-dynamic";
export async function GET() {
  const html = await readFile(join(process.cwd(), "public/reference/index.html"), "utf8");
  return new Response(html, { headers: { "Content-Type": "text/html; charset=utf-8" } });
}
'''))
        s.source_snapshot, s.wireframe = True, False
        s.source_sections = [i for i in snapshot.get("sections", []) if i in sections]
        s.source_url, s.source_baseline = str(snapshot.get("url") or ""), None
        s.source_missing = {urlsplit(f["url"]).path for f in snapshot.get("failures", []) if str(f.get("url", "")).startswith("http")
                            and str(f.get("reason", "")).startswith("HTTP 4")}
        manifest_path = source / 'SOURCE_MANIFEST.json'
        manifest = json.loads(manifest_path.read_text()) if manifest_path.is_file() else snapshot
        s.source_backend_reads = set(manifest.get('backend_reads', []))
        s.source_experience = manifest.get('experience') or snapshot.get('experience') or {}

    async def start_app(self, session: str, project: str, spec: DesignSpec, route: str = "/",
                        photos: list[str] | None = None) -> str:
        s = self._s(session)
        s.clone_mode = spec.inputs.clone
        s.photos = list(photos or [])
        uploads = self.root / session / "uploads"  # the user's own photos (Clone B4), served from /images/
        if uploads.is_dir():
            for f in sorted(uploads.iterdir()):
                if f.is_file():
                    s.workspace.copy_file(Step.B9_DEVELOP, f, f"public/images/{f.name}")
        attached = AttachmentStore(self.root, session)
        for asset in attached.list():
            data = await asyncio.to_thread(attached.data, asset)
            s.workspace.write_bytes(Step.B9_DEVELOP, data, f"public/media/{asset.filename}")
        for f in scaffold(project, spec, [] if s.wireframe else photos):
            if f.path in CREATE_ONLY and (s.workspace.root / f.path).exists():
                continue
            s.workspace.write(Step.B9_DEVELOP, f)
        if s.wireframe:
            s.workspace.write(Step.B9_DEVELOP, wireframe_file(spec))
        s.route = route
        page_path = s.workspace.root / page_file([], route=route).path
        if not page_path.exists() and not s.source_snapshot:
            s.workspace.write(Step.B9_DEVELOP, page_file([], route=route))
        await s.workspace.install(Step.B9_DEVELOP)
        s.base_url = await s.server.start(Step.B9_DEVELOP)
        url = s.base_url.rstrip("/") + (route if route != "/" else "")
        if s.page is None or s.page.is_closed():
            await self._open_window(s, session, url)
        else:
            if self._follows_window(s):
                await s.page.bring_to_front()
            with contextlib.suppress(PlaywrightError):  # the dev server may be reloading the page: the goto below replaces it
                await s.page.evaluate("() => document.querySelector('chromaswarm-handover')?.remove()")
            await self._goto(s.page, url)
            assert s.overlay
            await s.overlay.resume()  # a new build after B12: the swarm comes back
        s.url = url
        s.handed_over = False
        return url

    @staticmethod
    async def _goto(page: Page, url: str) -> None:
        """Rewriting the scaffold makes the dev server reload the open tab, which aborts a navigation started at
        that moment (ERR_ABORTED): the same address is opened again once the reload is over."""
        for attempt in range(3):
            try:
                await page.goto(url)
                return
            except PlaywrightError as e:
                if attempt == 2 or "ERR_ABORTED" not in str(e) and "interrupted" not in str(e):
                    raise
                with contextlib.suppress(PlaywrightError):
                    await page.wait_for_load_state("load", timeout=15000)
                await asyncio.sleep(1)

    async def import_uploads(self, session: str, files: list[Path]) -> list[str]:
        """The user's uploaded photos and logo into public/images/; returns their paths in the app."""
        ws = self._s(session).workspace
        out = []
        for f in files:
            ws.copy_file(Step.B9_DEVELOP, f, f"public/images/{f.name}")
            out.append(f"/images/{f.name}")
        return out

    def has_session(self, session: str) -> bool:
        s = self._sessions.get(session)
        return bool(s and s.page)

    async def reopen(self, session: str, url: str, options: list[dict]) -> str | None:
        """After a backend restart, a handed-over page (B12) is served and shown again: same app on
        disk, same port when free, the handover buttons back in the window. Nothing is rewritten."""
        s = self._s(session)
        if s.page or not (s.workspace.root / "package.json").is_file():
            return None
        captured = s.workspace.root / 'public/reference/SOURCE_MANIFEST.json'
        if captured.is_file():
            manifest = json.loads(captured.read_text())
            s.source_snapshot = s.clone_mode = True
            s.source_url = manifest.get('url','')
            s.source_sections = manifest.get('sections',[])
            s.source_experience = manifest.get('experience',{})
            s.source_backend_reads = set(manifest.get('backend_reads',[]))
        target = urlparse(url)
        s.route = target.path or "/"
        await s.workspace.install(Step.B9_DEVELOP)  # restarting the server the build step started
        s.base_url = await s.server.start(Step.B9_DEVELOP, port=target.port)
        new_url = s.base_url.rstrip("/") + (s.route if s.route != "/" else "")
        await self._open_window(s, session, new_url)  # the user's window: no build tab first
        await self.handover(session, options)
        return new_url

    async def _open_window(self, s: _Session, session: str, url: str) -> None:
        """The one page the user sees: a new tab in their own browser; a window of Chroma's own when that browser
        cannot be reached; headless when CHROMASWARM_HEADED=0. Whatever the user sees follows its window: a tab
        keeps the browser's size and Chroma's own window has no fixed viewport either, so maximising or resizing
        it is real responsive (Creative and Clone alike). Measurements, photos and the other breakpoints then
        come from hidden pages at the run's frame (`_reading`, the QA bench). Only a headless page is built at
        the frame itself."""
        if s.pw is None:
            s.pw = await async_playwright().start()
        page = await tabs.user_browser.open_tab() if self.headed else None
        in_tab = page is not None
        if page is None:
            if self.headed and tabs.enabled():
                s.browser_note = tabs.user_browser.note()
            if s.browser is None or not s.browser.is_connected():
                # A visible window that opens at the frame (the viewport + the browser frame), at the top-left of the screen
                from chromaswarm.clone.browser import launch_chromium
                launch = (lambda **opts: launch_chromium(s.pw,**opts)) if s.source_snapshot or s.clone_mode else s.pw.chromium.launch
                s.browser = await launch(
                    headless=not self.headed,
                    args=[f"--window-size={frame.width()},{frame.height() + 100}", "--window-position=0,0"] if self.headed else [])
            page = await (s.browser.new_page(no_viewport=True) if self.headed
                          else s.browser.new_page(viewport=frame.viewport()))
        s.page, s.url = page, url
        s.fluid = self.headed and not in_tab
        await self._listen(s, session, page, in_tab)
        await self._goto(page, url)
        s.overlay = await SwarmOverlay.attach(page, instant=not self.headed, speed=self.speed)

    async def _checker(self, s: _Session) -> Browser:
        """A hidden browser for every check (section shots, critic, fidelity): nothing pops up on screen,
        the user only ever sees the build / handover window."""
        if s.checker is None or not s.checker.is_connected():
            if s.pw is None:
                s.pw = await async_playwright().start()
            if s.source_snapshot or s.clone_mode:
                from chromaswarm.clone.browser import launch_chromium
                s.checker = await launch_chromium(s.pw,headless=True)
            else:
                s.checker = await s.pw.chromium.launch(headless=True)
        return s.checker

    async def release_checks(self, session: str) -> None:
        """A step's checks passed: close its hidden tabs and browser (they reopen if a later step needs them)."""
        s = self._sessions.get(session)
        if not s:
            return
        s.shot_pages.clear()
        if s.checker:
            with contextlib.suppress(Exception):
                await s.checker.close()
            s.checker = None

    async def _listen(self, s: _Session, session: str, page: Page, in_tab: bool = False) -> None:
        self._listen_errors(s, page, s.console_errors, in_tab=in_tab)
        await page.expose_binding("__chromaswarmChoice", lambda _src, value: self._choice(session, value))

    @staticmethod
    def _listen_errors(s: _Session, page: Page, found: list[str], *, in_tab: bool = False) -> None:
        optional_urls, critical_urls = set(), set()
        def response(r):
            if r.status < 400 or not s.source_snapshot:
                return
            request, kind = r.request, None
            if request.method != 'GET' or request.resource_type not in ('fetch', 'xhr'):
                critical_urls.add(r.url)
                return
            headers = request.headers
            if headers.get('next-router-prefetch') == '1' or headers.get('purpose') == 'prefetch' or headers.get('sec-purpose') == 'prefetch':
                kind = 'prefetch'
            elif (urlsplit(request.url).path in s.source_backend_reads
                  and urlsplit(request.url).netloc in (urlsplit(page.url).netloc, urlsplit(s.source_url).netloc)):
                kind = 'source-backend-read'
            if kind:
                optional_urls.add(r.url)
                warning = {'url':r.url, 'status':r.status, 'kind':kind,
                           'scope':'Frontend only; no source API payload/server exported. UI and runtime errors still checked.'}
                if warning not in s.network_warnings:
                    s.network_warnings.append(warning)
            else:
                critical_urls.add(r.url)
        def console(m) -> None:
            if m.type != "error" or _missing_there_too(s, m):
                return
            where = str((m.location or {}).get('url', ''))
            if m.text.startswith('Failed to load resource') and where in optional_urls and where not in critical_urls:
                return
            # The user's extensions run in their tabs: their errors, and the hydration warnings they cause by
            # editing the page, are not the build's. B10 reads those from a clean page (`integrate`).
            if in_tab and (_extension(str((m.location or {}).get("url", ""))) or "hydrat" in m.text.lower()):
                return
            found.append(m.text + (f' · {where}' if m.text.startswith('Failed to load resource') and where else ''))

        def page_error(e) -> None:
            if not (in_tab and _extension(str(getattr(e, "stack", "")))):
                found.append(str(e))

        page.on('response', response)
        page.on("console", console)
        page.on("pageerror", page_error)

    async def _ensure_page(self, session: str) -> _Session:
        """The user may close Chroma's tab at any time: open it again before working in it."""
        s = self._s(session)
        if s.page and s.url and s.page.is_closed():
            await self._open_window(s, session, s.url)
        return s

    @staticmethod
    def _follows_window(s: _Session) -> bool:
        """The page the user watches takes its size from their window (a tab of their browser, or Chroma's own
        window without a fixed viewport): it is never resized, and numbers come from hidden pages at the frame."""
        return bool(s.page) and (tabs.in_tab(s.page) or s.fluid)

    def browser_note(self, session: str) -> str:
        s = self._s(session)
        note, s.browser_note = s.browser_note, ""
        return note

    async def _clean_errors(self, s: _Session) -> list[str]:
        """Console errors of the built page in a browser without any extension."""
        page = await (await self._checker(s)).new_page(viewport=frame.viewport())
        found: list[str] = []
        self._listen_errors(s, page, found)
        try:
            await page.goto(s.url, wait_until="load", timeout=45000)
            with contextlib.suppress(Exception):
                await page.wait_for_load_state("networkidle", timeout=8000)
        finally:
            await page.close()
        return found

    async def _choice(self, session: str, value: Any) -> None:
        if self.on_choice and isinstance(value, dict):
            asyncio.get_running_loop().create_task(self.on_choice(session, value))

    async def write_section(self, session: str, written: list[Section], copy: PageCopy,
                            page: str = "", route: str = "/") -> None:
        s = self._s(session)
        if s.source_snapshot:
            return  # the original document already contains every source section, without regenerated copy
        section_copy = copy_for(written[-1].structure, [w.structure for w in written[:-1]], copy)
        # Words earlier sections of this page already show: a measured section picks other lines (no repeats).
        earlier = s.content.get(page, {})
        taken = [t for w in written[:-1] if w.id in earlier for t in _strings(earlier[w.id][1])]
        if taken:
            section_copy = section_copy.model_copy(update={"taken": taken})
        await self._scenes(session, written[-1])
        self._write_component(s, written[-1], section_copy, page, keep=[w.id for w in written])
        s.workspace.write(Step.B9_DEVELOP, page_file(written, page, route))
        if copy.order:  # the form the page's main button opens (developer/order.py)
            s.workspace.write(Step.B9_DEVELOP, order_file(copy.order))
            s.workspace.write(Step.B9_DEVELOP, routes_file(copy.routes))
            if copy.site:
                s.workspace.write(Step.B9_DEVELOP, site_file(SiteInfo(**copy.site)))

    async def _scenes(self, session: str, section: Section) -> None:
        """Clone, the user's own page: what its rebuilt 3D scenes need before the section is written — the
        captured files under public/3d/<id>/, the scene components, and `three` / Spline installed (only then)."""
        from chromaswarm.developer.scene3d import component_files, dependencies, scenes_needed
        kinds = scenes_needed([section])
        if not kinds:
            return
        s = self._s(session)
        captured = self.root / session / "artifacts" / "scene3d"
        for m in section.models:
            sid = str(m.get("id") or "")
            folder = captured / sid
            if m.get("mode") == "scene" and sid and re.fullmatch(r"[a-z0-9-]+", sid) and folder.is_dir():
                for f in sorted(folder.iterdir()):
                    if f.is_file():
                        s.workspace.copy_file(Step.B9_DEVELOP, f, f"public/3d/{sid}/{f.name}")
        for f in component_files(kinds):
            s.workspace.write(Step.B9_DEVELOP, f)
        deps, dev = dependencies(kinds)
        pkg_path = s.workspace.root / "package.json"
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
        missing = {k: v for k, v in deps.items() if k not in pkg.get("dependencies", {})}
        missing_dev = {k: v for k, v in dev.items() if k not in pkg.get("devDependencies", {})}
        if not missing and not missing_dev:
            return
        pkg.setdefault("dependencies", {}).update(missing)
        pkg.setdefault("devDependencies", {}).update(missing_dev)
        s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path="package.json", content=json.dumps(pkg, indent=2) + "\n"))
        proc = await asyncio.create_subprocess_exec(
            "npm", "install", "--prefer-offline", "--no-audit", "--no-fund", cwd=s.workspace.root,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await proc.communicate()
        if proc.returncode:
            log.warning("npm install for the 3D scenes failed: %s", out.decode(errors="replace")[-600:])

    def _write_component(self, s: _Session, section: Section, copy: PageCopy, page: str,
                         keep: list[str] | None = None) -> None:
        """Component + the page's content file (the section's words live there, editable as a template)."""
        words: dict = {}
        s.workspace.write(Step.B9_DEVELOP, render_section(section, copy, page, content=words))
        current = s.content.setdefault(page, {})
        current[section.id] = (section, words[section.id])
        if keep is not None:  # a refined page may have dropped sections: keep only the page's own, in order
            s.content[page] = current = {sid: current[sid] for sid in keep if sid in current}
        s.workspace.write(Step.B9_DEVELOP, self._content_file(s, page))

    def _content_file(self, s: _Session, page: str) -> WorkspaceFile:
        rows = list(s.content.get(page, {}).values())
        if s.wireframe:  # the real words are kept here and written by the content pass
            rows = [(sec, skeleton(words)) for sec, words in rows]
        return content_file(page, rows)

    # -------------------------------------------------------------- designer passes (Clone)
    def begin_wireframe(self, session: str) -> None:
        """The next build starts as a wireframe: greys, skeleton copy, no photos."""
        self._s(session).wireframe = True

    def wireframe_active(self, session: str) -> bool:
        return self._s(session).wireframe

    async def colour(self, session: str) -> None:
        """Colour pass: the design system's real palette replaces the greys (wireframe.css emptied)."""
        s = self._s(session)
        if s.overlay:
            await s.overlay.note(Agent.COLOR, "Tô màu: áp hệ màu DESIGN.md lên wireframe")
        s.workspace.write(Step.B9_DEVELOP, wireframe_file(None))

    async def fill_content(self, session: str) -> None:
        """Content pass: the words of every page and the photos go in."""
        s = self._s(session)
        if s.overlay:
            await s.overlay.note(Agent.TYPOGRAPHY, "Điền nội dung: chữ và ảnh")
        s.wireframe = False
        for page in s.content:
            s.workspace.write(Step.B9_DEVELOP, self._content_file(s, page))
        s.workspace.write(Step.B9_DEVELOP, images_file(s.photos))
        if s.page:
            # Every page's content changed at once: let the dev server finish recompiling, then start from a
            # clean load, so B10 never reads errors from a page caught between the old and the new modules.
            await asyncio.sleep(1.5)
            with contextlib.suppress(Exception):
                await s.page.reload(wait_until="load", timeout=30000)
                await s.page.wait_for_load_state("networkidle", timeout=15000)
            s.console_errors.clear()

    async def refresh_shared(self, session: str, section: Section, copy: PageCopy, pages: list[str]) -> None:
        """Re-render a shared section (the header) on pages built earlier, so their navigation
        links to the page being built now."""
        s = self._s(session)
        for page in pages:
            if not (s.workspace.root / "components" / "sections" / page).exists():
                continue
            if page in s.content:
                self._write_component(s, section, copy, page)
            else:  # page built before a backend restart: its content file is unknown here, keep words inline
                s.workspace.write(Step.B9_DEVELOP, render_section(section, copy, page))

    # -------------------------------------------------------------- B8.1
    async def motion(self, session: str, section: Section, spec: DesignSpec, page: str = "") -> list[MotionEffect]:
        """Motion & 2D/3D MCP Specialist: asks the Motion MCP server for the PLAN.md effect and
        appends the returned CSS to app/motion.css."""
        # The PLAN.md effect (Creative) plus every effect read from the reference (Clone).
        wanted = list(dict.fromkeys(e for e in [pick_effect(section.effect or ""), *section.motion] if e))
        if self._s(session).source_snapshot or not self.motion_enabled or not wanted:
            return []
        s = self._s(session)
        if s.overlay:
            await s.overlay.move(Agent.MOTION, f'[data-swarm-section="{section.id}"]')
            await s.overlay.note(Agent.MOTION, f"B8.1 · MCP build_effect({', '.join(wanted)})")
        # Clone: each effect with the parameters measured on the reference (duration, easing, distance...).
        effects = await build_effects([(e, section.id, section.motion_params.get(e, {})) for e in wanted],
                                      spec.motion_duration_ms, spec.motion_easing, page=page)
        current = s.workspace.read("app/motion.css") if (s.workspace.root / "app/motion.css").exists() else ""
        blocks = [b.strip("\n") for b in current.split("\n/* fx */\n")[1:]] if "/* fx */" in current else []
        for fx in effects:
            block = f"/* {page or 'index'} · {fx.section_id} · {fx.effect} */\n{fx.css}".strip("\n")
            if block not in blocks:
                blocks.append(block)
        s.workspace.write(Step.B9_DEVELOP, motion_file(["/* fx */\n" + b for b in blocks]))
        return effects

    # -------------------------------------------------------------- Clone: component factory
    def set_reference(self, session: str, components: dict[str, list[dict]], boxes: dict[str, dict],
                      names: dict[str, str] | None = None, page: str = "") -> None:
        """What the factory tunes to: the reference's smallest pieces per section (read at B2)."""
        s = self._s(session)
        s.ref_components, s.ref_boxes, s.ref_names, s.ref_page = components or {}, boxes or {}, names or {}, page
        page_bg = next((b.get("page") for b in (boxes or {}).values() if b.get("page")), None)
        if page_bg and page_bg != s.page_bg:  # the reference's own page colour behind every section
            s.page_bg = page_bg
            self._write_match(s)

    def _write_match(self, s: _Session) -> None:
        page = f"body {{ background: {s.page_bg}; }}\n" if s.page_bg else ""
        s.workspace.write(Step.B9_DEVELOP, match_file(page + cmp.render_rules(s.match)))

    async def sketch_check(self, session: str, ref_boxes: dict[str, dict], ref_comps: dict[str, list[dict]],
                           out_dir: Path, final: bool = False) -> dict | None:
        """B10, before the colour pass: the rebuild's wireframe measured and drawn the way the reference was
        sketched at B2; reference sketch | rebuild sketch per screen, and how much of each reference section's
        sketched area the rebuild covers."""
        s = await self._ensure_page(session)
        if not s.page:
            return None
        async with self._reading(s) as view:
            return await self._sketch_check(view, ref_boxes, ref_comps, out_dir, final)

    async def _sketch_check(self, s: _Session, ref_boxes: dict[str, dict], ref_comps: dict[str, list[dict]],
                            out_dir: Path, final: bool) -> dict:
        from chromaswarm.clone import sketch
        assert s.page
        with contextlib.suppress(Exception):
            await self._home(s, wait_until="load", timeout=30000)
        await self._at_top(s)
        built, boxes = await self._built_components(s)
        built_raw = {k: [c.model_dump() for c in v] for k, v in built.items()}
        result = sketch.compare_sketches(ref_boxes, ref_comps, boxes, built_raw)
        out_dir.mkdir(parents=True, exist_ok=True)
        ref_h = int(max((b.get("top", 0) + b.get("height", 0) for b in ref_boxes.values()), default=900))
        built_h = int(await s.page.evaluate("document.documentElement.scrollHeight"))
        ref_svg = sketch.draw(ref_boxes, ref_comps, ref_h)
        built_svg = sketch.draw(boxes, built_raw, built_h, title=f"Khớp sketch {result['score']:g}%")
        (out_dir / "built.svg").write_text(built_svg, encoding="utf-8")
        # What the eye sees too: the wireframe's screenshot against the reference's (B2), cell by cell.
        built_shot = await s.page.screenshot(full_page=True, type="jpeg", quality=70, scale="css")
        (out_dir / "built.jpg").write_bytes(built_shot)
        ref_shot_path = out_dir / "reference.jpg"
        ctx = await (await self._checker(s)).new_context(viewport=frame.viewport())
        try:
            page = await ctx.new_page()
            result["pairs"] = await sketch.sketch_pairs_built(page, ref_svg, built_svg, max(ref_h, built_h), out_dir,
                                                              "fbuilt" if final else "built")
            if ref_shot_path.is_file():
                ref_shot = ref_shot_path.read_bytes()
                work = await ctx.new_page()
                ref_cells, ref_px_h = await sketch.content_cells(work, ref_shot)
                built_cells, built_px_h = await sketch.content_cells(work, built_shot)
                px = sketch.compare_pixels(ref_cells, built_cells, ref_boxes, boxes)
                result["pixel_score"], result["pixel_sections"], result["missing"] = px["score"], px["sections"], px["missing"]
                framed = sketch.shot_with_frames(sketch._data_url(built_shot, "image/jpeg"), frame.width(), built_px_h, px["missing"],
                                                 f"Giống ảnh chụp {px['score']:g}%")
                result["shot_pairs"] = await sketch.shot_pairs(page, ref_shot, framed, max(ref_px_h, built_px_h), out_dir,
                                                               "fshot" if final else "shot")
        finally:
            await ctx.close()
        return result

    async def apply_design_fixes(self, session: str, fixes: dict[str, dict[str, dict[str, str]]]) -> int:
        """Master QA's self-heal from the DESIGN.md check: each differing component's measured style (size, weight,
        colour, fill, radius) written into match.css for its own selector. Colours are made readable with the least
        change (same hue, lightness moved) so the accessibility rules keep holding. Returns properties changed."""
        from chromaswarm.developer.measured import readable_variant
        s = self._s(session)
        if s.source_snapshot:
            return 0  # the saved original page is not restyled (and loads none of the app's stylesheets)
        changed = 0
        for sid, by_sel in fixes.items():
            scope = (f'[data-swarm-page="{s.ref_page}"] ' if s.ref_page else "") + f'[data-swarm-section="{sid}"]'
            rules: dict[str, dict[str, str]] = {}
            for sel, props in by_sel.items():
                if not cmp._SAFE_SEL.match(sel):
                    continue
                bg, large = props.get("_bg") or "#ffffff", bool(props.get("_large"))
                out = {k: v for k, v in props.items() if not k.startswith("_")}
                if "color" in out:
                    out["color"] = readable_variant(out["color"], out.get("background-color") or bg, large) or out.pop("color")
                if "background-color" in out and "color" not in out:
                    out.pop("background-color")  # a fill without knowing its label's colour could hide the label
                rules[f"{scope} {sel}"] = {k: v for k, v in out.items() if v}
            key = f"{s.ref_page}:{sid}"
            s.match[key], n = cmp.merge_rules(s.match.get(key, {}), rules)
            changed += n
        if changed:
            self._write_match(s)
            await asyncio.sleep(1.5)  # HMR applies match.css
        return changed

    async def measure_built(self, session: str) -> tuple[dict[str, list[dict]], dict[str, dict]] | None:
        """The rebuild's components per section (section-relative) and section boxes, as Master QA checks them."""
        s = await self._ensure_page(session)
        if not s.page:
            return None
        if s.source_snapshot:
            # A saved original page is read exactly the way the original was (same reader, same rules), so its
            # items are compared like with like; the build's own measure skips what the rebuild's pages hide.
            read = await analyse_reference(s.url)
            return read.components, read.boxes
        async with self._reading(s) as view:
            assert view.page
            with contextlib.suppress(Exception):
                await self._home(view, wait_until="load", timeout=30000)
            await self._at_top(view)
            built, boxes = await self._built_components(view)
        return {k: [c.model_dump() for c in v] for k, v in built.items()}, boxes

    async def _at_top(self, s: _Session) -> None:
        """Measure from the top, standing still: a reload restores the old scroll, and a smooth-scrolling page
        would still be moving while its pieces are measured (every place off by the distance travelled). The page
        is scrolled through once first: a lazy picture never reached is blank in a measurement or photograph."""
        with contextlib.suppress(Exception):
            await s.page.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; }")
            await s.page.evaluate(SETTLE_JS)
        with contextlib.suppress(Exception):  # a picture that never arrives is reported as broken elsewhere
            await s.page.wait_for_function("() => [...document.images].every(i => i.complete)", timeout=8000)
        with contextlib.suppress(Exception):
            await s.page.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; scrollTo({top: 0, behavior: 'instant'}); }")
            await s.page.wait_for_timeout(400)

    @contextlib.asynccontextmanager
    async def _reading(self, s: _Session) -> AsyncIterator[_Session]:
        """The session as measurements and photographs read it. A tab of the user's browser may be resized at
        any time (and has its scroll bar, extensions, their sign-in), so in that case they come from a hidden
        page at the run's frame, like the reference's reading: both are then measured alike. Chroma's own window
        follows its size too (`_follows_window`) and is read the same way."""
        if not (s.url and self._follows_window(s)):
            yield s
            return
        page = await (await self._checker(s)).new_page(viewport=frame.viewport())
        try:
            await self._prepare_reference(s,page,s.url)
            with contextlib.suppress(Exception):
                await page.wait_for_load_state("networkidle", timeout=8000)
            view = replace(s, page=page)
            await self._sections_drawn(view)
            yield view
        finally:
            await page.close()

    async def _prepare_reference(self, s: _Session, page: Page, url: str):
        if not s.source_snapshot:
            await open_settled(page,url)
            return None
        from chromaswarm.clone.reference_page import open_reference
        ref=await open_reference(page,url,expected=s.source_experience.get('selected'),timeout=180)
        await ref.read(lambda:page.evaluate('() => true'))
        return ref

    async def _ready_build(self, s: _Session):
        if s.source_snapshot:
            from chromaswarm.clone.reference_page import ReferencePage
            ref=ReferencePage(s.page,expected=s.source_experience.get('selected'),timeout=180)
            await ref.ready()
            return ref
        return None

    async def _network_quiet(self, s: _Session) -> bool:
        """Continuous source video/polling is not document readiness. Asset/runtime QA still applies."""
        if not s.source_snapshot:
            await s.page.wait_for_load_state('networkidle')
            return True
        try:
            await s.page.wait_for_load_state('networkidle',timeout=1500)
            return True
        except PlaywrightTimeout:
            warning={'kind':'continuous-network','scope':'Global networkidle not reached; document, section, asset and visual gates remain required.'}
            if warning not in s.network_warnings:s.network_warnings.append(warning)
            return False

    async def _home(self, s: _Session, **options: Any) -> None:
        """The built page, freshly loaded. A click may have taken the tab to another address (a saved original
        page routes to its own other pages, which the rebuild does not have): then go back, not reload."""
        assert s.page
        if s.url and s.page.url.split("#")[0].rstrip("/") != s.url.split("#")[0].rstrip("/"):
            await s.page.goto(s.url, **options)
        else:
            await s.page.reload(**options)

    async def _sections_drawn(self, s: _Session, timeout_ms: int = 12000, page: Page | None = None) -> None:
        """A saved original page redraws itself with its own scripts: wait until its sections are marked again."""
        page = page or s.page
        if s.source_snapshot and page and s.source_sections:
            with contextlib.suppress(Exception):  # a section that never comes back is reported by what follows
                await page.wait_for_function(
                    "(ids) => ids.every(i => document.querySelector(`[data-swarm-section=\"${i}\"]`))",
                    arg=s.source_sections, timeout=timeout_ms)

    async def _marked(self, page: Page) -> set[str]:
        """The sections the page shows (their marks)."""
        return set(await page.evaluate(
            "() => [...document.querySelectorAll('[data-swarm-section]')].map(e => e.getAttribute('data-swarm-section'))"))

    async def _built_components(self, s: _Session) -> tuple[dict[str, list[cmp.Comp]], dict[str, dict]]:
        assert s.page
        await self._sections_drawn(s)
        raw = await s.page.evaluate(cmp.COMPONENTS_JS, {"boxes": [], "built": True, "limit": 260})
        return {k: cmp.comps(v) for k, v in raw["comps"].items()}, raw["boxes"]

    async def _factory(self, s: _Session, section_id: str, index: int) -> SectionCheck | None:
        """Section cursor -> crews (type / actions / media) -> one cursor per component. Each component is
        measured against its reference counterpart; the crews' differences are tuned into match.css, the
        section is measured again, and the workers merge back into the section cursor."""
        ref = cmp.comps(s.ref_components.get(section_id, []))
        ref_box = s.ref_boxes.get(section_id)
        if not ref or not ref_box or not s.overlay or not s.page:
            return None
        ov = s.overlay
        built, boxes = await self._built_components(s)
        mine, box = built.get(section_id, []), boxes.get(section_id)
        if not box:
            return None
        before, pairs = cmp.section_score(section_id, ref, mine, ref_box, box)
        sec_id = f"sec-{section_id}"
        name = s.ref_names.get(section_id, section_id)
        await ov.spawn(sec_id, f"S{index} · {name}", "#F5B400", Agent.LAYOUT.value, 26)
        await ov.fly_to(sec_id, f'[data-swarm-section="{section_id}"]')
        await ov.note(sec_id, f"{len(mine)} component · khớp {before.score:.0f}%")
        by_built = {p.built.i: p for p in pairs}
        crews_used: list[str] = []
        leaf_ids: dict[str, list[str]] = {}
        for crew, (label, color, kinds) in cmp.CREWS.items():
            members = [c for c in mine if c.kind in kinds]
            if not members:
                continue
            crew_id = f"crew-{section_id}-{crew}"
            crews_used.append(f"{label} ({len(members)})")
            await ov.spawn(crew_id, f"{label} · {len(members)}", color, sec_id, 20)
            await ov.fly_to(crew_id, f'[data-cs-comp="{section_id}:{members[0].i}"]')
            items = []
            for c in members:
                pair = by_built.get(c.i)
                note = (cmp.KIND_LABEL[c.kind] + (": " + ", ".join(pair.diffs[:2]) if pair and pair.diffs else
                                                  " ✓" if pair else ": không có ở trang mẫu"))
                items.append({"id": f"c-{section_id}-{c.i}", "label": cmp.KIND_LABEL[c.kind], "color": color, "from": crew_id,
                              "sel": f'[data-cs-comp="{section_id}:{c.i}"]', "note": note,
                              "ok": bool(pair and not pair.diffs)})
            await ov.crew(items)
            leaf_ids[crew_id] = [it["id"] for it in items]
        rules = cmp.tune_rules(section_id, pairs, s.ref_page)
        key = f"{s.ref_page}:{section_id}"
        s.match[key], tuned = cmp.merge_rules(s.match.get(key, {}), rules)
        after = before
        if tuned:
            await ov.note(sec_id, f"Tinh chỉnh {tuned} thuộc tính theo trang mẫu…")
            self._write_match(s)
            await asyncio.sleep(1.2)  # HMR applies match.css
            built, boxes = await self._built_components(s)
            if boxes.get(section_id):
                after, _ = cmp.section_score(section_id, ref, built.get(section_id, []), ref_box, boxes[section_id])
        for crew_id, ids in leaf_ids.items():
            await ov.merge(ids, crew_id)
        await ov.merge(list(leaf_ids), sec_id)
        await ov.note(sec_id, f"Khớp {before.score:.0f}% → {after.score:.0f}%")
        await asyncio.sleep(0.4)
        await ov.retire(sec_id)
        return SectionCheck(section=section_id, match_before=before.score, match_after=after.score, tuned=tuned,
                            components=len(mine), crews=crews_used)

    async def motion_js(self, session: str, page: str, section_id: str, effects: list[str]) -> list[str]:
        """GSAP / Three.js effects for a Creative section: listed in content/motion.ts, played by
        components/Motion.tsx. Returns the effects written."""
        from chromaswarm.developer.motion_js import motion_config, parse_config
        if not self.motion_enabled or not effects:
            return []
        s = self._s(session)
        path = "content/motion.ts"
        pages = parse_config(s.workspace.read(path)) if (s.workspace.root / path).exists() else {}
        pages.setdefault(page or "index", {})[section_id] = effects
        s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path=path, content=motion_config(pages)))
        if s.overlay:
            await s.overlay.move(Agent.MOTION, f'[data-swarm-section="{section_id}"]')
            await s.overlay.note(Agent.MOTION, f"B8.1 · GSAP / Three.js: {', '.join(effects)}")
        return effects

    async def _wait_for(self, s: _Session, selector: str, timeout_ms: int = 30000) -> bool:
        assert s.page
        with contextlib.suppress(Exception):
            await s.page.wait_for_selector(selector, timeout=timeout_ms, state="attached")
            return True
        return False

    async def check_section(self, session: str, section_id: str, spec: DesignSpec) -> SectionCheck:
        s = await self._ensure_page(session)
        if s.source_snapshot:
            async with self._reading(s) as view:
                built, boxes = await self._built_components(view)
            if section_id not in boxes:
                return SectionCheck(section=section_id)
            ref = cmp.comps(s.ref_components.get(section_id, []))
            score, _ = cmp.section_score(section_id, ref, built.get(section_id, []),
                                         s.ref_boxes.get(section_id, boxes[section_id]), boxes[section_id])
            return SectionCheck(section=section_id, match_before=score.score, match_after=score.score,
                                components=len(built.get(section_id, [])))
        assert s.overlay and s.page
        sel = f'[data-swarm-section="{section_id}"]'
        if not await self._wait_for(s, sel):  # HMR not landed yet: reload once
            await s.page.reload()
            await self._wait_for(s, sel, 15000)
        for attempt in range(3):
            try:
                report = (await design_pass(s.overlay, spec.typography, sections=[section_id])).sections[0]
                break
            except PlaywrightError as e:
                # Writing the next section rewrites the page's content file, and the dev server may do a
                # full reload while Design is still measuring: wait for the new page and measure again.
                if attempt == 2 or "context was destroyed" not in str(e) and "navigat" not in str(e):
                    raise
                with contextlib.suppress(Exception):
                    await s.page.wait_for_load_state("load", timeout=15000)
                await self._wait_for(s, sel, 15000)
        tokens = TokenFile(s.workspace.read(TOKENS_PATH))
        changes, leftover = repair(report, tokens)
        if changes:
            s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path=TOKENS_PATH, content=tokens.css))
            await s.overlay.note(Agent.COLOR, f"tokens.css: {', '.join(c.token for c in changes)}")
            await asyncio.sleep(1.0)  # HMR applies the stylesheet
            report = (await design_pass(s.overlay, spec.typography, sections=[section_id])).sections[0]
            leftover = report.findings
        with contextlib.suppress(PlaywrightError):  # the next section's write may reload the page meanwhile
            await s.overlay.clear()
        factory = None
        if s.ref_components.get(section_id):
            try:
                index = list(s.ref_boxes).index(section_id) + 1 if section_id in s.ref_boxes else 0
                factory = await self._factory(s, section_id, index)
            except PlaywrightError as e:  # the page reloaded under the crews (next section written): skip
                log.info("factory skipped for %s: %s", section_id, e)
            with contextlib.suppress(Exception):
                await s.overlay.clear()
        out = SectionCheck(section=section_id, changes=changes, open=leftover)
        if factory:
            out = out.model_copy(update=factory.model_dump(include={"match_before", "match_after", "tuned", "components", "crews"}))
        return out

    async def _wait_for_heal_css(self, s: _Session, tries: int = 6) -> None:
        """QA after a heal loop must judge the patched page: wait until the last heal rule is in the page's
        stylesheets (the dev server may still be recompiling heal.css), reloading between tries."""
        path = s.workspace.root / "app/heal.css"
        rules = [ln for ln in (path.read_text(encoding="utf-8").splitlines() if path.exists() else [])
                 if ln.strip() and not ln.startswith("/*")]
        if not rules or not s.page:
            return
        marker = rules[-1].split("{")[0].strip().split()[0][:60]  # e.g. [data-swarm-id="footer-newsletter-input"]
        probe = ("(m) => [...document.styleSheets].some(sh => { try { return [...sh.cssRules]"
                 ".some(r => r.cssText.includes(m)); } catch { return false; } })")
        for _ in range(tries):
            with contextlib.suppress(Exception):
                if await s.page.evaluate(probe, marker):
                    return
            await asyncio.sleep(1)
            with contextlib.suppress(Exception):
                await s.page.reload(wait_until="load", timeout=30000)
                await s.page.wait_for_load_state("networkidle", timeout=15000)
        log.warning("heal.css rule %s not in the page after %d tries", marker, tries)

    async def heal(self, session: str, rules: list[str], contrast: list[dict]) -> list[TokenChange]:
        """B9 after a failed B11: Developer writes heal.css, Design repairs contrast in tokens.css."""
        s = self._s(session)
        existing = s.workspace.read("app/heal.css").splitlines() if (s.workspace.root / "app/heal.css").exists() else []
        kept = [line for line in existing if line and not line.startswith("/*")]
        s.workspace.write(Step.B9_DEVELOP, heal_file(list(dict.fromkeys(kept + [r for rule in rules for r in rule.splitlines()]))))
        tokens = TokenFile(s.workspace.read(TOKENS_PATH))
        changes = [c for r in contrast if (c := fix_contrast(tokens, ColorReading(**r)))]
        if changes:
            s.workspace.write(Step.B9_DEVELOP, WorkspaceFile(path=TOKENS_PATH, content=tokens.css))
        return changes

    # -------------------------------------------------------------- B10
    async def integrate(self, session: str, planned: list[str]) -> IntegrationReport:
        s = await self._ensure_page(session)
        assert s.page and s.overlay
        s.console_errors.clear()
        s.network_warnings.clear()
        await self._home(s)
        await self._ready_build(s)
        await self._network_quiet(s)
        await self._sections_drawn(s)
        present = await s.page.evaluate(
            "() => [...document.querySelectorAll('[data-swarm-section]')].map(e => e.getAttribute('data-swarm-section'))")
        order_ok = [x for x in present if x in planned] == planned
        missing = [x for x in planned if x not in present] + ([] if order_ok else ["(thứ tự section sai)"])
        report = await design_pass(s.overlay, sections=planned)
        await s.overlay.clear()
        await s.page.evaluate("() => scrollTo(0, 0)")
        errors = list(s.console_errors)
        if tabs.in_tab(s.page):
            errors = list(dict.fromkeys(errors + await self._clean_errors(s)))
        elif any(_HYDRATION in e for e in errors):
            # A content file rewritten just before (content/order.ts turns the cart on) can reach the dev server's
            # SSR after the browser: a stale-module mismatch. Only a mismatch a fresh load still shows is real.
            again = await self._clean_errors(s)
            errors = [e for e in errors if _HYDRATION not in e] + [e for e in again if _HYDRATION in e]
        audit = self.root / session / 'artifacts' / 'NETWORK_DEPENDENCIES.json'
        audit.parent.mkdir(parents=True, exist_ok=True)
        audit.write_text(json.dumps({'warnings':s.network_warnings,'blocking_errors':errors},ensure_ascii=False,indent=2))
        return IntegrationReport(missing=missing, console_errors=errors, open=report.findings,
                                 network_warnings=list(s.network_warnings))

    # -------------------------------------------------------------- art director (stylist)
    async def outline(self, session: str) -> str:
        """Compact DOM outline of the page's sections (tags and classes, no text) for the art director."""
        s = self._s(session)
        if not s.page:
            return ""
        return await s.page.evaluate(OUTLINE_JS)

    async def write_style_layer(self, session: str, page: str, css: str, step: Step = Step.B10_INTEGRATE) -> None:
        s = self._s(session)
        current = s.workspace.read(STYLE_PATH) if (s.workspace.root / STYLE_PATH).exists() else ""
        pages = style_pages(current)
        pages[page or "index"] = css
        s.workspace.write(step, style_file(pages))
        if s.page:
            await asyncio.sleep(1.0)  # HMR applies the stylesheet

    # -------------------------------------------------------------- B9 eyes (qa/section_eye.py)
    async def section_shots(self, session: str, section_id: str, folder: Path, tag: str) -> dict | None:
        """The section alone at 1440 and 375, on clean tabs (no overlay, reduced motion), saved as JPEGs.
        Returns {"images": [desktop, mobile data URIs], "files": [names], "overflow": phone page wider than the screen}."""
        s = self._s(session)
        if not (s.page and s.base_url):
            return None
        url = s.base_url.rstrip("/") + (s.route if s.route != "/" else "")
        folder.mkdir(parents=True, exist_ok=True)
        out: dict = {"images": [], "files": [], "overflow": False}
        for width, height, name in ((1440, 900, "desktop"), (375, 812, "mobile")):
            page = s.shot_pages.get(width)
            if page is None or page.is_closed():
                page = await (await self._checker(s)).new_page(viewport={"width": width, "height": height},
                                                                reduced_motion="reduce")
                s.shot_pages[width] = page
            try:
                await page.goto(url, wait_until="load", timeout=45000)
                with contextlib.suppress(Exception):
                    await page.wait_for_load_state("networkidle", timeout=8000)
                await page.evaluate(UNSTICK_JS, section_id)
                el = page.locator(f'[data-swarm-section="{section_id}"]').first
                await el.scroll_into_view_if_needed(timeout=5000)
                await page.wait_for_timeout(400)
                data = await el.screenshot(type="jpeg", quality=72, timeout=15000)
            except Exception as e:  # noqa: BLE001 — looking never stops a build
                log.warning("section shot %s/%s failed: %s", section_id, name, e)
                return None
            file = f"{section_id}-{tag}-{name}.jpg"
            (folder / file).write_bytes(data)
            out["files"].append(file)
            out["images"].append("data:image/jpeg;base64," + base64.b64encode(data).decode())
            if width == 375:
                out["overflow"] = await page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
        return out

    # -------------------------------------------------------------- B11
    async def master_qa(self, session: str, spec: DesignSpec, creative: bool = False) -> QaReport:
        s = await self._ensure_page(session)
        assert s.page and s.overlay
        await self._home(s)
        await self._network_quiet(s)
        await self._ready_build(s)
        await self._wait_for_heal_css(s)
        await self._sections_drawn(s)
        s.console_errors.clear()
        bench = None
        if self._follows_window(s):  # the other widths are tested out of sight: the user's window keeps its size
            bench = await (await self._checker(s)).new_page(viewport=frame.viewport())
        try:
            if bench:
                await bench.goto(s.url, wait_until="load", timeout=45000)
                with contextlib.suppress(Exception):
                    await bench.wait_for_load_state("networkidle", timeout=8000)
                await self._sections_drawn(s, page=bench)
            report = await run_master_qa(s.page, s.overlay, spec.typography, errors=s.console_errors,
                                         instant=not self.headed, creative=creative,
                                         clone=bool(s.ref_components), bench=bench)
            if s.source_snapshot:
                report = await self._against_original(s, spec, report)
            return report
        finally:
            if bench:
                await bench.close()
            with contextlib.suppress(Exception):
                await self._home(s)  # leave the tab on the built page

    async def _hidden_qa(self, s: _Session, url: str, spec: DesignSpec, rebuilt: bool) -> QaReport:
        """Master QA on a hidden page at the run's frame (the original, or the copy under the same conditions)."""
        page = await (await self._checker(s)).new_page(viewport=frame.viewport())
        errors: list[str] = []
        self._listen_errors(s, page, errors)
        try:
            guard=await self._prepare_reference(s,page,url)
            if rebuilt:
                await self._sections_drawn(s, page=page)
            overlay = await SwarmOverlay.attach(page, instant=True)
            report=await run_master_qa(page, overlay, spec.typography, errors=errors, instant=True,
                                       clone=bool(s.ref_components))
            if guard:await guard.assert_same(guard.state)
            return report
        finally:
            await page.close()

    async def _against_original(self, s: _Session, spec: DesignSpec, report: QaReport) -> QaReport:
        """A saved original page keeps the original's design: only what the copy adds to the original's own
        findings counts, and nothing is patched. An original that cannot be audited leaves every finding in."""
        assert s.overlay
        original = s.source_baseline
        try:
            if not report.passed and original is None:
                await s.overlay.hud("Master Cursor · đang kiểm tra trang gốc để so sánh…")
                original = s.source_baseline = await self._hidden_qa(s, s.source_url, spec, rebuilt=False)
            judged = report.against(original or QaReport(tests=[]))
            if not judged.passed and original is not None:
                # What is left is checked once more on a hidden copy, under the original's conditions (the
                # visible tab has its scroll bar and extensions): it counts when both audits find it.
                judged = judged.confirmed_by((await self._hidden_qa(s, s.url, spec, rebuilt=True)).against(original))
        except Exception as e:  # noqa: BLE001
            log.warning("Master QA of the original %s failed: %s", s.source_url, e)
            judged = report.against(QaReport(tests=[]))
        with contextlib.suppress(Exception):
            await s.overlay.clear()
            await s.overlay.hud(f"Master Cursor · 100% PASSED — {len(judged.inherited)} điểm là của trang gốc" if judged.passed
                                else f"Master Cursor · {len(judged.failures)} lỗi do bản dựng")
        return judged

    async def critique(self, session: str, context: str = "") -> Critique | None:
        """Design critic on a clean tab: the build tab carries the swarm overlay, which must not be graded."""
        s = self._s(session)
        if not s.page:
            return None
        page = await (await self._checker(s)).new_page(viewport=frame.viewport())
        url = (s.base_url or s.page.url).rstrip("/") + (s.route if s.route != "/" else "")
        try:
            # The build tab may still be re-compiling (dev server HMR) and abort the first load: retry once.
            for attempt in (1, 2):
                try:
                    await page.goto(url, wait_until="load", timeout=45000)
                    await page.wait_for_load_state("networkidle", timeout=15000)
                    break
                except Exception as e:  # noqa: BLE001
                    if attempt == 2:
                        raise
                    log.info("critic page load retried after: %s", e)
                    await page.wait_for_timeout(2000)
            return await critique(page, context=context)
        except Exception as e:  # noqa: BLE001 — the critic never stops a build
            log.warning("critique failed: %s", e)
            return None
        finally:
            await page.close()

    async def visual_motion(self, session: str, reference_url: str, motion_report: dict | None = None) -> dict:
        """Isolated, anonymous render comparison; it never instruments or freezes the user's preview."""
        from chromaswarm.clone.visual_audit import audit_urls, render_report
        s = self._s(session)
        url = (s.base_url or (s.page.url if s.page else '')).rstrip('/') + (s.route if s.route != '/' else '')
        if not url:
            return {'status': 'unverified', 'targets': [], 'unverified': [{'reason': 'No preview URL'}]}
        out = self.root / session / 'artifacts' / 'visual-motion'
        motion = motion_report or {}
        hints = [t for t in motion.get('targets', []) if t.get('selector')]
        hints += [{**c, 'hover': True} for c in motion.get('controls', []) if c.get('selector') and c.get('changes')]
        hints = [{**h, 'measured_width': frame.width()} for h in hints]
        result = await audit_urls(reference_url, url, out, hints=hints,prepare=True,
                                  expected=s.source_experience.get('selected'),audit_budget_seconds=600)
        (out / 'VISUAL_MOTION.md').write_text(render_report(result), encoding='utf-8')
        return result

    async def native_experience(self, session: str, reference_url: str, *, boxes=(), round_number=0) -> dict:
        """B11 native evidence; newly discovered assets go to source, then graph rebuilds through B8-B10."""
        from chromaswarm.clone.experience_audit import audit_urls
        from chromaswarm.clone.source import merge_runtime_assets
        s = self._s(session)
        url = (s.base_url or (s.page.url if s.page else '')).rstrip('/') + (s.route if s.route!='/' else '')
        if not url:
            return {'status':'unverified','failures':[],'unverified':[{'reason':'No preview URL'}]}
        out = self.root / session / 'artifacts' / 'experience' / f'round-{round_number}'
        # Only our invisible build tab is released; the user's browser/preview is never frozen.
        if not self.headed and s.page and not s.page.is_closed():
            await s.page.close()
        await self.release_checks(session)
        async def collect(page):
            if not s.source_snapshot:
                return {'added':0,'files':[]}
            return await merge_runtime_assets(page,self.root/session/'artifacts/source')
        report = await audit_urls(reference_url,url,out,expected=s.source_experience.get('selected'),
                                 boxes=boxes,on_resources=collect,viewport=(frame.width(),frame.height()))
        report['artifact'] = f'experience/round-{round_number}'
        return report

    async def fidelity(self, session: str, reference_url: str, shots: Path | None = None) -> Fidelity | None:
        """Clone mode: read the reference and the rebuilt page with the same reader (clean tabs, no
        overlay) and score how close they are. `shots` also saves both full-page screenshots there."""
        s = self._s(session)
        if not s.page:
            return None
        url = (s.base_url or s.page.url).rstrip("/") + (s.route if s.route != "/" else "")
        checker = await self._checker(s)
        pages = [await checker.new_page(viewport=frame.viewport()) for _ in range(2)]
        try:
            snaps = []
            for page, target, name in zip(pages, (reference_url, url), ("original", "clone")):
                guard=await self._prepare_reference(s,page,target)
                if shots:
                    shots.mkdir(parents=True, exist_ok=True)
                    await page.screenshot(path=str(shots / f"{name}.png"), full_page=True)
                snaps.append(await snapshot_page(page))
                if guard:await guard.assert_same(guard.state)
            return score(*snaps)
        except Exception as e:  # noqa: BLE001 — measuring never stops a build
            log.warning("fidelity failed: %s", e)
            return None
        finally:
            for page in pages:
                await page.close()

    # -------------------------------------------------------------- B11 · Clone 1:1 acceptance
    async def _hide_overlay(self, page: Page, hidden: bool) -> None:
        with contextlib.suppress(Exception):
            await page.evaluate("(h) => { const o = document.querySelector('chromaswarm-overlay');"
                                " if (o) o.style.display = h ? 'none' : ''; }", hidden)

    async def _shot(self, page: Page, box: dict, path: Path) -> str | None:
        await self._hide_overlay(page, True)
        # Scroll-driven reveals keep everything below the viewport at opacity 0 in a full-page shot: show the
        # end state while photographing (removed right after).
        with contextlib.suppress(Exception):
            await page.add_style_tag(content="[data-swarm-section] *, [data-swarm-section] { animation: none !important; "
                                             "transition: none !important; } /* cs-shot */")
        try:
            clip = {"x": 0, "y": max(0, box["top"]), "width": frame.width(), "height": max(40, min(box["height"], 2400))}
            await page.screenshot(path=str(path), full_page=True, clip=clip, type="jpeg", quality=62, scale="css")
            return path.name
        except Exception as e:  # noqa: BLE001
            log.info("section shot failed: %s", e)
            return None
        finally:
            await self._hide_overlay(page, False)
            with contextlib.suppress(Exception):
                await page.evaluate("() => [...document.querySelectorAll('style')]"
                                    ".filter(x => x.textContent.includes('cs-shot')).forEach(x => x.remove())")

    async def _built_motion(self, s: _Session, url: str, boxes: dict[str, dict]) -> dict[str, list[str]]:
        """Effects the rebuilt page really has, found the same way as on the reference."""
        page = await (await self._checker(s)).new_page(viewport=frame.viewport())
        try:
            await page.goto(url, wait_until="load", timeout=45000)
            with contextlib.suppress(Exception):
                await page.wait_for_load_state("networkidle", timeout=8000)
            parallax: list[dict] = []
            with contextlib.suppress(Exception):
                await page.evaluate(motion_probe.PRE_JS)
                parallax = await page.evaluate(motion_probe.PARALLAX_JS)
            with contextlib.suppress(Exception):
                await page.evaluate(SETTLE_JS)
            post = await motion_probe.probe(page)
            return motion_report(boxes, [], post, parallax, 0, header=None).per_section
        except Exception as e:  # noqa: BLE001
            log.info("built motion check failed: %s", e)
            return {}
        finally:
            await page.close()

    async def compare(self, session: str, reference_url: str, sections: list[Section], ref_boxes: dict[str, dict],
                      page: str = "", shots: Path | None = None) -> dict | None:
        """Master cursor, section by section, in both pages at once: the rebuild (with its overlay) and
        the reference link (a second tab or window). Every reference component is paired with the rebuilt one;
        the Master visits each pair (red flag where they still differ), both sections are photographed for
        the side-by-side view, measurable differences are tuned into match.css."""
        s = await self._ensure_page(session)
        if not (s.page and s.overlay):
            return None
        url = (s.base_url or s.page.url).rstrip("/") + (s.route if s.route != "/" else "")
        names = {sec.id: sec.name for sec in sections}
        wanted = {sec.id: sec.motion for sec in sections}
        if shots:
            shots.mkdir(parents=True, exist_ok=True)
        # The reference next to the rebuild: another tab of the user's browser, or a second window. With tabs,
        # numbers and photos come from hidden pages (`_reading`); the tabs are where the Master is watched.
        ctx = None
        ref = await tabs.user_browser.open_tab() if tabs.in_tab(s.page) else None
        if ref is None and s.fluid and s.browser:  # Chroma's own window: the reference beside it, sized by its window
            ref = await s.browser.new_page(no_viewport=True)
        shown = ref is not None
        if ref is None:
            ctx = await (s.browser or await self._checker(s)).new_context(viewport=frame.viewport())
            ref = await ctx.new_page()
        ref_read = await (await self._checker(s)).new_page(viewport=frame.viewport()) if shown else ref
        try:
            source_guard=await self._prepare_reference(s,ref_read,reference_url)
            if shown:
                with contextlib.suppress(Exception):
                    await self._prepare_reference(s,ref,reference_url)
                await s.page.bring_to_front()
            ref_ov = None
            with contextlib.suppress(Exception):
                ref_ov = await SwarmOverlay.attach(ref, instant=not self.headed, speed=self.speed)
                await ref_ov.master(True)
                await ref_ov.hud("Trang mẫu (link gốc) · Master Cursor đối chiếu")
            keys = [sid for sid in names if sid in ref_boxes]
            asked = [{"key": k, **ref_boxes[k]} for k in keys]
            raw_ref = await cmp.measure_reference(ref_read, asked)
            if shown:
                with contextlib.suppress(Exception):  # marks the pieces the cursor will visit
                    await cmp.measure_reference(ref, asked)
            await self._home(s)
            with contextlib.suppress(Exception):
                await s.page.wait_for_load_state("networkidle", timeout=15000)
            await self._wait_for_heal_css(s)
            async with self._reading(s) as view:
                assert view.page
                await self._at_top(view)
                if s.source_snapshot:  # measured like the reference, inside the same boxes (see measure_built)
                    raw_built = await cmp.measure_reference(view.page, asked)
                    built = {k: cmp.comps(v) for k, v in raw_built["comps"].items()}
                    boxes = {k: v for k, v in raw_built["boxes"].items() if k in await self._marked(view.page)}
                else:
                    built, boxes = await self._built_components(view)
                photos: dict[str, str | None] = {}
                if shots:
                    for sid in keys:
                        if sid in boxes:
                            photos[sid] = await self._shot(view.page, boxes[sid], shots / f"{sid}-clone.jpg")
                if view is not s:
                    with contextlib.suppress(Exception):  # marks the pieces the cursor will visit
                        await (cmp.measure_reference(s.page, asked) if s.source_snapshot else self._built_components(s))
            effects = await self._built_motion(s, url, boxes)
            ov = s.overlay
            await ov.master(True)
            results: list[cmp.SectionCompare] = []
            tuned = 0
            for n, sid in enumerate(keys, 1):
                if sid not in boxes:
                    continue
                ref_c = cmp.comps(raw_ref["comps"].get(sid, []))
                ref_box = raw_ref["boxes"].get(sid) or ref_boxes[sid]  # widened to cover its pieces
                res, pairs = cmp.section_score(sid, ref_c, built.get(sid, []), ref_box, boxes[sid], names[sid])
                res.effects_missing = [e for e in wanted.get(sid, []) if e not in effects.get(sid, [])
                                       and e not in ("smooth-scroll", "sticky-blur")]
                await ov.hud(f"Nghiệm thu 1:1 · {n}/{len(keys)} · {names[sid]} · khớp {res.score:.0f}%")
                if shots:
                    res.built_image = photos.get(sid)
                    res.ref_image = await self._shot(ref_read, raw_ref["boxes"].get(sid, ref_boxes[sid]), shots / f"{sid}-ref.jpg")
                # Slow and thorough: differing pairs first, then the rest (capped per section).
                visit = sorted(pairs, key=lambda p: (not p.diffs, p.ref.y))[:12]
                for p in visit:
                    mark = "data-cs-ref" if s.source_snapshot else "data-cs-comp"
                    b_sel, r_sel = f'[{mark}="{sid}:{p.built.i}"]', f'[data-cs-ref="{sid}:{p.ref.i}"]'
                    moves = [ov.move(Agent.MASTER, b_sel)]
                    if ref_ov:
                        moves.append(ref_ov.move(Agent.MASTER, r_sel))
                    with contextlib.suppress(Exception):
                        await asyncio.gather(*moves)
                        if p.diffs:
                            label = f"{cmp.KIND_LABEL[p.ref.kind]}: " + ", ".join(p.diffs[:2])
                            await ov.flag(b_sel, label)
                            if ref_ov:
                                await ref_ov.flag(r_sel, "mẫu")
                        else:
                            await ov.pulse()
                rules = {} if s.source_snapshot else cmp.tune_rules(sid, pairs, page)  # a saved page is not restyled
                key = f"{page}:{sid}"
                s.match[key], changed = cmp.merge_rules(s.match.get(key, {}), rules)
                tuned += changed
                results.append(res)
                with contextlib.suppress(Exception):
                    await ov.clear("flag")
                    if ref_ov:
                        await ref_ov.clear("flag")
            if tuned:
                self._write_match(s)
            await ov.hud(None)
            await ov.master(False)
            if source_guard:
                await source_guard.assert_same(source_guard.state)
            total = cmp.page_score(results)
            return {"total": total, "sections": [r.model_dump() for r in results], "tuned": tuned}
        finally:
            if ctx:
                await ctx.close()
            else:
                await ref_read.close()
                if tabs.in_tab(ref):
                    await tabs.user_browser.close_tab(ref)
                else:  # the reference page beside Chroma's own window
                    with contextlib.suppress(Exception):
                        await ref.close()

    # -------------------------------------------------------------- B12
    async def handover(self, session: str, options: list[dict]) -> None:
        """Remove every AI overlay and give the page to the user, with the next-step buttons."""
        s = await self._ensure_page(session)
        if s.handed_over or not s.page or not s.overlay:
            return
        await s.overlay.clear()
        await s.overlay.handover()
        await self.release_checks(session)  # every check is done: no hidden tab outlives the handover
        await s.page.evaluate(HANDOVER_BAR_JS, options)
        await s.page.bring_to_front()
        s.handed_over = True

    async def close(self, session: str) -> None:
        s = self._sessions.pop(session, None)
        if not s:
            return
        if s.page:
            with contextlib.suppress(Exception):
                await tabs.user_browser.close_tab(s.page)
        for browser in (s.checker, s.browser):
            if browser:
                with contextlib.suppress(Exception):
                    await browser.close()
        if s.pw:
            with contextlib.suppress(Exception):
                await s.pw.stop()
        await s.server.stop()

    async def close_all(self) -> None:
        for sid in list(self._sessions):
            await self.close(sid)


def _missing_there_too(s: _Session, message: Any) -> bool:
    """A saved original page asking for a file the original cannot serve either: not the rebuild's error."""
    if not s.source_missing:
        return False
    where = str((message.location or {}).get("url", ""))
    return message.text.startswith("Failed to load resource") and urlsplit(where).path in s.source_missing


def _extension(where: str) -> bool:
    return "chrome-extension://" in where or "moz-extension://" in where


def _strings(value: Any) -> list[str]:
    """Every text in a section's content entry (nested lists / dicts)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for v in value.values() for t in _strings(v)]
    if isinstance(value, (list, tuple)):
        return [t for v in value for t in _strings(v)]
    return []
