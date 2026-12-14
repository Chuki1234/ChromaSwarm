"""The brief of one reference page, read once and cached so every model and every run sees the same thing.

The reading is rule-based (no model at all, like the Clone suite): the Clone pipeline runs to B7 for its
design.json and DESIGN.md, then the page is opened again for the full-page screenshot (tiles for the models,
original.png for the side-by-side image), the fidelity snapshot and the screenshot's content cells.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "workspaces" / "_bench"
WIDTH = 1440
TILE = 1600  # px of page per screenshot tile
MAX_TILES = 10  # taller pages get taller tiles (the models scale images down anyway)
LLM_ENV = ("CHROMASWARM_LLM_MODEL", "CHROMASWARM_LLM_MODEL_CODE", "CHROMASWARM_LLM_MODEL_VISION")


class SectionBrief(BaseModel):
    id: str
    name: str
    structure: str
    top: int
    height: int


class Ref(BaseModel):
    name: str
    url: str
    design: dict
    design_md: str
    sections: list[SectionBrief]
    snapshot: dict  # clone.fidelity.Snapshot of the reference
    cells: list[list[int]]  # screenshot content cells (clone.sketch), for compare_pixels
    page_height: int
    tiles: list[str]  # file names in the ref folder, top to bottom

    @property
    def boxes(self) -> dict[str, dict]:
        """Section frames in page px (a section the reader could not measure has top / height 0, never None)."""
        out = {}
        for s in self.design.get("sections", []):
            box = dict(s.get("box") or {})
            for k in ("top", "left", "height", "width"):
                box[k] = box.get(k) or 0
            out[s["id"]] = box
        return out


def ref_dir(name: str, root: Path = BENCH) -> Path:
    return root / "refs" / name


def load_ref(name: str, root: Path = BENCH) -> Ref | None:
    path = ref_dir(name, root) / "ref.json"
    return Ref.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


@contextlib.contextmanager
def no_models():
    """The reference is read without any model (no vision naming of gaps), so it favours no contestant, and
    without the attachment store (a benchmark reading has no chat files; Supabase is never asked)."""
    from chromaswarm import attachment_repository

    saved = {k: os.environ.get(k) for k in LLM_ENV}
    saved_repo = attachment_repository._repository
    for k in LLM_ENV:
        os.environ[k] = ""
    attachment_repository._repository = attachment_repository.MemoryAttachments()
    try:
        yield
    finally:
        attachment_repository._repository = saved_repo
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


async def read_design(site: dict, work: Path, build=None) -> tuple[dict, dict | None]:
    """design.json of a reference: the rule-based Clone pipeline up to the B7 approval. With `build` (a
    LocalBuildRuntime), the same pipeline goes on and builds the page (Chroma Clone as shipped, no model): the
    baseline then comes from the very reading the models get as their brief. Returns (design, build info)."""
    from chromaswarm.agents.consultant import RuleBasedConsultant
    from chromaswarm.state_machine.graph import Deps, PipelineRunner

    shutil.rmtree(work, ignore_errors=True)
    os.environ["CHROMASWARM_HEADED"] = "0"
    runner = PipelineRunner(Deps(artifacts_root=work, consultant=RuleBasedConsultant(), build=build))
    sid = site["name"]
    await runner.start(sid)
    await runner.answer(sid, "clone")
    snap = await runner.answer(sid, {"url": site["url"], "owned": False, "prompt": site.get("prompt", "")})
    for _ in range(4):  # what the reference cannot tell: the domain; a picture-led page asks for content
        q = snap.get("question") or {}
        if q.get("key") == "domain":
            snap = await runner.answer(sid, site.get("domain", "other"))
        elif q.get("key") == "clone_content":
            snap = await runner.answer(sid, {"images": [], "texts": {}})
        else:
            break
    p = snap["pipeline"]
    if p.step.value != "B7" or not (p.clone and p.clone.design):
        raise RuntimeError(f"{site['name']}: reading stopped at {p.step.value}: {snap.get('notice') or ''}")
    design = p.clone.design
    if build is None:
        return design, None
    import time
    t0 = time.monotonic()
    snap = await runner.answer(sid, {"approve": True})
    p = snap["pipeline"]
    return design, {"session": sid, "build_error": p.build_error, "seconds": round(time.monotonic() - t0),
                    "pipeline_verdict": (p.clone_verdict or {}).get("status"), "pipeline_pct": (p.clone_verdict or {}).get("pct")}


async def capture(url: str, out: Path) -> tuple[dict, list[list[int]], int, list[str]]:
    """Full-page screenshot (original.png + tiles), fidelity snapshot and content cells of the reference."""
    from playwright.async_api import async_playwright

    from chromaswarm.clone.fidelity import snapshot_page
    from chromaswarm.clone.sketch import content_cells
    from chromaswarm.playwright_engine.style_dna_scraper import open_settled

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page(viewport={"width": WIDTH, "height": 900})
            await open_settled(page, url)
            await page.evaluate("() => { document.documentElement.style.scrollBehavior = 'auto'; scrollTo(0, 0); }")
            await page.wait_for_timeout(400)
            snap = await snapshot_page(page)
            height = int(await page.evaluate("document.scrollingElement.scrollHeight"))
            await page.screenshot(path=str(out / "original.png"), full_page=True)
            jpeg = await page.screenshot(full_page=True, type="jpeg", quality=80)
            step = max(TILE, -(-height // MAX_TILES))
            tiles = []
            for n, top in enumerate(range(0, height, step), 1):
                name = f"tile-{n:02d}.jpg"
                await page.screenshot(path=str(out / name), full_page=True, type="jpeg", quality=80,
                                      clip={"x": 0, "y": top, "width": WIDTH, "height": min(step, height - top)})
                tiles.append(name)
            blank = await browser.new_page(viewport={"width": WIDTH, "height": 900})  # no page CSP in the way
            cells, _ = await content_cells(blank, jpeg)
            return snap.model_dump(mode="json"), sorted([c, r] for c, r in cells), height, tiles
        finally:
            await browser.close()


async def shoot_reference(url: str, out: Path) -> None:
    """full-<width>.png of the reference, taken exactly as a candidate's will be (bench/independent)."""
    from playwright.async_api import async_playwright

    from chromaswarm.bench.independent import shoot

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            await shoot(browser, url, out)
        finally:
            await browser.close()


