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


async def read_design(site: dict, work: Path) -> dict:
    """design.json of a reference: the rule-based Clone pipeline up to the B7 approval (nothing is built)."""
    from chromaswarm.agents.consultant import RuleBasedConsultant
    from chromaswarm.state_machine.graph import Deps, PipelineRunner

    shutil.rmtree(work, ignore_errors=True)
    os.environ["CHROMASWARM_HEADED"] = "0"
    runner = PipelineRunner(Deps(artifacts_root=work, consultant=RuleBasedConsultant()))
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
    return p.clone.design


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


async def prepare(site: dict, root: Path = BENCH, refresh: bool = False) -> Ref:
    """The cached brief, or a fresh reading of the site."""
    if not refresh and (ref := load_ref(site["name"], root)):
        return ref
    from chromaswarm.clone.design_extract import render

    out = ref_dir(site["name"], root)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with no_models():
        design = await read_design(site, root / "refs" / "_work" / site["name"])
    snapshot, cells, height, tiles = await capture(site["url"], out)
    sections = [SectionBrief(id=s["id"], name=s.get("name") or s["id"], structure=s.get("structure") or "",
                             top=int((s.get("box") or {}).get("top") or 0), height=int((s.get("box") or {}).get("height") or 0))
                for s in design.get("sections", [])]
    ref = Ref(name=site["name"], url=site["url"], design=design, design_md=render(design), sections=sections,
              snapshot=snapshot, cells=cells, page_height=height, tiles=tiles)
    (out / "ref.json").write_text(ref.model_dump_json(), encoding="utf-8")
    (out / "DESIGN.md").write_text(ref.design_md, encoding="utf-8")
    (out / "design.json").write_text(json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(root / "refs" / "_work" / site["name"], ignore_errors=True)
    return ref
