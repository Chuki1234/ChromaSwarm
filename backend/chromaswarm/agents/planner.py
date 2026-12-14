"""B5-B6 rule-based Architect & Planner: pipeline state -> DesignInputs, PRODUCT.md, PLAN.md.

Section blueprints guarantee varied visual rhythm (no two consecutive sections
share a structure) and give every interactive element a data-swarm-id that
the Design cursors (B8) and the Master QA Cursor (B11) will target.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from chromaswarm.agents.consultant import base_font_for, extract_cta, split_color
from chromaswarm.developer.icons import mark_for
from chromaswarm.agents.layout_library import intent_line, restyle, rules_for
from chromaswarm.developer.i18n import page_lang
from chromaswarm.developer.motion_js import SCENE_HEROES, wants_3d
from chromaswarm.engines.design_spec import DesignInputs, DesignSpec
from chromaswarm.engines.presets import Layout, Surface, Theme
from chromaswarm.engines.spacing import Density
from chromaswarm.engines.style_dna import StyleDNA
from chromaswarm.state_machine.pipeline_state import PipelineState


class Interactive(BaseModel):
    id: str
    role: str  # button | link | input | tab | card | modal-trigger | filter-tab
    behavior: str


class Section(BaseModel):
    id: str
    name: str
    structure: str
    content: str
    interactive: list[Interactive] = []
    effect: str | None = None  # B8.1 candidate
    surface: str | None = None  # "alt": tinted band (bg-surface) for rhythm between sections
    count: int = 0  # Clone mode: how many items the reference shows (e.g. images in a gallery)
    sources: list[int] = []  # Clone mode: indices of the reference blocks this section rebuilds
    motion: list[str] = []  # Clone mode: effects read from the reference (mcp_motion catalogue ids)
    motion_params: dict[str, dict] = {}  # Clone mode: measured per effect (duration_ms, easing, distance_px...)
    # Clone mode: the reference section's components (clone/components.py) and box. When set, the section
    # is rendered from this measured layout (developer/measured.py) instead of its structure's template.
    layout: list[dict] = []
    layout_box: dict = {}
    # Clone mode, from the CloneSpec (clone/spec.py): where each control leads in the rebuild (section-relative
    # box + href) and the backgrounds the reference paints itself, redrawn as decorative layers.
    links: list[dict] = []
    paint: list[dict] = []
    # Clone mode: the canvases / 3D scenes measured in this section (CloneSpec `model` items), drawn at their
    # place by developer/scene3d.py — a labelled frame, or the captured scene on the user's own page.
    models: list[dict] = []
    # Clone mode: the section's spec from the reference's DESIGN.md (design.json: box, padding, components with
    # their tokens + the page's type / colour / component tokens) and, on the user's own site, its real words and
    # pictures by place (reader `texts` / `pics`). developer/clone_templates.py builds the section from them.
    design: dict = {}
    owned: dict = {}


def _i(id_: str, role: str, behavior: str) -> Interactive:
    return Interactive(id=id_, role=role, behavior=behavior)


NAV = Section(id="site-header", name="Header / Navbar", structure="sticky-bar",
              content="Logo, 4-5 nav links, 1 secondary action; blur backdrop on scroll",
              interactive=[_i("nav-logo", "link", "go to home"), _i("nav-menu-toggle", "button", "open mobile menu ≤768px")])
FOOTER = Section(id="site-footer", name="Footer", structure="footer-columns",
                 content="Brand line, link columns, newsletter input, legal",
                 interactive=[_i("footer-newsletter-input", "input", "email validation"),
                              _i("footer-newsletter-submit", "button", "show success / error state")])

BLUEPRINTS: dict[str, list[Section]] = {
    "landing": [
        NAV,
        Section(id="hero", name="Hero", structure="split-7-5",
                content="Concrete value proposition (real product, real price/spec), hero image 4:5",
                interactive=[_i("cta-primary", "button", "primary conversion"),
                             _i("cta-secondary", "link", "scroll to details, arrow nudges on hover")],
                effect="subtle entrance reveal"),
        Section(id="proof-strip", name="Proof strip", structure="inline-metrics",
                content="3-4 quantified facts (numbers, materials, delivery time) — no icons"),
        Section(id="feature-story", name="Feature story", structure="alternating-z",
                content="2-3 alternating text/visual rows explaining why this product",
                effect="scroll-triggered image parallax"),
        Section(id="collection", name="Featured collection", structure="bento",
                content="Mixed-size tiles (col-span-2 + col-span-1) with real products",
                interactive=[_i("collection-card", "card", "hover lift + quick view"),
                             _i("quick-view-trigger", "modal-trigger", "open quick-view modal")]),
        Section(id="faq", name="FAQ", structure="accordion",
                content="5 concrete questions (shipping, returns, materials)",
                interactive=[_i("faq-item", "button", "expand / collapse, aria-expanded")]),
        Section(id="closing-cta", name="Closing CTA", structure="full-bleed-band",
                content="One restated offer", interactive=[_i("cta-closing", "button", "same action as cta-primary")]),
        FOOTER,
    ],
    "home": [
        NAV,
        Section(id="hero", name="Hero banner", structure="full-bleed-image",
                content="Seasonal campaign image with scrim, short headline",
                interactive=[_i("cta-primary", "button", "go to catalog")]),
        Section(id="categories", name="Category rail", structure="horizontal-scroller",
                content="Real category names with images 1:1",
                interactive=[_i("category-card", "card", "navigate to filtered catalog")]),
        Section(id="bestsellers", name="Bestsellers", structure="grid-4",
                content="8 products with price, variant dots",
                interactive=[_i("product-card", "card", "hover shows second image"),
                             _i("add-to-cart", "button", "add item, open cart drawer")]),
        Section(id="brand-story", name="Brand story", structure="split-5-7", content="Origin, materials, process"),
        FOOTER,
    ],
    "catalog": [
        NAV,
        Section(id="catalog-header", name="Catalog header", structure="title-with-count",
                content="Category title, result count, sort select",
                interactive=[_i("sort-select", "input", "re-order products")]),
        Section(id="catalog-body", name="Filters + grid", structure="sidebar-grid-4",
                content="Sticky filter sidebar (drawer on mobile), product grid",
                interactive=[_i("filter-tab", "filter-tab", "filter products for real"),
                             _i("filter-drawer-toggle", "button", "open filters ≤768px"),
                             _i("product-card", "card", "navigate to PDP")]),
        Section(id="pagination", name="Pagination", structure="inline-controls",
                content="Load more", interactive=[_i("load-more", "button", "append next page")]),
        FOOTER,
    ],
    "pdp": [
        NAV,
        Section(id="product-main", name="Gallery + buy box", structure="split-7-5",
                content="Image gallery 4:5, title, price, variant pickers, stock",
                interactive=[_i("gallery-thumb", "button", "switch main image"),
                             _i("variant-picker", "tab", "select size/color, update price & stock"),
                             _i("add-to-cart", "button", "always enabled; explains a missing variant, then adds to cart")]),
        Section(id="product-details", name="Details", structure="tabs",
                content="Description / Materials / Shipping",
                interactive=[_i("details-tab", "tab", "switch panel")]),
        Section(id="related", name="Related products", structure="horizontal-scroller",
                content="4-6 related items", interactive=[_i("product-card", "card", "navigate")]),
        FOOTER,
    ],
    "login": [
        Section(id="auth", name="Auth form", structure="split-5-7",
                content="Form on one side, brand visual on the other",
                interactive=[_i("email-input", "input", "validate format"),
                             _i("password-input", "input", "show/hide toggle"),
                             _i("submit-login", "button", "loading + error states")]),
    ],
}
BLUEPRINTS["account"] = BLUEPRINTS["login"]

# App pages (developer/app_pages.py): working screens, not marketing sections.
_CLOSING = Section(id="closing-cta", name="Closing CTA", structure="full-bleed-band", content="One restated offer",
                   interactive=[_i("cta-closing", "button", "same action as cta-primary")])
_FAQ = Section(id="faq", name="FAQ", structure="accordion", content="Concrete questions about this step",
               interactive=[_i("faq-item", "button", "expand / collapse, aria-expanded")])
_INTRO = Section(id="page-hero", name="Page intro", structure="hero-text", content="Title + one-line summary of the page",
                 interactive=[_i("cta-primary", "button", "primary action of the page")])
_KPIS = Section(id="kpis", name="Key figures", structure="kpi-row", content="4 KPIs with change vs the previous period; range tabs",
                interactive=[_i("range-tab", "tab", "switch 7 / 30 / 90 days, figures update")])
_CHART = Section(id="trend", name="Trend chart", structure="chart-panel", content="12-month bar chart, value on hover / focus",
                 interactive=[_i("chart-bar", "card", "hover or focus shows the value")])
_TABLE = Section(id="recent", name="Recent records", structure="data-table",
                 content="Searchable, filterable, sortable table with status pills and an empty state",
                 interactive=[_i("table-search", "input", "filter rows as you type"), _i("status-tab", "tab", "filter by status"),
                              _i("sort-amount", "button", "sort by amount")])
BLUEPRINTS.update({
    "cart": [NAV, Section(id="cart", name="Cart & checkout", structure="cart-checkout",
                          content="Cart lines with quantity steppers and remove, live totals, checkout form with validation",
                          interactive=[_i("qty-plus", "button", "change quantity, totals update"),
                                       _i("remove-line", "button", "remove the line; empty state when none left"),
                                       _i("pay", "tab", "choose a payment method"),
                                       _i("place-order", "button", "validate, then a confirmation")]),
             Section(id="related", name="You may also like", structure="horizontal-scroller", content="4-6 related items",
                     interactive=[_i("product-card", "card", "navigate")]), FOOTER],
    "dashboard": [NAV, _KPIS, _CHART, _TABLE],
    "student": [NAV, _KPIS.model_copy(update={"id": "progress", "name": "Learning progress"}),
                _TABLE.model_copy(update={"id": "submissions", "name": "Recent submissions"})],
    "my-bookings": [NAV, _TABLE.model_copy(update={"id": "my-bookings", "name": "My bookings"}), _FAQ, FOOTER],
    "workspace": [NAV, Section(id="board", name="Task board", structure="task-board",
                               content="Three columns (to do / doing / done), add a task, move tasks between columns",
                               interactive=[_i("task-add", "button", "validate and add a task"),
                                            _i("task-next", "button", "move a task to the next column")])],
    "settings": [NAV, Section(id="settings", name="Settings", structure="settings-form",
                              content="Section nav, profile form, notification and security switches, save with states",
                              interactive=[_i("settings-tab", "tab", "switch section"), _i("toggle", "button", "switch on / off"),
                                           _i("settings-save", "button", "validate, saved / nothing-to-save states")]),
                 Section(id="billing", name="Plans & billing", structure="plan-cards", surface="alt",
                         content="3 plans, the recommended one wider; monthly / yearly switch updates prices",
                         interactive=[_i("cycle-tab", "tab", "monthly / yearly"), _i("plan", "button", "choose a plan")])],
    "services": [NAV, _INTRO, Section(id="service-menu", name="Service menu", structure="price-list", surface="alt",
                                      content="Services with duration and price on a dotted leader; pick one to book",
                                      interactive=[_i("service-book", "button", "pick the service")]), _FAQ, _CLOSING, FOOTER],
    "booking": [NAV, Section(id="booking", name="Booking flow", structure="booking-flow",
                             content="Service select, next 7 days, time slots (some full), contact fields, confirmation",
                             interactive=[_i("booking-day", "tab", "pick a day"), _i("booking-time", "tab", "pick a time"),
                                          _i("booking-confirm", "button", "validate, then a confirmation")]), _FAQ, FOOTER],
    "learn": [NAV, Section(id="lesson", name="Learning room", structure="lesson-player",
                           content="Lesson list with progress, the lesson, mark complete, next lesson",
                           interactive=[_i("lesson", "tab", "open a lesson"), _i("lesson-complete", "button", "mark complete, progress updates")])],
    "contact": [NAV, Section(id="contact", name="Contact", structure="contact-form",
                             content="Address, email and hours beside a validated message form",
                             interactive=[_i("contact-send", "button", "validate, then a confirmation")]), _FAQ, FOOTER],
    "directory": BLUEPRINTS["catalog"],
    "projects": [NAV, _INTRO, Section(id="work", name="Projects", structure="bento", surface="alt",
                                      content="Mixed-size project tiles",
                                      interactive=[_i("collection-card", "card", "hover lift + quick view")]), _CLOSING, FOOTER],
    "project": [NAV, Section(id="hero", name="Project hero", structure="hero-editorial", content="Project name, role, year, one wide image",
                             interactive=[_i("cta-primary", "button", "contact")]),
                Section(id="feature-story", name="Process", structure="alternating-z", content="Brief, process, result"),
                Section(id="gallery", name="Gallery", structure="gallery", content="Project images", count=6), _CLOSING, FOOTER],
})
APP_PAGES = {"dashboard", "student", "workspace", "settings", "learn"}  # tool screens: no marketing footer
GENERIC = [NAV, Section(id="page-hero", name="Page intro", structure="split-7-5", content="Title + summary",
                        interactive=[_i("cta-primary", "button", "primary action")]),
           Section(id="page-body", name="Main content", structure="tabs", content="Primary task of the page",
                   interactive=[_i("main-tab", "tab", "switch view")]), FOOTER]


CLONE_PAGE = "clone"  # sitemap slug of the page rebuilt from the Clone-mode reference


def page_sections(state: PipelineState) -> list[Section]:
    sections = base_page_sections(state)
    d = state.creative_direction
    if state.mode == "clone" or not d or d.get("page") != state.selected_page:
        return sections
    by_id = {s.id: s for s in sections}
    decisions = d.get("sections", [])
    if len(decisions) != len(sections) or {s.get("id") for s in decisions} != set(by_id):
        return sections
    result = []
    for choice in decisions:
        s = by_id[choice["id"]].model_copy(deep=True)
        s.structure = choice["structure"]
        if choice["purpose"].strip() not in s.content:  # the rules' direction repeats the content as its purpose
            s.content += f" — Vai trò: {choice['purpose']}"
        if choice.get("surface") in ("base", "alt") and s.structure not in FULL_WIDTH:  # a band has its own ground
            s.surface = "alt" if choice["surface"] == "alt" else None
        if choice.get("motion") == "none":
            s.effect = None
        result.append(s)
    return result


def base_page_sections(state: PipelineState) -> list[Section]:
    """Sections of the page being built: read from the reference in Clone mode, from the user's brief
    when it listed the sections of this page, blueprints otherwise."""
    if state.selected_page == CLONE_PAGE and state.clone and state.clone.sections:
        # Sections the CloneSpec marks `skip` (the user's choice at B7) are not built (clone/spec.py).
        skipped = {k.split(":", 1)[1] for k, v in ((state.clone.spec or {}).get("overrides") or {}).items()
                   if k.startswith("section:") and v == "skip"}
        return with_uploaded_videos([Section.model_validate(s) for s in state.clone.sections if s["id"] not in skipped], state)
    theme = Theme(state.pillars.theme) if state.pillars.theme else None
    surface = Surface(state.pillars.surface) if state.pillars.surface in {x.value for x in Surface} else None
    brief = state.brief or {}
    first_page = not state.page_routes or state.page_routes.get(state.selected_page or "") == "/"
    listed = len([b for b in brief.get("sections") or [] if b.get("kind") != "hero"]) >= 3  # brief.MIN_LISTED_SECTIONS
    if listed and first_page and state.selected_page in ("landing", "home"):
        sections = sections_from_brief(brief, Layout(state.pillars.layout), theme, surface)
    else:
        sections = sections_for(state.selected_page or "", Layout(state.pillars.layout), theme, surface)
    if state.selected_page in ("landing", "home") and not (listed and first_page):
        sections = grounded(sections, state)
    if state.selected_page in ("landing", "home"):  # the named layout style, if the user chose one
        sections = restyle(sections, state.pillars.layout_style, keep_order=listed and first_page, swaps=BRIEF_SECTIONS)
        if not (listed and first_page) and state.mode != "clone":  # Creative only (agents/page_needs.py)
            sections = page_needs.complete(sections, state)
    # A Three.js scene behind an open hero: asked for in the prompt, or the precision-tech theme.
    hero = next((s for s in sections if s.id == "hero" and s.structure in SCENE_HEROES), None)
    if hero and "3D scene" not in (hero.effect or "") and (wants_3d(state.raw_prompt or "") or theme is Theme.PRECISION_TECH):
        hero.effect = f"{hero.effect or 'subtle entrance reveal'} + 3D scene (Three.js) behind the headline"
    return with_uploaded_videos(sections, state)


def grounded(sections: list[Section], state: PipelineState) -> list[Section]:
    """Once the owner filled the B4 form, a section only samples could fill is left out (a story nobody told, facts
    nobody gave), and what they did give has its place: their questions and policies on a page without an FAQ."""
    from chromaswarm.developer.real_content import RealContent, true_facts  # local: keeps planner import-light
    real = RealContent.model_validate(state.real_content or {})
    if not real.given():
        return sections
    drop = set()
    if len(true_facts(real)) < 2:
        drop.add("proof-strip")
    if not real.different:
        drop |= {"feature-story", "brand-story"}
    if not real.items:
        drop |= {"collection", "bestsellers"}
    if not (state.brief or {}).get("categories"):
        drop.add("categories")
    if not (real.faqs or real.policy):
        drop.add("faq")
    out = [s for s in sections if s.id not in drop]
    at = next((n for n, s in enumerate(out) if s.id in ("closing-cta", "site-footer")), len(out))
    if (real.faqs or real.policy) and not any(s.structure == "accordion" for s in out):
        out.insert(at, _FAQ.model_copy(deep=True))
        at += 1
    if not any(s.id == "closing-cta" for s in out):
        out.insert(at, _CLOSING.model_copy(deep=True))
    if any(a.structure == b.structure for a, b in zip(out, out[1:])):
        return sections
    body = [s for s in out[1:] if s.structure not in FULL_WIDTH and s.id != "hero"]
    for n, s in enumerate(body):
        s.surface = "alt" if n % 2 == 0 and len(body) > 1 else None
    return out


def with_uploaded_videos(sections: list[Section], state: PipelineState) -> list[Section]:
    if not any(a.get("kind") == "video" for a in state.attachments):
        return sections
    at = next((i for i, s in enumerate(sections) if s.id in ("closing-cta", "site-footer")), len(sections))
    video = Section(id="uploaded-videos", name="Video của bạn", structure="uploaded-videos",
                    content="Video người dùng cung cấp; có nút phát, âm lượng và tua; không tự phát.")
    return sections[:at] + [video] + sections[at:]


# A brief's section kinds (agents/brief.SECTION_KINDS) -> buildable sections, with their controls.
BRIEF_SECTIONS: dict[str, Section] = {
    "announcement": Section(id="announcement", name="Announcement bar", structure="announcement-bar",
                            content="One short offer line above the header",
                            interactive=[_i("announcement-close", "button", "dismiss the bar")]),
    "usp": Section(id="usp-strip", name="Brand promises", structure="usp-strip",
                   content="3-4 short promises in the user's words, each with a check mark"),
    "metrics": Section(id="proof-strip", name="Proof strip", structure="inline-metrics", content="Quantified facts"),
    "products": Section(id="bestsellers", name="Bestsellers", structure="grid-4",
                        content="Product grid 4 columns; category tabs filter for real; add to cart",
                        interactive=[_i("category-tab", "filter-tab", "filter products by category"),
                                     _i("product-card", "card", "hover"), _i("add-to-cart", "button", "add item, cart count")]),
    "collection": Section(id="collection", name="Featured collection", structure="bento",
                          content="Mixed-size tiles with real products",
                          interactive=[_i("collection-card", "card", "hover lift + quick view"),
                                       _i("quick-view-trigger", "modal-trigger", "open quick-view modal")]),
    "categories": Section(id="categories", name="Category rail", structure="horizontal-scroller",
                          content="Category names with images", interactive=[_i("category-card", "card", "navigate")]),
    "quiz": Section(id="quiz", name="Interactive picker", structure="picker-recommend",
                    content="Pick one option (e.g. skin type) -> 3 recommended products appear next to it",
                    interactive=[_i("quiz-option", "tab", "select an option, recommendations update")]),
    "story": Section(id="feature-story", name="Story / ingredients", structure="alternating-z",
                     content="3 alternating text/visual rows", effect="scroll-triggered image parallax"),
    "feature": Section(id="feature", name="Feature spotlight", structure="feature-showcase",
                       content="One highlighted feature with a wide visual",
                       interactive=[_i("feature-more", "link", "learn more")]),
    "testimonials": Section(id="testimonials", name="Testimonials", structure="testimonials",
                            content="Customer reviews (sample, replaced at handover)"),
    "faq": Section(id="faq", name="FAQ", structure="accordion", content="Concrete questions",
                   interactive=[_i("faq-item", "button", "expand / collapse, aria-expanded")]),
    "closing": Section(id="closing-cta", name="Closing CTA", structure="full-bleed-band", content="One restated offer",
                       interactive=[_i("cta-closing", "button", "same action as cta-primary")]),
}


def sections_from_brief(brief: dict, layout: Layout, theme: Theme | None, surface: Surface | None) -> list[Section]:
    """The page in the order the user described it. Header and footer always frame it; a closing
    CTA is added when the brief has none; two neighbours never share a structure (rhythm)."""
    landing = {s.id: s for s in sections_for("landing", layout, theme, surface)}
    kinds = [b["kind"] for b in brief.get("sections", []) if b.get("kind") in BRIEF_SECTIONS or b.get("kind") == "hero"]
    notes = {b["kind"]: b.get("note", "") for b in brief.get("sections", [])}
    if brief.get("announcement") and "announcement" not in kinds:
        kinds.insert(0, "announcement")
    if "hero" not in kinds:
        kinds.insert(1 if kinds[:1] == ["announcement"] else 0, "hero")
    if "closing" not in kinds:
        kinds.append("closing")
    out: list[Section] = []
    if kinds[0] == "announcement":
        out.append(BRIEF_SECTIONS["announcement"].model_copy(deep=True))
        kinds = kinds[1:]
    out.append(landing["site-header"].model_copy(deep=True))
    for kind in kinds:
        sec = landing["hero"].model_copy(deep=True) if kind == "hero" else BRIEF_SECTIONS[kind].model_copy(deep=True)
        if kind == "hero" and re.search(r"chia đôi|bất đối xứng|split|\d{2}\s*/\s*\d{2}", notes.get("hero", ""), re.I):
            sec.structure = "split-7-5"  # the user asked for a split hero
        if notes.get(kind):
            sec.content = f"{sec.content} — Yêu cầu của bạn: {notes[kind]}"
        if out and out[-1].structure == sec.structure:
            continue
        out.append(sec)
    out.append(landing["site-footer"].model_copy(deep=True))
    body = [s for s in out if s.structure not in FULL_WIDTH | {"announcement-bar", "usp-strip"} and s.id != "hero"]
    for n, s in enumerate(body):
        s.surface = "alt" if n % 2 == 0 and len(body) > 1 else None
    return out


# Landing hero by layout pillar (knowledge-base/MODERN_UI_REFERENCES.md): a varied repertoire
# instead of one split hero for every site.
#   catalog      -> split-7-5        compact, products follow right away
#   narrative    -> hero-editorial   very large headline across the page, wide image below (Linear)
#   visual-first -> hero-overlay     full-bleed photo with scrim and copy on it (Chamberlain, Marou)
#                   hero-centered    for precision-tech: product centred on a quiet panel (Apple)
# Liquid Glass needs something behind the glass: visual-first always gets the photo hero,
# with the copy on a frosted panel over it.
def hero_structure(layout: Layout, theme: Theme | None, surface: Surface | None = None) -> str:
    if layout is Layout.NARRATIVE:
        return "hero-editorial"
    if layout is Layout.VISUAL_FIRST:
        if surface is Surface.GLASS:
            return "hero-overlay"
        return "hero-centered" if theme is Theme.PRECISION_TECH else "hero-overlay"
    return "split-7-5"


FULL_WIDTH = {"sticky-bar", "footer-columns", "full-bleed-band", "full-bleed-image", "hero-overlay"}


def sections_for(slug: str, layout: Layout, theme: Theme | None = None,
                 surface: Surface | None = None) -> list[Section]:
    sections = [s.model_copy(deep=True) for s in BLUEPRINTS.get(slug, GENERIC)]
    if layout is Layout.CATALOG and slug == "landing":
        # Catalog-first landing: surface products earlier.
        sections.insert(2, sections.pop(4))
        grid = BRIEF_SECTIONS["products"].model_copy(deep=True)  # many products at once: four small cards, not a mosaic
        sections[2] = grid.model_copy(update={"id": "collection", "name": sections[2].name})
    if slug == "landing":
        hero = next(s for s in sections if s.id == "hero")
        hero.structure = hero_structure(layout, theme, surface)
    # Rhythm: content sections after the hero alternate plain / tinted background bands.
    body = [s for s in sections[1:] if s.structure not in FULL_WIDTH and s.id != "hero"]
    for n, s in enumerate(body):
        s.surface = "alt" if n % 2 == 0 and len(body) > 1 else None
    for a, b in zip(sections, sections[1:]):
        assert a.structure != b.structure, f"rhythm violation: {a.id} -> {b.id}"
    return sections


def design_inputs(state: PipelineState, project_name: str, dna: StyleDNA | None = None) -> DesignInputs:
    p = state.pillars
    theme = Theme(p.theme)
    mode, seed, user_seed = split_color(p.color or "light", theme)
    brief_accent = (state.brief or {}).get("accent")
    page = next((pg.title for pg in state.sitemap if pg.slug == state.selected_page), state.selected_page or "")
    effects = [s.effect for s in page_sections(state) if s.effect]
    clone = state.clone if state.selected_page == CLONE_PAGE else None
    return DesignInputs(
        project_name=project_name, page=page, theme=theme, layout=Layout(p.layout),
        surface=Surface(p.surface) if p.surface in {x.value for x in Surface} else Surface.FLAT, density=Density(p.margins),
        mode=mode, seed_color=seed, exact_accent=user_seed,
        # A colour the user chose is for the main buttons too ("nâu như vỏ bánh mì" must not end on a near-black button)
        brand_actions=bool(user_seed or (brief_accent and seed == brief_accent)), page_kind="app" if state.selected_page in APP_PAGES else "landing",
        base_font_px=base_font_for(p.scope or ""), persona=p.scope or "", primary_cta=extract_cta(p.scope or "") or "",
        motion_effects=effects, style_dna=dna,
        heading_font=clone.heading_font if clone else (state.brief or {}).get("heading_font"),
        body_font=clone.body_font if clone else (state.brief or {}).get("body_font"),
        clone_level=("full" if clone.owned else "structure") if clone else None,
        content_width=clone.content_width if clone else None,
        font_sources=clone.fonts if clone else [],
        lang=page_lang(state), layout_style=p.layout_style or None, mark="" if clone else mark_for(f"{state.raw_prompt or ''} {(state.real_content or {}).get('offer') or ''}"),
        extra_rules=rules_for(p.layout_style) + [f"User feedback (B7): {f}" for f in state.plan_feedback],
    )


def render_product_md(state: PipelineState, project_name: str, seed_note: str | None) -> str:
    status = {"pending": "[Chờ xây dựng]", "building": "[Đang xây dựng]", "done": "[Đã hoàn thành]"}
    lines = [
        f"# PRODUCT.md — {project_name}",
        "",
        "## 1. Chân dung người dùng & mục tiêu (Scope)",
        "",
        f"- Yêu cầu gốc (B1): “{state.raw_prompt}”",
        f"- Lĩnh vực: {state.domain}",
        f"- Người dùng & hành động chính (B3): {state.pillars.scope}",
        "",
        "## 2. Bản đồ hệ thống trang",
        "",
        *[f"- {status[pg.status if pg.slug != state.selected_page else 'building']} **{pg.title}** — {pg.purpose}"
          for pg in state.sitemap],
        "",
        "## 3. Kho tài nguyên (Assets)",
        "",
    ]
    if state.assets:
        lines += [f"- {a.kind}: {a.path_or_text}" + (f" ({a.note})" if a.note else "") for a in state.assets]
    elif not any(a.get("kind") == "image" for a in state.attachments):
        lines.append("- Chưa có ảnh sản phẩm: dùng ảnh chất lượng cao đúng chủ đề (Unsplash/Pexels hoặc tạo ảnh), "
                     "không để khung xám trống.")
    if state.attachments:
        lines += ["", "**File đã tải lên:**", *[f"- {a['name']} · {a['kind']} · {a['size']} bytes" for a in state.attachments],
                  "- Ảnh được dùng trước ảnh mẫu; logo dùng ở header/footer; video có phần phát riêng. "
                  "Tệp văn bản cung cấp nội dung tham khảo; PDF được lưu kèm, chưa tự trích nội dung."]
    clone = state.clone if state.selected_page == CLONE_PAGE else None
    for r in state.references:
        if clone and r.url == clone.url:
            level = ("Clone 100% — người dùng xác nhận đây là trang của họ: sao chép cấu trúc, chữ, ảnh"
                     if clone.owned else "Clone cấu trúc — thứ tự và bố cục section y hệt; chữ, ảnh là của người dùng")
            lines.append(f"- Trang mẫu (Clone mode, FRONTEND_STANDARDS §2.5): {r.url} — {level}.")
        else:
            lines.append(f"- Tham khảo: {r.url or r.screenshot_path} — chỉ học Design DNA, không sao chép bố cục.")
    if clone:
        lines += [f"- Ghi chú khi đọc trang mẫu: {n}" for n in clone.notes]
    if seed_note:
        lines += ["", f"> {seed_note}"]
    if not clone:  # B4 real-content form (developer/real_content.py): what is the user's, what is still a sample
        from chromaswarm.developer.real_content import RealContent
        real = RealContent.model_validate(state.real_content or {})
        lines += ["", "### Nội dung thật",
                  f"- Của bạn: {', '.join(real.given())}." if real.given() else "- Chưa có: toàn bộ chữ là chữ mẫu.",
                  *([f"- Còn là chữ mẫu, cần thay: {', '.join(real.missing())}."] if real.given() and real.missing() else [])]
    lines += [
        "",
        "## 4. Luồng liên trang",
        "",
        *[f"- `{state.selected_page}` → `{pg.slug}` ({pg.title})" for pg in state.sitemap if pg.slug != state.selected_page],
        "",
    ]
    return "\n".join(lines)


BREAKPOINTS = [(1440, 900), (1024, 768), (768, 1024), (375, 812)]


# Section structures that hold a form, a filter or a picker: the states each must render (skill, Step 2-3).
STATEFUL = {"grid-4": "lọc theo danh mục → luôn có sản phẩm; nút thêm giỏ báo số lượng",
            "sidebar-grid-4": "lọc → danh mục trống hiện lời hướng dẫn, không để trắng",
            "picker-recommend": "chưa chọn → gợi ý mặc định; đã chọn → 3 sản phẩm",
            "tabs": "tab đang chọn được đánh dấu (aria-selected), nội dung đổi theo",
            "full-bleed-band": "email sai → lỗi ngay dưới ô, giữ nguyên chữ đã nhập; đúng → lời xác nhận",
            "accordion": "mở / đóng, aria-expanded"}


def design_intent(state: PipelineState, sections: list[Section]) -> list[str]:
    """Step 2 of the user's frontend-ui skill, written before any code: the single main action,
    what is seen 1st / 2nd / 3rd, and the states every interactive section must render."""
    brief = state.brief or {}
    action = brief.get("primary_cta") or extract_cta(state.pillars.scope or "") or "(chưa rõ, dùng nút chính của trang)"
    body = [s for s in sections if s.structure not in ("announcement-bar", "sticky-bar", "footer-columns")
            and not s.id.startswith("hero")]
    hero = next((s for s in sections if s.id.startswith("hero")), None)
    order = ([f"1. **{hero.name}**: tiêu đề + nút chính “{action}”"] if hero else []) + \
            [f"{n}. **{s.name}**: {s.content}" for n, s in enumerate(body[:2], 2 if hero else 1)]
    states = [f"  - `{s.id}`: {STATEFUL[s.structure]}" for s in sections if s.structure in STATEFUL]
    return ["## 0. Ý đồ thiết kế (trước khi viết code)", "",
            f"- **Hành động chính duy nhất:** “{action}”. Chỉ nút này tô màu nhấn; mọi hành động khác là nút phụ.",
            *intent_line(state.pillars.layout_style),
            f"- **Khách hàng:** {brief.get('audience') or state.pillars.scope or '—'}",
            "- **Thứ tự mắt nhìn:**", *[f"  {o}" for o in order],
            "- **Trạng thái phải có:**", *(states or ["  - (trang tĩnh, không có form hay bộ lọc)"]),
            "- **Tự kiểm (skill frontend-ui):** dòng chữ ≤ ~70 ký tự; bo góc và cỡ chữ chỉ lấy từ thang; "
            "một cách tách bề mặt cho mỗi thẻ; mọi nút có tên; ảnh có alt; chạy được ở 375 / 768 / 1280px.", ""]


def render_plan_md(state: PipelineState, spec: DesignSpec) -> str:
    sections = page_sections(state)
    lines = [
        f"# PLAN.md — Kế hoạch triển khai trang: {spec.inputs.page}",
        "",
        *([] if state.selected_page == CLONE_PAGE else design_intent(state, sections)),
        "## 1. Cấu trúc phân vùng & nhịp thị giác",
        "",
        "| # | Section | `data-swarm-section` | Cấu trúc | Nội dung |",
        "| ---: | :--- | :--- | :--- | :--- |",
        *[f"| {n} | {s.name} | `{s.id}` | {s.structure} | {s.content} |" for n, s in enumerate(sections, 1)],
        "",
        "## 2. Phân công vi mô",
        "",
        "### Phòng DESIGN (Playwright, B8)",
        "",
    ]
    for s in sections:
        lines.append(f"- **{s.id}** — Layout Cursor: đo gutter {spec.spatial.page_gutter_desktop}px / "
                     f"section {spec.spatial.section_padding_desktop}px; Color Cursor: kiểm tra tương phản trên "
                     f"`--bg-*`; Typography Cursor: thang chữ {spec.typography.ratio}, dòng ≤72ch"
                     + (f"; **Motion/MCP Cursor (B8.1)**: {s.effect}" if s.effect else "")
                     + (f"; **Hiệu ứng từ trang mẫu**: {', '.join(s.motion)}" if s.motion else ""))
    lines += ["", "### Phòng DEVELOPER (Next.js, B9)", ""]
    for s in sections:
        comp = "".join(w.capitalize() for w in s.id.split("-"))
        ids = ", ".join(f"`{i.id}` ({i.role})" for i in s.interactive) or "—"
        lines.append(f"- `<{comp} />` — `data-swarm-section=\"{s.id}\"`; tương tác: {ids}")
    lines += ["", "## 3. Test case cho Cursor Lớn Nhất (B11)", "", "### Bài 1 — Từng nút một", ""]
    for s in sections:
        for i in s.interactive:
            lines.append(f"- [ ] `{i.id}` ({i.role}): hover đổi style · {i.behavior} · không có console.error")
    lines += [
        "",
        "### Bài 2 — Cuộn trang",
        "",
        "- [ ] Cuộn 0 → đáy → 0: header dính không che nội dung; không phần tử kẹt ở opacity 0; mọi ảnh naturalWidth > 0",
        "",
        "### Bài 3 — Responsive",
        "",
        *[f"- [ ] {w}×{h}: scrollWidth ≤ clientWidth; không chồng lấn; lề ≥ 16px; vùng chạm ≥ 44px" for w, h in BREAKPOINTS],
        "",
        "### Bài 4 — Tuân thủ DESIGN.md & chống AI Slop",
        "",
        f"- [ ] Font hiển thị = {spec.typography.heading_font} / {spec.typography.body_font}",
        f"- [ ] ≥ 95% giá trị spacing thuộc thang 8pt; màu chỉ lấy từ token `--*`",
        "- [ ] Không vi phạm 10 điều cấm (DESIGN.md §7)",
        "",
    ]
    if state.mode != "clone" and (d := state.creative_direction) and d.get("page") == state.selected_page:
        lines += ["", "## 4. Lý do thiết kế và kiểm chứng theo brief", "",
                  f"- Nguồn: {d['source']} · knowledge `{d['knowledge']['digest']}`.",
                  *[f"- **{k}**: {d[k]}" for k in ("concept", "hierarchy", "typography", "color")],
                  *[f"- **{s['id']}**: {s['purpose']} — {s['reason']}" for s in d["sections"]],
                  "", f"- [ ] Mobile: {d['responsive']}", f"- [ ] Tương tác: {d['interaction']}",
                  f"- [ ] Ảnh/tài nguyên: {d['imagery']}",
                  "- [ ] B11 đối chiếu ảnh render với hướng đã duyệt; điểm QA và điểm thẩm mỹ được báo riêng.", ""]
    return "\n".join(lines)


# Creative-only sections (work list, pricing) and the page-completeness step live in agents/page_needs.py,
# which registers its sections into BRIEF_SECTIONS on import.
from chromaswarm.agents import page_needs  # noqa: E402,F401