def load_baseline(name: str, root: Path = BENCH) -> dict | None:
    path = ref_dir(name, root) / "baseline.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


async def score_baseline(build, info: dict, ref: Ref, out: Path, root: Path = BENCH,
                         lighthouse_runs: int = 3) -> dict:
    """Chroma Clone's own page, scored exactly like a model's (bench/harness), in a clean browser (no overlay)."""
    from playwright.async_api import async_playwright

    from chromaswarm.bench import harness, independent

    s = build._s(info["session"])
    url = (s.base_url or "").rstrip("/") + (s.route if s.route != "/" else "")
    result = {"built": False, "seconds": info.get("seconds", 0), "pipeline_verdict": info.get("pipeline_verdict"),
              "pipeline_pct": info.get("pipeline_pct"), "verdict": "failed"}
    if info.get("build_error") or not s.base_url:
        result["error"] = info.get("build_error") or "the build did not start"
        return result
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await browser.new_page(viewport={"width": WIDTH, "height": 900})
            await page.goto(url, wait_until="load", timeout=60000)
            scores = await harness.measure(page, ref, out, browser=browser)
            await harness.side_by_side(ref, out)
            scores.update(await harness.qa(page))
            scores.update(await independent.measure_app(browser, s.workspace.root, s.route, ref_dir(ref.name, root), out, root,
                                                        pw.chromium.executable_path, lighthouse_runs))
        finally:
            await browser.close()
    scores["verdict"] = harness.verdict({"pct": scores["conformance"], "passed": scores["conformance_items"][0],
                                         "total": scores["conformance_items"][1]}, scores["qa_passed"])
    return {**result, **scores, "built": True}


def has_shots(name: str, root: Path = BENCH) -> bool:
    """The screenshots the independent measures compare with (older cached readings have none)."""
    from chromaswarm.bench.independent import WIDTHS, shot_name
    return all((ref_dir(name, root) / shot_name(w)).exists() for w in WIDTHS)


async def prepare(site: dict, root: Path = BENCH, refresh: bool = False, baseline: bool = False,
                  lighthouse_runs: int = 3) -> Ref:
    """The cached brief, or a fresh reading of the site (with `baseline`: Chroma Clone's build of it, scored)."""
    if not refresh and (ref := load_ref(site["name"], root)) and has_shots(site["name"], root):
        return ref
    from chromaswarm.build.runtime import LocalBuildRuntime
    from chromaswarm.clone.design_extract import render

    out = ref_dir(site["name"], root)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    work = root / "refs" / "_work" / site["name"]
    build = LocalBuildRuntime(work, headed=False) if baseline else None
    try:
        with no_models():
            design, info = await read_design(site, work, build)
        snapshot, cells, height, tiles = await capture(site["url"], out)
        await shoot_reference(site["url"], out)
        sections = [SectionBrief(id=s["id"], name=s.get("name") or s["id"], structure=s.get("structure") or "",
                                 top=int((s.get("box") or {}).get("top") or 0), height=int((s.get("box") or {}).get("height") or 0))
                    for s in design.get("sections", [])]
        ref = Ref(name=site["name"], url=site["url"], design=design, design_md=render(design), sections=sections,
                  snapshot=snapshot, cells=cells, page_height=height, tiles=tiles)
        (out / "ref.json").write_text(ref.model_dump_json(), encoding="utf-8")
        (out / "DESIGN.md").write_text(ref.design_md, encoding="utf-8")
        (out / "design.json").write_text(json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8")
        if build is not None and info is not None:
            try:
                result = await score_baseline(build, info, ref, out / "baseline", root, lighthouse_runs)
            except Exception as e:  # noqa: BLE001 — the models' run goes on without this baseline
                result = {"built": False, "verdict": "failed", "error": f"{type(e).__name__}: {e}"}
            (out / "baseline.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        if build is not None:
            await build.close_all()
        shutil.rmtree(work, ignore_errors=True)  # its Next.js install alone is ~400MB
    return ref
