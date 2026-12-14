"""Measures that owe nothing to Chroma's own reader, engines or QA rules (docs/08_MODEL_BENCHMARK.md).

The conformance and Master QA scores of `harness` are Chroma's own: its reader writes the DESIGN.md and its rules
judge the page, so they cannot show that Chroma is better than another system. These can:

* SSIM (scikit-image, Wang et al. 2004) of the full-page screenshot against the reference's, at 1440 / 768 / 375;
* axe-core (Deque) accessibility violations on desktop and phone;
* Lighthouse (Google) performance, accessibility and best-practices, on a production build (`next build`).

They are measured once, on the page a system delivers, and are never sent back to a model to repair against.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import statistics
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter
from skimage.metrics import structural_similarity

WIDTHS = (1440, 768, 375)
HEIGHTS = {1440: 900, 768: 1024, 375: 812}
SCALE_TO = 720  # SSIM is computed on images at most this wide: whole pages at full size need gigabytes
CONTENT_VARIANCE = 25.0  # a 7x7 window whose grey levels vary more than this holds something (not flat ground)
MAX_HEIGHT = 30_000  # page px; beyond this a screenshot is cut (the same for reference and candidate)

AXE_VERSION = "4.14.1"
LIGHTHOUSE_VERSION = "12.8.2"  # 13.x needs Node 22.19+
LIGHTHOUSE_CATEGORIES = ("performance", "accessibility", "best-practices")


# ------------------------------------------------------------------ screenshots and SSIM

def shot_name(width: int) -> str:
    return f"full-{width}.png"


async def shoot(browser, url: str, out: Path, widths: tuple[int, ...] = WIDTHS) -> None:
    """One full-page screenshot per width, taken the same way for a reference and for a candidate: fresh page,
    scrolled through once (lazy and scroll-revealed content appears), animations held."""
    from chromaswarm.playwright_engine.style_dna_scraper import open_settled

    out.mkdir(parents=True, exist_ok=True)
    for width in widths:
        page = await browser.new_page(viewport={"width": width, "height": HEIGHTS.get(width, 900)})
        try:
            await open_settled(page, url)
            await page.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; scrollTo(0, 0); }")
            await page.wait_for_timeout(600)
            height = int(await page.evaluate("document.scrollingElement.scrollHeight"))
            clip = {"x": 0, "y": 0, "width": width, "height": min(height, MAX_HEIGHT)}
            await page.screenshot(path=str(out / shot_name(width)), full_page=True, clip=clip,
                                  animations="disabled", caret="hide", scale="css")
        finally:
            await page.close()


def _grey(source: Path | Image.Image, width: int) -> np.ndarray:
    img = source if isinstance(source, Image.Image) else Image.open(source)
    img = img.convert("L")
    if img.width != width:
        img = img.resize((width, max(1, round(img.height * width / img.width))), Image.Resampling.LANCZOS)
    return np.asarray(img, dtype=np.float32)


def _content(a: np.ndarray) -> np.ndarray:
    mean = uniform_filter(a, 7)
    return uniform_filter(a * a, 7) - mean * mean > CONTENT_VARIANCE


def ssim(reference: Path, candidate: Path | Image.Image) -> dict:
    """SSIM of the two pages from the top, over the height they share, times the share of the longer page that
    is (a missing or surplus stretch counts as 0). 0-1; `overlap` is the SSIM of the shared part alone.

    `content` is the same over the windows where either page shows something: on a mostly white page the flat
    ground agrees with anything, so an empty page scores nearly as high as a real one on plain SSIM."""
    with Image.open(reference) as img:
        width = min(SCALE_TO, img.width)
    a, b = _grey(reference, width), _grey(candidate, width)
    shared, longest = min(a.shape[0], b.shape[0]), max(a.shape[0], b.shape[0])
    if shared < 7:  # smaller than the SSIM window
        return {"ssim": 0.0, "content": 0.0, "overlap": 0.0, "height_ratio": 0.0}
    a, b = a[:shared], b[:shared]
    overlap, local = structural_similarity(a, b, data_range=255, full=True)
    overlap = float(overlap)
    mask = _content(a) | _content(b)
    content = float(local[mask].mean()) if mask.any() else overlap
    ratio = shared / longest
    return {"ssim": round(max(overlap, 0.0) * ratio, 4), "content": round(max(content, 0.0) * ratio, 4),
            "overlap": round(overlap, 4), "height_ratio": round(ratio, 4)}


def blank_floor(reference: Path) -> float:
    """What an empty white page of the same size scores: a mostly white reference gives a high SSIM for nothing."""
    with Image.open(reference) as img:
        blank = Image.new("L", img.size, 255)
    return ssim(reference, blank)["ssim"]


def compare_shots(ref_folder: Path, folder: Path) -> dict:
    out: dict = {}
    for width in WIDTHS:
        a, b = ref_folder / shot_name(width), folder / shot_name(width)
        if a.exists() and b.exists():
            s = ssim(a, b)
            out[f"ssim_{width}"] = s["ssim"]
            out[f"ssim_content_{width}"] = s["content"]
            out[f"height_ratio_{width}"] = s["height_ratio"]
            out[f"ssim_blank_{width}"] = blank_floor(a)
    values = [out[f"ssim_{w}"] for w in WIDTHS if f"ssim_{w}" in out]
    if values:
        out["ssim_mean"] = round(statistics.fmean(values), 4)
        out["ssim_content_mean"] = round(statistics.fmean(out[f"ssim_content_{w}"] for w in WIDTHS if f"ssim_content_{w}" in out), 4)
        out["ssim_blank_mean"] = round(statistics.fmean(out[f"ssim_blank_{w}"] for w in WIDTHS if f"ssim_blank_{w}" in out), 4)
    return out


# ------------------------------------------------------------------ tools (axe-core, Lighthouse)

def tools_dir(root: Path) -> Path:
    return root / "tools"


async def _run(*cmd: str, cwd: Path, env: dict | None = None, timeout: float = 600) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(*cmd, cwd=cwd, env=env, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE, start_new_session=True)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        _kill(proc)
        await proc.wait()
        return 1, "", f"timed out after {timeout:.0f}s: {' '.join(cmd[:3])}"
    return proc.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")


def _kill(proc, sig=signal.SIGKILL) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, sig)


async def ensure_tools(root: Path) -> Path:
    """axe-core and Lighthouse at pinned versions, installed once next to the benchmark."""
    folder = tools_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    package = json.dumps({"name": "chromaswarm-bench-tools", "private": True,
                          "dependencies": {"axe-core": AXE_VERSION, "lighthouse": LIGHTHOUSE_VERSION}}, indent=2) + "\n"
    path = folder / "package.json"
    if path.exists() and path.read_text(encoding="utf-8") == package and (folder / "node_modules" / "lighthouse").exists():
        return folder
    path.write_text(package, encoding="utf-8")
    code, out, err = await _run("npm", "install", "--no-audit", "--no-fund", cwd=folder)
    if code:
        path.unlink(missing_ok=True)
        raise RuntimeError(f"installing axe-core / Lighthouse failed:\n{(err or out)[-2000:]}")
    return folder


async def axe(browser, url: str, tools: Path, widths: tuple[int, ...] = (1440, 375)) -> dict:
    """axe-core's WCAG A/AA rules. A violation found at both widths counts once: rules by id, elements by
    rule + selector; `axe_serious` = elements of serious or critical violations."""
    source = (tools / "node_modules" / "axe-core" / "axe.min.js").read_text(encoding="utf-8")
    rules: dict[str, str] = {}
    nodes: dict[tuple[str, str], str] = {}
    for width in widths:
        page = await browser.new_page(viewport={"width": width, "height": HEIGHTS.get(width, 900)}, bypass_csp=True)
        try:
            await page.goto(url, wait_until="load", timeout=60000)
            await page.wait_for_timeout(500)
            await page.add_script_tag(content=source)
            result = await page.evaluate(
                "async () => await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}, resultTypes: ['violations']})")
        finally:
            await page.close()
        for v in result.get("violations", []):
            impact = v.get("impact") or "minor"
            rules[v["id"]] = impact
            for node in v.get("nodes", []):
                nodes[(v["id"], " ".join(str(t) for t in node.get("target", [])))] = impact
    return {"axe_rules": len(rules), "axe_nodes": len(nodes),
            "axe_serious": sum(i in ("serious", "critical") for i in nodes.values()),
            "axe_ids": sorted(rules)}


def lighthouse_scores(report: dict) -> dict[str, float]:
    """Category scores 0-100 of one Lighthouse JSON report (a category that could not be scored is left out)."""
    out = {}
    for key in LIGHTHOUSE_CATEGORIES:
        score = (report.get("categories", {}).get(key) or {}).get("score")
        if score is not None:
            out[f"lh_{key.replace('-', '_')}"] = round(score * 100, 1)
    return out


async def lighthouse(url: str, tools: Path, chrome: str, runs: int = 3) -> dict:
    """Median of `runs` audits (Lighthouse's performance score moves from run to run). Desktop preset."""
    cli = str(tools / "node_modules" / ".bin" / "lighthouse")
    results: list[dict] = []
    error = ""
    for _ in range(runs):
        code, out, err = await _run(
            cli, url, "--preset=desktop", "--output=json", "--output-path=stdout", "--quiet",
            f"--only-categories={','.join(LIGHTHOUSE_CATEGORIES)}", "--chrome-flags=--headless=new",
            cwd=tools, env={**os.environ, "CHROME_PATH": chrome}, timeout=180)
        try:
            results.append(lighthouse_scores(json.loads(out)))
        except json.JSONDecodeError:
            error = (err or out or f"exit {code}")[-300:]
    keys = {k for r in results for k in r}
    scores = {k: statistics.median(r[k] for r in results if k in r) for k in sorted(keys)}
    if not scores:
        return {"lh_error": error or "no score"}
    return {**scores, "lh_runs": len(results)}


# ------------------------------------------------------------------ production server

class ProdServer:
    """`next build` + `next start` of an app: Lighthouse numbers of `next dev` (unminified, with the dev
    overlay) say nothing about the page. `next dev` may keep running beside it (its output is .next/dev)."""

    def __init__(self, app: Path, port: int):
        self.app, self.port = app, port
        self.proc: asyncio.subprocess.Process | None = None

    async def __aenter__(self) -> str:
        env = {**os.environ, "NEXT_TELEMETRY_DISABLED": "1"}
        code, out, err = await _run("npx", "next", "build", cwd=self.app, env=env)
        if code:
            raise RuntimeError("next build failed:\n" + (err or out)[-1500:])
        self.proc = await asyncio.create_subprocess_exec(
            "npx", "next", "start", "-p", str(self.port), cwd=self.app, env=env,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        url = f"http://localhost:{self.port}/"
        for _ in range(120):
            if self.proc.returncode is not None:
                break
            with contextlib.suppress(OSError):
                _, writer = await asyncio.open_connection("localhost", self.port)
                writer.close()
                return url
            await asyncio.sleep(0.5)
        await self.__aexit__()
        raise TimeoutError("next start did not start")

    async def __aexit__(self, *_exc) -> None:
        if not self.proc or self.proc.returncode is not None:
            return
        _kill(self.proc, signal.SIGTERM)
        try:
            await asyncio.wait_for(self.proc.wait(), timeout=5)
        except TimeoutError:
            _kill(self.proc)


# ------------------------------------------------------------------ one page, everything

async def measure_url(browser, url: str, ref_folder: Path, out: Path, root: Path,
                      chrome: str = "", lighthouse_runs: int = 3) -> dict:
    """Every independent measure of a served page. A measure that fails is left out and named in
    `independent_errors` (never scored 0: the failure is the benchmark's, not the page's)."""
    result: dict = {}
    errors: list[str] = []
    try:
        await shoot(browser, url, out)
        result.update(compare_shots(ref_folder, out))
        if "ssim_mean" not in result:
            errors.append("ssim: the reference has no screenshots (run with --refresh-refs)")
    except Exception as e:  # noqa: BLE001
        errors.append(f"ssim: {type(e).__name__}: {e}")
    tools = None
    try:
        tools = await ensure_tools(root)
        result.update(await axe(browser, url, tools))
    except Exception as e:  # noqa: BLE001
        errors.append(f"axe: {type(e).__name__}: {e}")
    if tools and lighthouse_runs > 0:
        scores = await lighthouse(url, tools, chrome, lighthouse_runs)
        if "lh_error" in scores:
            errors.append(f"lighthouse: {scores.pop('lh_error')}")
        result.update(scores)
    if errors:
        result["independent_errors"] = [e[:400] for e in errors]
    return result


async def measure_app(browser, app: Path, route: str, ref_folder: Path, out: Path, root: Path,
                      chrome: str = "", lighthouse_runs: int = 3) -> dict:
    """The same for an app on disk: built for production, served, measured."""
    from chromaswarm.developer.workspace import free_port

    try:
        async with ProdServer(app, free_port(3201)) as base:
            url = base.rstrip("/") + (route if route != "/" else "/")
            return await measure_url(browser, url, ref_folder, out, root, chrome, lighthouse_runs)
    except (RuntimeError, TimeoutError) as e:
        return {"independent_errors": [str(e)[:400]]}
