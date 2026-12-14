"""One shared Next.js app, one model page at a time, and the scores of each page.

Measurements are the Clone build's own (no model grades):
* conformance: clone/conformance.check — % of the reference DESIGN.md items the page matches;
* fidelity: clone/fidelity.score — the page read with the same reader as the reference, 0-100;
* pixel: clone/sketch.compare_pixels — content cells of both screenshots, per section;
* sections: the reference's section ids present, in order, as data-swarm-section;
* qa: qa/master.run_master_qa with the Clone profile (contrast, tap targets, focus, overflow at 4 widths…).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import signal
from pathlib import Path

from chromaswarm.bench.refs import BENCH, WIDTH, Ref, ref_dir

PLACEHOLDER_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300" preserveAspectRatio="none">'
                   '<rect width="400" height="300" fill="#d4d4d4"/><path d="M0 0L400 300M400 0L0 300" '
                   'stroke="#a3a3a3" stroke-width="2"/></svg>\n')
EMPTY_PAGE = 'import "./bench.css";\n\nexport default function Page() {\n  return <main />;\n}\n'
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def app_files() -> dict[str, str]:
    from chromaswarm.developer.nextjs import NEXT_VERSION, REACT_VERSION
    return {
        "package.json": json.dumps({
            "name": "chromaswarm-bench", "private": True, "scripts": {"dev": "next dev"},
            "dependencies": {"next": NEXT_VERSION, "react": REACT_VERSION, "react-dom": REACT_VERSION},
            "devDependencies": {"typescript": "^5", "@types/react": "^19", "@types/react-dom": "^19", "@types/node": "^20"},
        }, indent=2) + "\n",
        "tsconfig.json": json.dumps({
            "compilerOptions": {
                "target": "ES2020", "lib": ["dom", "dom.iterable", "esnext"], "allowJs": False, "skipLibCheck": True,
                "strict": False, "noEmit": True, "esModuleInterop": True, "module": "esnext", "moduleResolution": "bundler",
                "resolveJsonModule": True, "isolatedModules": True, "jsx": "react-jsx", "incremental": True,
                "plugins": [{"name": "next"}]},
            "include": ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts", ".next/dev/types/**/*.ts"],
            "exclude": ["node_modules"],
        }, indent=2) + "\n",
        "next.config.ts": ('import type { NextConfig } from "next";\n\n'
                           "const nextConfig: NextConfig = { turbopack: { root: __dirname }, devIndicators: false, agentRules: false, typescript: { ignoreBuildErrors: true } };\n\n"
                           "export default nextConfig;\n"),
        "app/layout.tsx": ('export const metadata = { title: "ChromaSwarm benchmark" };\n\n'
                           "export default function RootLayout({ children }: { children: React.ReactNode }) {\n"
                           '  return (\n    <html lang="en">\n      <body style={{ margin: 0 }}>{children}</body>\n    </html>\n  );\n}\n'),
        "public/placeholder.svg": PLACEHOLDER_SVG,
    }


async def ensure_app(app: Path) -> None:
    """The shared app on disk, with its packages installed once."""
    for path, content in app_files().items():
        target = app / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or target.read_text(encoding="utf-8") != content:
            target.write_text(content, encoding="utf-8")
    write_page(app, {"app/page.tsx": EMPTY_PAGE, "app/bench.css": ""})
    if (app / "node_modules" / "next").exists():
        return
    proc = await asyncio.create_subprocess_exec("npm", "install", "--prefer-offline", "--no-audit", "--no-fund", cwd=app,
                                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await proc.communicate()
    if proc.returncode:
        raise RuntimeError(f"npm install failed:\n{out.decode(errors='replace')[-2000:]}")


def write_page(app: Path, files: dict[str, str]) -> None:
    for path in ("app/page.tsx", "app/bench.css"):
        (app / path).write_text(files.get(path, ""), encoding="utf-8")


class NextDev:
    """`next dev` for the shared app, its output kept in a log so a compile error can be shown to the model."""

    def __init__(self, app: Path, port: int):
        self.app, self.port = app, port
        self.log = app / "next-dev.log"
        self.proc: asyncio.subprocess.Process | None = None

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}/"

    async def start(self, timeout: float = 120) -> None:
        handle = self.log.open("w")
        self.proc = await asyncio.create_subprocess_exec(
            "npx", "next", "dev", "-p", str(self.port), cwd=self.app, stdout=handle, stderr=asyncio.subprocess.STDOUT,
            start_new_session=True, env={**os.environ, "NEXT_TELEMETRY_DISABLED": "1"})
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            if self.proc.returncode is not None:
                raise RuntimeError("next dev exited during startup:\n" + self.tail(0)[-1500:])
            if "Ready" in self.tail(0) or "ready" in self.tail(0).lower():
                return
            await asyncio.sleep(0.5)
        raise TimeoutError("next dev did not start")

    def offset(self) -> int:
        return self.log.stat().st_size if self.log.exists() else 0

    def tail(self, since: int) -> str:
        if not self.log.exists():
            return ""
        with self.log.open("rb") as f:
            f.seek(since)
            return _ANSI.sub("", f.read().decode(errors="replace"))

    async def stop(self) -> None:
        if not self.proc or self.proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.proc.pid, signal.SIGTERM)
        try:
            await asyncio.wait_for(self.proc.wait(), timeout=5)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGKILL)


def error_text(log: str, body: str) -> str:
    """What broke, for the repair turn: the dev server's error lines, else the error page's text."""
    lines = [ln for ln in log.splitlines() if ln.strip() and not ln.lstrip().startswith(("GET ", "○", "✓"))]
    text = "\n".join(lines[-60:]).strip()
    return (text or body or "the page did not render (HTTP error)")[:4000]


async def load(page, dev: NextDev, since: int) -> tuple[bool, str]:
    """Open the page fresh; (works, error text). A compile or render error is an HTTP error in next dev."""
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        resp = await page.goto(dev.url, wait_until="load", timeout=120_000)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    status = resp.status if resp else 0
    await page.wait_for_timeout(800)
    if status >= 400:
        body = ""
        with contextlib.suppress(Exception):
            body = (await page.inner_text("body"))[:3000]
        return False, error_text(dev.tail(since), body)
    if errors:
        return False, "Runtime error in the browser:\n" + "\n".join(errors[:5])
    return True, ""


async def built_effects(browser, url: str, boxes: dict[str, dict]) -> dict[str, list[str]]:
    """Effects the page really has, per section, found the way the reference's were (and the way the Clone build
    checks its own rebuild, runtime._built_motion): a fresh tab, the probes run before the settle scroll."""
    from chromaswarm.clone import motion as motion_probe
    from chromaswarm.clone.motion_check import build_report
    from chromaswarm.playwright_engine.style_dna_scraper import SETTLE_JS

    page = await browser.new_page(viewport={"width": WIDTH, "height": 900})
    try:
        await page.goto(url, wait_until="load", timeout=60000)
        with contextlib.suppress(Exception):
            await page.wait_for_load_state("networkidle", timeout=8000)
        parallax: list[dict] = []
        with contextlib.suppress(Exception):
            await page.evaluate(motion_probe.PRE_JS)
            parallax = await page.evaluate(motion_probe.PARALLAX_JS)
        with contextlib.suppress(Exception):
            await page.evaluate(SETTLE_JS)
        post = await motion_probe.probe(page)
        return build_report(boxes, [], post, parallax, 0, header=None).per_section
    except Exception:  # noqa: BLE001 — no effect found is the conservative answer
        return {}
    finally:
        await page.close()


def missing_effects(design: dict, present: dict[str, list[str]]) -> dict[str, list[str]]:
    """Per section: the effects DESIGN.md lists (and the build knows how to make) that the page does not have."""
    from chromaswarm.clone.conformance import BUILT_EFFECTS
    return {s["id"]: [e["effect"] for e in s.get("effects", []) if e.get("effect") in BUILT_EFFECTS
                      and e["effect"] not in present.get(s["id"], [])]
            for s in design.get("sections", [])}


def verdict(conf: dict, qa_passed: bool) -> str:
    """The Clone verdict (clone/verdict.judge): every DESIGN.md item + Master QA = success; QA + ≥90% = close."""
    if conf.get("total") and conf.get("passed") == conf.get("total") and qa_passed:
        return "success"
    if qa_passed and float(conf.get("pct") or 0) >= 90:
        return "close"
    return "failed"


async def measure(page, ref: Ref, out: Path, browser=None) -> dict:
    """Every score of one rendered page (the page is open at the app's URL). With `browser`, the page's effects
    are checked too (DESIGN.md effect items fail when missing); without it they are not measured."""
    from chromaswarm.clone.components import COMPONENTS_JS
    from chromaswarm.clone.conformance import check
    from chromaswarm.clone.fidelity import Snapshot, score, snapshot_page
    from chromaswarm.clone.sketch import compare_pixels, content_cells
    from chromaswarm.playwright_engine.style_dna_scraper import open_settled

    url = page.url
    await open_settled(page, url)
    await page.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; scrollTo({top: 0, behavior: 'instant'}); }")
    await page.wait_for_timeout(400)
    raw = await page.evaluate(COMPONENTS_JS, {"boxes": [], "built": True, "limit": 260})
    built, boxes = raw["comps"], raw["boxes"]
    missing = missing_effects(ref.design, await built_effects(browser, url, boxes)) if browser is not None else {}
    conf = check(ref.design, built, boxes, missing)
    fid = score(Snapshot.model_validate(ref.snapshot), await snapshot_page(page))
    await page.screenshot(path=str(out / "clone.png"), full_page=True)
    shot = await page.screenshot(full_page=True, type="jpeg", quality=80)
    cells, _ = await content_cells(page, shot)
    pixel = compare_pixels({(c, r) for c, r in ref.cells}, cells, ref.boxes, boxes)
    ids = [s.id for s in ref.sections]
    order = await page.evaluate("() => [...document.querySelectorAll('[data-swarm-section]')].map(e => e.getAttribute('data-swarm-section'))")
    present = [i for i in ids if i in order]
    in_order = [i for i in order if i in ids] == present
    return {
        "conformance": conf["pct"], "conformance_items": [conf["passed"], conf["total"]],
        "conformance_sections": [{"id": s["id"], "passed": s["passed"], "total": s["total"], "failed": s["failed"][:40]}
                                 for s in conf["sections"]],
        "fidelity": fid.total, "fidelity_parts": fid.parts, "fidelity_notes": fid.notes,
        "pixel": pixel["score"], "sections_present": len(present), "sections_total": len(ids), "sections_in_order": in_order,
        "effects_missing": sum(len(v) for v in missing.values()), "effects_checked": browser is not None,
    }


def failed_items(scores: dict, limit: int = 160) -> list[str]:
    """What still differs from DESIGN.md, in words, section by section (for the next repair round)."""
    out = []
    for s in scores.get("conformance_sections", []):
        out += [f"[{s['id']}] {item}" for item in s.get("failed", [])]
    return out[:limit]


async def qa(page) -> dict:
    """Master QA (Clone profile) on the page as it is: accessibility and robustness, not likeness."""
    from chromaswarm.playwright_engine.swarm import SwarmOverlay
    from chromaswarm.qa.master import run_master_qa

    swarm = await SwarmOverlay.attach(page, instant=True)
    report = await run_master_qa(page, swarm, instant=True, clone=True)
    details = [f"{f'[{f.viewport}px] ' if f.viewport else ''}{f.rule}: {f.detail} ({f.selector})" for f in report.failures][:30]
    return {"qa_passed": report.passed, "qa_failures": len(report.failures), "qa_summary": report.summary(), "qa_details": details}


async def side_by_side(ref: Ref, out: Path) -> None:
    from chromaswarm.clone.suite import compare_image
    shutil.copyfile(ref_dir(ref.name) / "original.png", out / "original.png")
    await compare_image(out)


def bench_app(root: Path = BENCH) -> Path:
    return root / "app"


__all__ = ["NextDev", "ensure_app", "write_page", "load", "measure", "qa", "side_by_side", "bench_app", "WIDTH"]
