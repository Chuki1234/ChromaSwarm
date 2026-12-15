"""Clone mode: read a reference page into a ChromaSwarm plan.

* Structure (always): the page's top-level sections, each classified onto one of
  the Developer department's section structures, in the page's own order.
* Style (always): the existing Style DNA scraper (aggregates only) -> the 5 pillars
  (theme, layout, colour, density) and the fonts, when they ship Vietnamese.
* Content: headings, paragraphs, button labels, card items, FAQ pairs and image URLs per section.
* Consistency: recover bounded document replacements and verify the selected source experience before
  accepting measurements or the saved bundle. Source cookies and credentials are never exported.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from chromaswarm.clone.browser import launch_chromium
from playwright.async_api import async_playwright

from chromaswarm import frame
from pydantic import BaseModel

from chromaswarm.agents.planner import Interactive, Section
from chromaswarm.clone.fonts import FontSource, fallback_for, font_note, google_css_url, resolve_font_cached
from chromaswarm.engines.color import parse_css_color, to_hex
from chromaswarm.engines.palette import Mode
from chromaswarm.engines.presets import VIETNAMESE_FONTS, Layout, Theme
from chromaswarm.engines.spacing import Density
from chromaswarm.engines.style_dna import StyleDNA, analyze
from chromaswarm.clone import motion
from chromaswarm.clone.components import merge_blocks, measure_reference
from chromaswarm.playwright_engine.style_dna_scraper import collect
from chromaswarm.state_machine.pipeline_state import Domain

READER_JS = Path(__file__).with_name("reader.js").read_text(encoding="utf-8")


class CloneAnalysis(BaseModel):
    url: str
    title: str
    owned: bool = False  # deprecated compatibility metadata, never a content gate
    source_snapshot: dict | None = None
    experience: dict = {}  # verified document/experience metadata; never source cookies or account storage
    sections: list[Section]
    pillars: dict[str, str]  # theme, layout, color, margins derived from the reference
    heading_font: str | None = None  # the reference's own font, when a free host serves it (clone/fonts.py)
    body_font: str | None = None
    fonts: list[dict] = []  # FontSource dumps for the kept fonts (where to load them, Vietnamese fallback)
    lang: str | None = None  # the page's language: <html lang>, else measured from its letters
    motion: dict = {}  # page-wide motion facts: libs, unsupported, smooth, sticky (clone/motion.py)
    media_share: float = 0.0  # share of the page area that is pictures (0-1)
    content: dict | None = None  # per-section copy, owned sites only
    notes: list[str] = []
    content_width: int | None = None  # measured column width (8pt) when the reference is a narrow single column
    dna: StyleDNA | None = None
    # Per section (reference page px): its box and its smallest pieces (clone/components.py, geometry and
    # computed style only) — what the factory cursors tune to and the 1:1 acceptance compares against.
    boxes: dict[str, dict] = {}
    components: dict[str, list[dict]] = {}
    signals: str = ""  # what the page says it is for (classification only, never stored in the plan or rebuilt)
    # CLONE_BRIEF.md inputs (measurements only, no URLs or words): painted backgrounds (gradients, blur,
    # glows) and every picture / icon with its shown and file size.
    backgrounds: list[dict] = []
    media: list[dict] = []


# ------------------------------------------------------------------ classification

def classify(block: dict, index: int, total: int) -> str:
    f = block["features"]
    is_header = f["tag"] in ("header", "nav") or f["role"] == "banner"
    if index <= 1 and (f["nav"] or is_header) and (f["height"] < 200 or (is_header and f["height"] < 360)):
        return "sticky-bar"  # index 1: a promo strip may sit above the navigation; tall headers (logo + avatar) too
    if index == 0 and f["height"] < 60 and f["text_len"] > 0 and not f["h1"]:
        return "announcement-bar"  # a one-line offer above the navigation (often dismissible)
    if f["tag"] == "footer" or f["role"] == "contentinfo" or (index == total - 1 and f["links"] >= 4 and not f["h1"]):
        return "footer-columns"
    if f["password"]:
        return "auth"
    if f["accordion"] >= 3:
        return "accordion"
    if f["tablist"]:
        return "tabs"
    if f["h1"]:
        if f["bg_image"]:
            return "full-bleed-image"
        # No visual in the hero at all: a text-only intro (headline, lead, CTA or signup), not a split.
        return "split-7-5" if f["images"] or f["big_image"] else "hero-text"
    if f["scroller"] and f["images"] >= 3:
        return "horizontal-scroller"
    if f.get("logos", 0) >= 3 and f["text_len"] < 80 and f["height"] < 280 and f["numeric_items"] < 3:
        return "logo-strip"  # "as featured on" / client logos: a short row of marks with almost no text
    if f["columns"] >= 3 and f["numeric_items"] >= 3 and f["images"] == 0:
        return "inline-metrics"
    if f["columns"] >= 6 and max(f["card_widths"] or [0]) <= 200:
        return "inline-metrics"  # a strip of many small items (logos, stats): closest buildable strip
    if f.get("quotes", 0) >= 2:
        return "testimonials"
    if f.get("rows", 0) >= 3 and f["images"] == 0 and f.get("row_items_with_img", 0) == 0:
        return "list-rows"  # a stacked list of one-line entries (posts + dates, work history)
    widths = f["card_widths"]
    uneven = bool(widths) and max(widths) > 1.6 * min(widths)
    with_visual = f.get("row_items_with_img", 0)  # items in one row that carry an image / illustration
    # A row of 3+ cards with visuals: a product grid when it shows prices, feature cards (bento) otherwise.
    if f["columns"] >= 3 and (f["images"] >= 3 or with_visual >= 3):
        return "grid-4" if f["prices"] >= 2 else "bento"
    if f["columns"] >= 2 and with_visual >= 2 and uneven and f["images"] >= 3:
        return "bento"
    if f["bg_differs"] and f["buttons"] >= 1 and f["text_len"] < 300:
        return "full-bleed-band"
    actions = f["buttons"] + f["links"]
    if index >= total - 3 and f["headings"] >= 1 and f["text_len"] < 300 and 1 <= actions <= 6 and f["height"] < 500:
        return "full-bleed-band"  # a short closing call to action near the end, even without its own colour
    if f["columns"] == 2 and f["images"] >= 2:
        return "alternating-z"
    if f["headings"] >= 1 and f["height"] >= 700 and with_visual < 3:
        return "feature-showcase"  # a tall section built around one heading and a large visual / mockup
    if f["columns"] >= 3 and f["images"] == 0 and with_visual == 0 and f["text_len"] >= 200:
        return "text-cards"
    return FALLBACK


FALLBACK = "split-5-7"  # no closer buildable structure: a plain content block
HERO_STRUCTURES = ("split-7-5", "full-bleed-image", "hero-text")
# A text-only hero with an email field (newsletter / waitlist signup) instead of a CTA button.
HERO_SIGNUP = [("hero-email", "input", "email validation"), ("hero-signup", "button", "success / error state")]
NARROW_MAX = 1100  # content narrower than this is a deliberate single column, kept in the rebuild


SECTION_IDS = {"sticky-bar": "site-header", "footer-columns": "site-footer", "accordion": "faq", "announcement-bar": "announcement",
               "full-bleed-band": "closing-cta", "auth": "auth"}
NAMES = {"announcement-bar": "Thanh thông báo", "sticky-bar": "Header / Navbar", "split-7-5": "Hero", "full-bleed-image": "Hero banner", "hero-text": "Hero chữ",
         
         "inline-metrics": "Dải số liệu", "alternating-z": "Câu chuyện xen kẽ", "bento": "Lưới nổi bật",
         "grid-4": "Lưới sản phẩm", "horizontal-scroller": "Dải danh mục", "accordion": "Hỏi đáp",
         "full-bleed-band": "Dải kêu gọi hành động", "footer-columns": "Footer", "split-5-7": "Khối nội dung",
         "tabs": "Tabs", "auth": "Đăng nhập", "feature-showcase": "Khối tính năng", "testimonials": "Lời khách hàng",
         "text-cards": "Hàng thẻ chữ", "gallery": "Thư viện hình ảnh", "logo-strip": "Dải logo",
         "list-rows": "Danh sách dòng"}
INTERACTIVE = {
    "announcement-bar": [("announcement-close", "button", "dismiss the bar (stays closed)")],
    "sticky-bar": [("nav-logo", "link", "go to home"), ("nav-menu-toggle", "button", "open mobile menu ≤768px")],
    "split-7-5": [("cta-primary", "button", "primary conversion"), ("cta-secondary", "link", "scroll to details")],
    "full-bleed-image": [("cta-primary", "button", "primary conversion")],
    "hero-text": [("cta-primary", "button", "primary conversion")],
    "bento": [("collection-card", "card", "hover lift + quick view"), ("quick-view-trigger", "modal-trigger", "open modal")],
    "grid-4": [("product-card", "card", "hover"), ("add-to-cart", "button", "add item")],
    "horizontal-scroller": [("category-card", "card", "navigate")],
    "accordion": [("faq-item", "button", "expand / collapse")],
    "full-bleed-band": [("cta-closing", "button", "same action as cta-primary")],
    "footer-columns": [("footer-newsletter-input", "input", "email validation"),
                       ("footer-newsletter-submit", "button", "success / error state")],
    "tabs": [("main-tab", "tab", "switch panel")],
    "auth": [("email-input", "input", "validate"), ("submit-login", "button", "loading + error states")],
    "feature-showcase": [("more", "link", "learn more")],
    "list-rows": [("list-row", "link", "open entry"), ("list-more", "button", "show all rows")],
}


def reading_order(blocks: list[dict], viewport_w: int | None = None) -> tuple[list[dict], list[str]]:
    """Two-column pages (content + side column): the side column's h1 block is the page's hero, so it
    moves up right after the navigation, absorbing the image that sat beside it."""
    viewport_w = viewport_w or frame.width()
    notes: list[str] = []
    f = lambda b: b["features"]  # noqa: E731
    hero = next((b for b in blocks if f(b)["h1"]), None)
    if not hero or "left" not in f(hero):
        return blocks, notes
    in_side_column = f(hero)["left"] > viewport_w * 0.5 and f(hero)["width"] < viewport_w * 0.45
    first_content = next((i for i, b in enumerate(blocks) if not (f(b)["nav"] or f(b)["height"] < 80)), 0)
    if not in_side_column or blocks.index(hero) <= first_content:
        return blocks, notes
    rest = [b for b in blocks if b is not hero]
    beside = next((b for b in rest if abs(f(b)["top"] - f(hero)["top"]) < 120 and f(b)["text_len"] < 30
                   and f(b)["images"] >= 1 and f(b)["left"] < viewport_w * 0.5), None)
    if beside:
        rest.remove(beside)  # the hero template carries its own visual
        hero = {**hero, "features": {**f(hero), "images": f(hero)["images"] + f(beside)["images"]}}
    rest.insert(first_content, hero)
    notes.append("Trang mẫu có cột bên (sidebar): khối tiêu đề chính được đưa lên làm hero, "
                 "nội dung cột bên xếp sau nội dung chính.")
    return rest, notes


def _media_only(block: dict) -> bool:
    """A block that is essentially pictures: screenshots, a photo row, a figure."""
    f = block["features"]
    own_text = f["text_len"] - f.get("lead_text", 0)
    # A heading with its own sentence and a link around a picture is a feature block, not a gallery tile.
    feature = f["headings"] >= 1 and own_text >= 40 and f["links"] + f["buttons"] >= 1
    return (f["images"] >= 1 and own_text < 120 and not feature and not f["h1"] and not f["nav"]
            and f["tag"] not in ("footer", "header") and not f.get("quotes"))


def group_blocks(blocks: list[dict]) -> list[tuple[list[int], str | None]]:
    """Consecutive picture-only blocks form one gallery (e.g. a theme's screenshot grid);
    every other block stands alone and is classified later."""
    groups: list[tuple[list[int], str | None]] = []
    run: list[int] = []

    def flush():
        if len(run) >= 2 or (run and blocks[run[0]]["features"]["images"] >= 4):
            groups.append((list(run), "gallery"))
        else:
            groups.extend(([i], None) for i in run)
        run.clear()

    for i, b in enumerate(blocks):
        # a block that brings its own heading (lead text) starts a new gallery
        if _media_only(b) and not (run and b["features"].get("lead_text")):
            run.append(i)
            continue
        flush()
        if _media_only(b):
            run.append(i)
        else:
            groups.append(([i], None))
    flush()
    return groups


def sections_from_blocks(blocks: list[dict]) -> list[Section]:
    sections: list[Section] = []
    used: set[str] = set()
    for idx, forced in group_blocks(blocks):
        i, block = idx[0], blocks[idx[0]]
        structure = forced or classify(block, i, len(blocks))
        sid = SECTION_IDS.get(structure) or ("hero" if structure in HERO_STRUCTURES else structure)
        # Rows that open and close are an FAQ only when they ask questions; otherwise a list of features.
        feature_rows = structure == "accordion" and block["features"].get("questions", 3) < 2
        if feature_rows:
            sid = "feature-accordion"
        if sid in used:
            n = 2
            while f"{sid}-{n}" in used:
                n += 1
            sid = f"{sid}-{n}"
        used.add(sid)
        images = sum(blocks[j]["features"]["images"] for j in idx)
        if structure == "logo-strip":  # logos are often small <svg>/<img> marks below the media size cut
            images = max(images, block["features"].get("logos", 0))
        where = (f"section #{i + 1}" if len(idx) == 1 else f"section #{i + 1}–#{idx[-1] + 1} (gộp {len(idx)} khối ảnh liên tiếp)")
        sections.append(Section(
            id=sid, name="Tính năng mở/đóng" if feature_rows else NAMES[structure], structure=structure, count=images, sources=idx,
            motion=list(dict.fromkeys(m for j in idx for m in blocks[j]["features"].get("motion", []))),
            content=(f"Dựng lại từ {where} của trang mẫu ({sum(blocks[j]['features']['height'] for j in idx)}px cao)"
                     + (" — chưa có mẫu đúng kiểu, dựng bằng khối nội dung gần nhất (§2.5 quy tắc 4)"
                        if structure == FALLBACK else "")),
            interactive=[Interactive(id=a, role=b, behavior=c) for a, b, c in
                         (HERO_SIGNUP if structure == "hero-text" and block["features"]["inputs"] else INTERACTIVE.get(structure, []))]))
    if not any(s.structure == "sticky-bar" for s in sections):
        sections.insert(0, Section(id="site-header", name="Header / Navbar", structure="sticky-bar",
                                   content="Thêm vào: trang mẫu không có header rõ ràng",
                                   interactive=[Interactive(id=a, role=b, behavior=c) for a, b, c in INTERACTIVE["sticky-bar"]]))
    return sections


# ------------------------------------------------------------------ style -> pillars

from chromaswarm.clone.fonts import SERIF_HINTS  # noqa: E402  (one list: fonts.py also picks the stand-ins)


def derive_pillars(dna: StyleDNA, sections: list[Section], heading_font: str | None) -> dict[str, str]:
    radius = dna.radius_median or 0
    serif = bool(heading_font) and any(h in heading_font.lower() for h in SERIF_HINTS)
    if radius < 2 and dna.separation == "borders" and not serif:
        theme = Theme.NEO_BRUTALIST
    elif serif:
        theme = Theme.EDITORIAL_LUXURY
    elif radius >= 12:
        theme = Theme.WARM_ORGANIC
    else:
        theme = Theme.PRECISION_TECH
    structures = [s.structure for s in sections]
    if sum(s in ("grid-4", "horizontal-scroller", "bento") for s in structures) >= 2:
        layout = Layout.CATALOG
    elif "full-bleed-image" in structures or structures.count("alternating-z") or "bento" in structures:
        layout = Layout.VISUAL_FIRST
    else:
        layout = Layout.NARRATIVE
    if dna.is_dark:
        mode = Mode.DARK
    elif dna.neutral_temperature == "warm":
        mode = Mode.WARM_PAPER
    else:
        mode = Mode.LIGHT
    color = mode.value
    if dna.accents:
        parsed = parse_css_color(dna.accents[0].css)
        if parsed:
            color = f"{mode.value} {to_hex(parsed[0]).lower()}"
    density = {"airy": Density.AIRY, "dense": Density.DENSE}.get(dna.density, Density.BALANCED)
    return {"theme": theme.value, "layout": layout.value, "color": color, "margins": density.value}


def page_content(raw: dict, sections: list[Section]) -> dict:
    """Owned sites: the copy of each section, keyed by our section id."""
    blocks = raw["blocks"]

    def merged(idx: list[int]) -> dict:
        parts = [blocks[j].get("content", {}) for j in idx]
        if not parts:
            return {}
        out = dict(parts[0])
        out["images"] = [u for p in parts for u in p.get("images", [])]
        return out

    return {"site_title": raw["title"], "description": raw.get("description", ""),
            "sections": {s.id: {**merged(s.sources), "structure": s.structure} for s in sections if s.sources}}


def _aligned(sections: list[Section]) -> list[Section]:
    # sections_from_blocks may prepend a synthetic header; drop it to align with blocks.
    return sections[1:] if sections and sections[0].content.startswith("Thêm vào") else sections


async def analyse(url: str, owned: bool = False, width: int | None = None, height: int | None = None,
                  snapshot_dir: Path | None = None) -> CloneAnalysis:
    width, height = width or frame.width(), height or frame.height()
    async with async_playwright() as pw:
        browser = await launch_chromium(pw)
        try:
            page = await browser.new_page(viewport={"width": width, "height": height})
            if snapshot_dir:
                from chromaswarm.clone.source import record_source_responses
                record_source_responses(page)
            from chromaswarm.clone.reference_page import open_reference, navigation_error
            ref = await open_reference(page, url, timeout=300 if snapshot_dir is not None else 180)

            async def optional(script, default):
                try:
                    return await page.evaluate(script)
                except Exception as exc:
                    if navigation_error(exc):
                        raise
                    return default

            async def extract():
                # Every retry starts over: no component/style data from a replaced document survives.
                ref.note('measure_begin')
                raw = await page.evaluate(READER_JS, True)
                raw["signals"] = (await optional(SIGNALS_JS, ""))[:4000]
                raw["backgrounds"] = await optional(BACKGROUNDS_JS, [])
                raw["media"] = await optional(MEDIA_JS, [])
                dna = analyze(await collect(page, url))
                raw["components"] = {}
                boxes = [{"key": str(b["features"]["index"]), **{k: b["features"][k] for k in ("top", "left", "width", "height")}}
                         for b in raw["blocks"]]
                try:
                    found = await measure_reference(page, boxes)
                    raw["components"], raw["component_boxes"] = found["comps"], found["boxes"]
                except Exception as exc:
                    if navigation_error(exc):
                        raise
                await ref.assert_same(ref.state)
                ref.note('measure_complete', blocks=len(raw['blocks']))
                snapshot = None
                if snapshot_dir is not None:
                    from chromaswarm.clone.source import capture_source
                    preview = build_analysis(raw, dna, owned, fonts={})
                    ref.note('snapshot_begin')
                    snapshot = await capture_source(page, snapshot_dir, preview.boxes, experience=ref.report())
                    ref.note('snapshot_complete', assets=snapshot['assets'], failures=len(snapshot['failures']))
                return raw, dna, snapshot

            raw, dna, snapshot = await ref.read(extract)
            experience = ref.report()
            if snapshot is not None:
                manifest_file = snapshot_dir / 'SOURCE_MANIFEST.json'
                manifest = json.loads(manifest_file.read_text())
                manifest['experience'] = experience
                manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
                snapshot['experience'] = experience
            if snapshot_dir is not None:
                (snapshot_dir / 'REFERENCE_READ.json').write_text(json.dumps(experience, ensure_ascii=False, indent=2))
        finally:
            await browser.close()
    families = list(dict.fromkeys(f for f in (raw.get("heading_font"), raw.get("body_font")) if f))
    found = await asyncio.gather(*(asyncio.to_thread(resolve_font_cached, f) for f in families))
    # Keyed by the family the page asked for (a licensed one resolves to a free stand-in of another name).
    result = build_analysis(raw, dna, owned, fonts=dict(zip(families, found)))
    result.source_snapshot = snapshot
    result.experience = experience
    if snapshot:
        result.sections = [s for s in result.sections if s.id in result.boxes]
    return result


def prepare_blocks(raw: dict) -> tuple[list[dict], list[str]]:
    """The blocks sections are built from (Section.sources index into this list)."""
    # A thin strip on top is kept: it is the announcement bar (rebuilt with its dismiss button), not noise.
    blocks = [b for b in raw["blocks"] if not (b["features"]["height"] < 12 and not b["features"]["nav"])]
    return reading_order(blocks)


def build_analysis(raw: dict, dna: StyleDNA, owned: bool, fonts: dict[str, FontSource] | None = None) -> CloneAnalysis:
    """`fonts`: where each reference font can be loaded from (clone/fonts.py). Without it (offline),
    only fonts known to ship Vietnamese on Google Fonts are kept."""
    blocks, notes = prepare_blocks(raw)
    raw = {**raw, "blocks": blocks}
    sections = sections_from_blocks(blocks)
    motion.page_wide(sections, raw.get("motion") or {})
    kept: dict[str, str] = {}
    sources: list[dict] = []
    for key in ("heading_font", "body_font"):
        family = raw.get(key)
        if not family:
            continue
        src = (fonts or {}).get(family) or FontSource(
            family=family, provider="google" if family in VIETNAMESE_FONTS else None,
            css_url=google_css_url([family]) if family in VIETNAMESE_FONTS else None,
            vietnamese=family in VIETNAMESE_FONTS, fallback=fallback_for(family))
        if src.provider:
            kept[key] = src.family  # the font itself, or the free stand-in for a licensed one
            if all(s["family"] != src.family for s in sources):
                sources.append(src.model_dump())
        if (note := font_note(src)) and note not in notes:
            notes.append(note)
    pillars = derive_pillars(dna, sections, raw.get("heading_font"))
    measured = raw.get("content_width") or 0
    content_width = round(measured / 8) * 8 if 480 <= measured < NARROW_MAX else None
    if content_width:
        notes.append(f"Trang mẫu là một cột hẹp ở giữa (~{content_width}px): bản dựng giữ đúng bề rộng cột này.")
    title = raw.get("title") or urlparse(raw.get("url", "")).hostname or "Trang mẫu"
    boxes: dict[str, dict] = {}
    pieces: dict[str, list[dict]] = {}
    for sec in sections:
        if sec.sources:
            found, box = merge_blocks(raw.get("components") or {}, blocks, sec.sources, raw.get("component_boxes"))
            if box:
                boxes[sec.id] = box
                pieces[sec.id] = found
    # A header that floats over the section below it (fixed / absolute, the hero starting under it): the rebuild
    # keeps it floating, or everything in that section moves down by the header's height.
    header = next((s for s in sections if s.structure == "sticky-bar" and s.id in boxes), None)
    if header:
        hb = boxes[header.id]
        below = [b for k, b in boxes.items() if k != header.id and b.get("top", 0) < hb.get("top", 0) + hb.get("height", 0)
                 and b.get("top", 0) + b.get("height", 0) > hb.get("top", 0) + hb.get("height", 0)]
        if below:
            hb["overlay"] = True
    if True:  # every Clone keeps the reference's measured layout
        from chromaswarm.agents.planner import Interactive
        from chromaswarm.clone.components import comps as as_comps
        from chromaswarm.clone.layout import usable
        from chromaswarm.developer.measured import TEMPLATE_ONLY, measured_interactive
        for sec in sections:
            pictured = any(c.get("kind") == "image" for c in pieces.get(sec.id, []))
            allowed = sec.structure not in TEMPLATE_ONLY or sec.structure == "accordion" or pictured
            if sec.id in pieces and allowed and usable(as_comps(pieces[sec.id])):
                sec.layout, sec.layout_box = pieces[sec.id], boxes[sec.id]
                sec.content += " — dựng theo đúng bố cục component đo được"
                sec.interactive = [Interactive(id=a, role=b, behavior=c) for a, b, c in measured_interactive(sec)]
    return CloneAnalysis(url=raw.get("url", ""), title=title[:80], owned=owned, sections=sections, pillars=pillars,
                         content=page_content(raw, sections), notes=notes, dna=dna,
                         content_width=content_width, fonts=sources, lang=raw.get("lang"),
                         motion=raw.get("motion") or {}, media_share=float(raw.get("media_share") or 0),
                         boxes=boxes, components=pieces, signals=raw.get("signals", ""),
                         backgrounds=raw.get("backgrounds") or [], media=raw.get("media") or [], **kept)


# ------------------------------------------------------------------ what the user is told

_EXACT = re.compile(r"100\s*%|giống\s+(hệt|hoàn\s+toàn|y\s+hệt|y\s+chang|y\s+nguyên)|\by\s+(hệt|chang|nguyên)\b"
                    r"|(copy|sao\s+chép|clone|chép)\s+(y|nguyên|toàn\s+bộ|hết|100)|giống\s+100", re.IGNORECASE)


def wants_exact_copy(text: str) -> bool:
    """The description asks for an exact copy (text, images, brand), not just the structure."""
    return bool(_EXACT.search(text or ""))


EFFECT_NAMES = {
    "scroll-reveal": "hiện dần khi cuộn", "stagger-cards": "hiện lần lượt từng thẻ", "parallax": "parallax",
    "marquee": "dải chạy ngang", "hover-lift": "nổi lên khi rê chuột", "hover-zoom": "phóng ảnh khi rê chuột",
    "hover-image": "hiện ảnh xem trước khi rê chuột", "underline-link": "gạch chân link khi rê chuột",
    "sticky-blur": "header dính, nền mờ", "smooth-scroll": "cuộn mượt",
}


def motion_summary(a: CloneAnalysis) -> str | None:
    """The effects read from the reference that the rebuild will have, in the user's words."""
    found = list(dict.fromkeys(m for s in a.sections for m in s.motion))
    return ", ".join(EFFECT_NAMES.get(m, m) for m in found) if found else None


def clone_limits(a: CloneAnalysis) -> list[str]:
    """What the rebuild will not match, said before the plan so the user is never surprised."""
    limits = []
    for n in a.notes:
        if m := re.match(r"Font '(.+?)' là font riêng", n):
            limits.append(f"font {m.group(1)} là font riêng của trang mẫu, không tải được — dùng font gần giống")
        elif m := re.match(r"Font '(.+?)' được giữ nguyên nhưng không có dấu tiếng Việt: chữ có dấu hiển thị bằng (.+)\.", n):
            limits.append(f"font {m.group(1)} được giữ nhưng không có dấu tiếng Việt (chữ có dấu dùng {m.group(2)})")
    approx = sum("§2.5 quy tắc 4" in s.content for s in a.sections)
    if approx:
        limits.append(f"{approx} section chưa có mẫu đúng kiểu, dựng bằng khối nội dung gần nhất")
    facts = a.motion or {}
    for thing in facts.get("unsupported", []):
        limits.append(f"{thing} của trang mẫu chưa dựng lại được bằng CSS")
    if any(lib in facts.get("libs", []) for lib in ("GSAP", "ScrollTrigger", "Framer", "Locomotive Scroll")):
        limits.append("chuyển động theo kịch bản riêng (" + ", ".join(
            lib for lib in facts["libs"] if lib in ("GSAP", "ScrollTrigger", "Framer", "Locomotive Scroll"))
            + ") được dựng gần đúng bằng CSS")
    return limits


_KIND_WORDS = [
    (Domain.SAAS, r"\bapi\b|\bsdk\b|\bdocs\b|documentation|for developers|developer platform|pricing|sign up|get started|"
                  r"start for free|free trial|dashboard|integrat|software|platform|\bapp\b|cloud|\bai\b|changelog|"
                  r"enterprise|deploy|infrastructure|workflow|automat|phần mềm"),
    (Domain.PORTFOLIO, r"portfolio|my work|selected work|about me|hire me|resume|\bcv\b|freelanc|photograph|illustrat|"
                       r"i'm a|i am a|designer\b|nhà thiết kế|nhiếp ảnh"),
    (Domain.BOOKING, r"booking|book now|reserv|appointment|spa\b|salon|clinic|hotel|đặt lịch|đặt phòng|đặt bàn"),
    (Domain.EDTECH, r"course|academy|learn|class|school|khóa học|học online|đào tạo"),
    (Domain.ECOMMERCE, r"shop|store|cart|add to bag|checkout|free shipping|cửa hàng|giỏ hàng|mua ngay"),
]

BACKGROUNDS_JS = r"""() => {
  // Backgrounds the page paints itself (no picture file): gradients, glows, blurred glass, giant faint type.
  const out = [], seen = new Set();
  for (const el of document.querySelectorAll("body *")) {
    if (out.length >= 40) break;
    const r = el.getBoundingClientRect();
    if (r.width < 12 || r.height < 12) continue;
    const cs = getComputedStyle(el);
    const grad = /gradient\(/.test(cs.backgroundImage) ? cs.backgroundImage : "";
    const glass = cs.backdropFilter && cs.backdropFilter !== "none" ? cs.backdropFilter : "";
    const blur = /blur\(/.test(cs.filter) ? cs.filter : "";
    const faint = parseFloat(cs.fontSize) >= 120 && (el.innerText || "").trim() && /rgba\([^)]*,\s*0?\.0\d\)/.test(cs.color);
    if (!grad && !glass && !(blur && grad) && !faint) continue;
    const kind = faint ? "faint-type" : glass && !grad ? "glass" : /radial-gradient/.test(grad) ? "glow" : "gradient";
    const key = kind + (grad || glass).replace(/[\d.]+px/g, "") + Math.round(r.width / 50);
    if (seen.has(key) && kind !== "faint-type") continue;
    seen.add(key);
    out.push({ kind, top: Math.round(r.top + scrollY), left: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height),
               css: (grad || "").slice(0, 220), glass: glass.slice(0, 60), blur: blur.slice(0, 40),
               skew: /matrix\(1, 0, -?0\.\d+/.test(cs.transform), tf: cs.transform === "none" ? "" : cs.transform.slice(0, 120),
               opacity: +cs.opacity,
               font_px: faint ? Math.round(parseFloat(cs.fontSize)) : 0 });
  }
  return out;
}"""

MEDIA_JS = r"""() => {
  // Every picture and icon: kind, shown box, file size, and which file it repeats (an index, never the URL).
  const files = new Map(), out = [];
  for (const m of document.querySelectorAll("img, svg, video, canvas, picture > source + img, [style*='background-image']")) {
    if (out.length >= 160) break;
    if (m.tagName !== "svg" && m.closest("svg")) continue;
    if (m.tagName === "svg" && m.parentElement && m.parentElement.closest("svg")) continue;
    const r = m.getBoundingClientRect();
    if (r.width < 8 || r.height < 8 || !m.checkVisibility({ opacityProperty: true })) continue;
    const src = m.currentSrc || m.src || (m.tagName === "DIV" ? getComputedStyle(m).backgroundImage : "") || "";
    let file = null;
    if (src) { if (!files.has(src)) files.set(src, files.size); file = files.get(src); }
    const kind = m.tagName === "IMG" ? "img" : m.tagName === "svg" ? "svg" : m.tagName === "VIDEO" ? "video"
      : m.tagName === "CANVAS" ? "canvas" : "background";
    out.push({ kind, top: Math.round(r.top + scrollY), left: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height),
               nw: m.naturalWidth || null, nh: m.naturalHeight || null, file,
               icon: r.width <= 48 && r.height <= 48, logo: !!m.closest("header, nav, footer, a[href='/']") && r.width <= 200 && r.height <= 80,
               decorative: m.getAttribute("aria-hidden") === "true" || m.getAttribute("alt") === "" });
  }
  return out;
}"""

SIGNALS_JS = r"""() => {
  // Words that say what the site is for — meta description, menu labels, the main headline, calls to action.
  // Read only to classify the page; never stored or rebuilt.
  const t = s => (s || "").replace(/\s+/g, " ").trim().toLowerCase();
  const meta = t(document.querySelector('meta[name="description"], meta[property="og:description"]')?.content);
  const nav = [...document.querySelectorAll("header a, nav a")].slice(0, 30).map(a => t(a.textContent)).join(" | ");
  const h1 = t(document.querySelector("h1")?.textContent);
  const ctas = [...document.querySelectorAll("a, button")].filter(e => e.getBoundingClientRect().top < innerHeight * 1.2)
    .slice(0, 40).map(e => t(e.textContent)).join(" | ");
  return [document.title, meta, nav, h1, ctas].map(t).join(" || ");
}"""


def guess_domain(a: CloneAnalysis) -> Domain:
    """The kind of site, scored from what the page says it is for (title, meta description, menu, headline,
    calls to action — `a.signals`) plus its layout. Each domain's keywords are counted; the title counts double.
    Used only to pick sample copy and suggested pages; the user can change everything at B7."""
    title = (a.title or "").lower()
    text = (a.signals or "").lower()
    scores: dict[Domain, float] = {}
    for domain, words in _KIND_WORDS:
        scores[domain] = 2 * len(re.findall(words, title)) + len(re.findall(words, text))
    if any(s.structure in ("grid-4", "sidebar-grid-4") for s in a.sections):
        scores[Domain.ECOMMERCE] = scores.get(Domain.ECOMMERCE, 0) + 1.5  # a priced grid, unless software says louder
    best = max(scores, key=lambda d: scores[d])
    return best if scores[best] > 0 else Domain.OTHER
