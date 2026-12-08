"""The layout library: 41 named styles, how they are recognised, planned and drawn."""

import asyncio
import re
from pathlib import Path

import pytest

from chromaswarm.agents.chat import RuleChat
from chromaswarm.agents.consultant import RuleBasedConsultant
from chromaswarm.agents.layout_library import (STYLES, SUGGESTED, explain, layout_changes, layout_options, named_styles,
                                               render_kb, style_in_text)
from chromaswarm.agents.planner import BLUEPRINTS, BRIEF_SECTIONS, design_inputs, page_sections, render_plan_md
from chromaswarm.developer.layouts import CSS, layout_css
from chromaswarm.developer.nextjs import BY_STRUCTURE, scaffold
from chromaswarm.engines.design_spec import build_design_spec, render_design_md
from chromaswarm.state_machine.graph import Deps, PipelineRunner, feedback_changes, feedback_notice
from chromaswarm.state_machine.pipeline_state import Pillars, PipelineState, Step

KB = Path(__file__).resolve().parents[2] / "knowledge-base" / "LAYOUT_LIBRARY.md"
STYLE_IDS = list(STYLES)


def state_for(style: str | None, page: str = "landing", **kw) -> PipelineState:
    p = PipelineState(session_id="t", raw_prompt="Tiệm bánh Bếp Nhà Mây", domain="ecommerce", selected_page=page, **kw)
    p.pillars = Pillars(theme="warm-organic", layout="catalog", color="light", margins="balanced", scope="khách 25-40, bấm Đặt bánh")
    if style:
        for k, v in layout_changes(style, None).items():
            setattr(p.pillars, k, v or None)
    return p


def test_the_library_is_the_users_40_styles():
    assert [s.no for s in STYLES.values()] == list(range(1, 42)) and len(STYLES) == 41
    assert set(CSS) == set(STYLES)  # every style known is a style that can be drawn
    assert len({s.vi for s in STYLES.values()}) == 41 and len(set(CSS.values())) == 41
    assert all(i in STYLES for ids in SUGGESTED.values() for i in ids)


def test_the_document_is_the_table():
    assert KB.read_text(encoding="utf-8") == render_kb()


@pytest.mark.parametrize("sid", STYLE_IDS)
def test_every_style_is_recognised_by_its_name(sid):
    name = STYLES[sid].name
    for text in (sid, name, name.lower(), f"{name} Layout", f"làm theo {name} nhé"):
        assert style_in_text(text, answering=True) == sid
    assert style_in_text(f"Web quán cà phê, bố cục {name} nhé") == sid


@pytest.mark.parametrize("text", [
    "web app dashboard quản lý kho", "shop mỹ phẩm organic", "phong cách warm-organic", "editorial-luxury",
    "tai nghe kiểu glassmorphism", "cv cá nhân trắng đen", "phong cách sang trọng tối giản", "làm marketplace bán đồ cũ",
    "web cho sàn gỗ material", "in card visit", "không muốn bento", "đừng làm kiểu Notion"])
def test_products_materials_and_refusals_are_not_layout_styles(text):
    assert named_styles(text) == []


def test_two_styles_are_asked_about_not_chosen():
    assert named_styles("Linear-style kết hợp Bento Grid") == ["linear-style", "bento-grid"]
    assert style_in_text("Linear-style kết hợp Bento Grid") is None
    assert style_in_text("neo-brutalism layout") == "neo-brutalism"  # not also "brutalism"


@pytest.mark.parametrize("sid", STYLE_IDS)
@pytest.mark.parametrize("page", ["landing", "home"])
def test_every_style_plans_a_buildable_page(sid, page):
    p = state_for(sid, page)
    sections = page_sections(p)
    plain = page_sections(state_for(None, page))
    assert {s.id for s in sections} == {s.id for s in plain}  # nothing lost, nothing invented
    assert sections[0].id == "site-header" and sections[-1].id == "site-footer"
    assert all(a.structure != b.structure for a, b in zip(sections, sections[1:]))
    assert all(s.structure in BY_STRUCTURE for s in sections)
    hero = next(s for s in sections if s.id == "hero")
    assert hero.structure == (STYLES[sid].hero or hero.structure)
    assert STYLES[sid].name in render_plan_md(p, build_design_spec(design_inputs(p, "P")))


def test_order_and_products_first_styles():
    ids = [s.id for s in page_sections(state_for("e-commerce"))]
    assert ids.index("collection") == 2
    assert next(s for s in page_sections(state_for("e-commerce")) if s.id == "collection").structure == "grid-4"
    assert all(i in {s.id for s in BLUEPRINTS["landing"]} for s in STYLES.values() for i in s.order)
    assert all(k in BRIEF_SECTIONS for s in STYLES.values() for k in s.swap.values())


def test_the_users_own_section_order_wins():
    brief = {"sections": [{"kind": "hero"}, {"kind": "story"}, {"kind": "faq"}, {"kind": "products"}]}
    ids = [s.id for s in page_sections(state_for("e-commerce", brief=brief))]
    assert ids.index("feature-story") < ids.index("faq") < ids.index("bestsellers")


def test_no_style_changes_nothing():
    assert "no named style" in layout_css(None)
    assert page_sections(state_for(None)) == page_sections(state_for(None))
    assert "Layout style" not in render_design_md(build_design_spec(design_inputs(state_for(None), "P")))
    assert "Layout style: Swiss Grid" in render_design_md(build_design_spec(design_inputs(state_for("swiss-grid"), "P")))


SPACING = {0, 1, 2, 4, 8, 12, 16, 24, 32, 48, 64, 80, 96, 128, 256}  # 8pt scale + the side rail's width


@pytest.mark.parametrize("sid", STYLE_IDS)
def test_style_css_is_tokens_on_the_grid_and_safe_on_phones(sid):
    css = re.sub(r"/\*.*?\*/", "", layout_css(sid), flags=re.S)
    assert css.count("{") == css.count("}")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(", css), "colours must come from tokens"
    for prop, value in re.findall(r"(?<![\w-])((?:padding|margin|gap|row-gap|column-gap)[a-z-]*):\s*([^;}]+)", css):
        for px in map(int, re.findall(r"(\d+)px", re.sub(r"clamp\([^)]*\)", "", value))):
            assert px in SPACING, f"{prop}: {value}"
    # several columns only from a tablet up (a phone stays one column; product grids may show two)
    phone = re.sub(r"@(?:media \(min-width: \d+px\)|container)[^{]*\{(?:[^{}]*\{[^{}]*\})*\s*\}", "", css)
    for value in re.findall(r"grid-template-columns:\s*([^;}]+)", phone):
        assert value.strip() in ("minmax(0, 1fr)", "none", "96px minmax(0, 1fr)", "repeat(2, minmax(0, 1fr))"), value


def test_scaffold_writes_the_style_before_the_heal_layer():
    spec = build_design_spec(design_inputs(state_for("bento-grid"), "P"))
    files = {f.path: f.content for f in scaffold("P", spec)}
    assert "bento-grid" in files["app/layout.css"]
    order = files["app/layout.tsx"]
    assert order.index('"./surface.css"') < order.index('"./layout.css"') < order.index('"./heal.css"')


def drive(runner, sid, answers):
    async def go():
        await runner.start(sid)
        snap = None
        for a in answers:
            snap = await runner.answer(sid, a)
        return snap
    return asyncio.run(go())


def test_b3_offers_styles_for_this_kind_of_site_and_takes_any_of_the_40(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path))
    start = ["creative", "Mình muốn làm web bán đồ nội thất", "landing", "warm-organic", "flat"]
    snap = drive(runner, "a", start)
    values = [o["value"] for o in snap["question"]["options"]]
    assert snap["question"]["key"] == "layout" and values[:3] == ["visual-first", "narrative", "catalog"]
    assert values[3:] == list(SUGGESTED["ecommerce"])
    p = drive(runner, "b", start + ["cho mình kiểu masonry như Pinterest"])["pipeline"]
    assert p.pillars.layout_style == "masonry" and p.pillars.layout == "visual-first"
    p = drive(runner, "c", start + ["catalog"])["pipeline"]
    assert p.pillars.layout == "catalog" and p.pillars.layout_style is None
    snap = drive(runner, "d", start + ["Linear-style với Bento Grid"])  # two: asked again
    assert snap["pipeline"].pillars.layout is None and snap["question"]["key"] == "layout"


def test_a_style_named_in_the_first_message_is_not_asked_again(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path))
    snap = drive(runner, "s", ["creative", "Web bán đồ nội thất, bố cục Swiss Grid", "landing", "warm-organic", "flat"])
    assert snap["pipeline"].pillars.layout_style == "swiss-grid" and snap["question"]["key"] == "color"


def test_a_style_brings_the_material_it_needs():
    assert layout_changes("neo-brutalism", "flat") == {"layout": "catalog", "layout_style": "neo-brutalism", "surface": "brutal"}
    assert "surface" not in layout_changes("swiss-grid", "clay")


def test_feedback_changes_the_style_and_a_general_direction_clears_it():
    agent = RuleBasedConsultant()
    p = Pillars(theme="warm-organic", layout="narrative", color="light", margins="airy", scope="x", surface="flat")
    changes = feedback_changes(agent, "đổi sang bố cục Bento Grid", p)
    assert changes == {"layout": "catalog", "layout_style": "bento-grid"}
    assert "Kiểu bố cục → Bento Grid" in feedback_notice(changes)
    p.layout, p.layout_style = "catalog", "bento-grid"
    assert feedback_changes(agent, "giữ bố cục Bento Grid", p) == {}
    assert feedback_changes(agent, "đổi sang kể chuyện từng bước", p) == {"layout": "narrative", "layout_style": ""}


def test_a_question_about_a_style_is_answered_not_taken_as_the_answer():
    q = {"step": "B3", "kind": "choice", "key": "layout", "options": []}
    turn = RuleChat().respond("B3", q, {}, "", [], "Bento Grid là gì?")
    assert turn.intent == "ask" and "hộp cơm" in turn.reply
    assert RuleChat().respond("B3", q, {}, "", [], "Bento Grid").intent == "answer"
    assert explain("trang này bao giờ xong?") is None
    assert len(layout_options(None)) == 5


def test_next_pages_keep_the_style():
    p = state_for("linear-style", "catalog")
    assert p.step is Step.B1_READ_PROMPT and page_sections(p) == page_sections(state_for(None, "catalog"))
    assert design_inputs(p, "P").layout_style == "linear-style"  # composed by app/layout.css on every page


def test_the_creative_director_keeps_the_opening_of_a_named_style():
    from chromaswarm.agents.creative_director import CreativeDirector, fallback, validate, variants
    p = state_for("apple-minimalism", mode="creative")
    hero = next(s for s in page_sections(p) if s.id == "hero")
    assert variants(p, hero) == ["hero-centered"]  # the model may not trade it for another hero
    d = fallback(p)
    assert validate(d.model_dump(), p)
    p.creative_direction = CreativeDirector()(p)
    assert [(s.id, s.structure) for s in page_sections(p)] == [(x.id, x.structure) for x in d.sections]


def test_files_from_the_chat_bar_beat_the_stock_photos_and_the_drawn_interface():
    from chromaswarm.developer.content import build_copy
    p = state_for("linear-style", attachments=[
        {"id": "a", "name": "man-hinh.png", "filename": "a.png", "kind": "image"},
        {"id": "b", "name": "logo.svg", "filename": "b.svg", "kind": "logo"}])
    p.domain = "saas"
    copy = build_copy(p)
    assert copy.images == ["/media/a.png"] and copy.logo == "/media/b.svg" and not copy.product_ui
    assert copy.site["logo"] == "/media/b.svg"


def test_studio_minimal_two_tone_lead_and_the_big_name_at_the_bottom():
    """Style 41: the lead's first clause is the dark point, the footer ends on the brand name drawn by CSS
    (no text node, so QA's type-size count and screen readers skip it); both only on Creative pages."""
    from chromaswarm.developer.content import build_copy
    from chromaswarm.developer.nextjs import render_section
    from chromaswarm.agents.planner import Section
    p = state_for("studio-minimal")
    assert p.pillars.layout_style == "studio-minimal" and style_in_text("làm theo kiểu studio minimal") == "studio-minimal"
    copy = build_copy(p)
    copy.subhead = "Bánh nướng mỗi sáng tại bếp nhà, giao trong ngày cho khách quanh quận."
    hero = render_section(Section(id="hero", name="Hero", structure="hero-editorial", content=""), copy).content
    assert 'className="lead-key"' in hero and "t.search(/[,.;:]\\s/)" in hero
    footer = render_section(Section(id="site-footer", name="Footer", structure="footer-columns", content=""), copy).content
    assert 'className="footer-word" aria-hidden="true"' in footer and "data-word=" in footer
    copy.mark = ""  # Clone and older pages: unchanged markup
    assert "lead-key" not in render_section(Section(id="hero", name="Hero", structure="hero-editorial", content=""), copy).content
    assert "footer-word" not in render_section(Section(id="site-footer", name="Footer", structure="footer-columns", content=""), copy).content
    css = layout_css("studio-minimal")
    assert ".footer-word { display: block; }" in css and ".s-band { background: var(--accent); color: var(--accent-fg); }" in css
    assert "studio-minimal" not in layout_css("swiss-grid")


def test_studio_minimal_lists_the_work_by_name_and_frames_the_interface():
    from chromaswarm.agents.planner import Section
    from chromaswarm.developer.content import build_copy
    from chromaswarm.developer.nextjs import render_section
    home = state_for("studio-minimal", page="home")
    assert [s.structure for s in page_sections(home) if s.id == "bestsellers"] == ["work-list"]
    land = state_for("studio-minimal")
    assert [s.structure for s in page_sections(land) if s.id == "collection"] == ["work-list"]
    assert "work-list" not in [s.structure for s in page_sections(state_for("swiss-grid", page="home"))]
    copy = build_copy(home)
    work = render_section(Section(id="bestsellers", name="Work", structure="work-list", content=""), copy).content
    for part in ("onMouseEnter={() => setShown(i)}", "onFocus={() => setShown(i)}", "aria-pressed={i === shown}",
                 "detail(ITEMS[shown].name)", "openOrder(ITEMS[shown].name)"):
        assert part in work, part
    # software without a screenshot shows its own interface in the editorial hero too, framed by the style
    hero = render_section(Section(id="hero", name="Hero", structure="hero-editorial", content=""),
                          copy.model_copy(update={"product_ui": True})).content
    assert "<ProductPreview" in hero and "<Art" not in hero
    assert ".s-hero-editorial .pp, .s-hero .pp { border: 12px solid var(--text-primary)" in layout_css("studio-minimal")


def test_a_worded_figure_drops_the_row_one_size_and_labels_start_level():
    from chromaswarm.developer.layouts import layout_css
    from chromaswarm.developer.nextjs import BY_STRUCTURE
    _metrics = BY_STRUCTURE["inline-metrics"]  # the Creative wrapper (creative_sections) over the shared template
    from chromaswarm.agents.planner import Section
    from chromaswarm.developer.content import build_copy
    from chromaswarm.state_machine.pipeline_state import Domain, PipelineState
    s = Section(id="facts", name="Facts", structure="metrics-row", content="", interactive=[])
    base = build_copy(PipelineState(session_id="w", raw_prompt="phần mềm Sổ", domain=Domain.SAAS, selected_page="landing"))
    words = base.model_copy(update={"mark": "initial", "facts": [("14 ngày", "dùng thử"), ("Trên điện thoại", "không cần máy tính")]})
    numbers = base.model_copy(update={"facts": [("14 ngày", "dùng thử"), ("3 kênh", "bán hàng")]})
    assert 'className="metrics is-words"' in _metrics(s, words) and 'className="metrics"' in _metrics(s, numbers)
    assert 'className="metrics"' in _metrics(s, words.model_copy(update={"mark": ""}))  # Clone: the shared template as it was
    css = layout_css("studio-minimal")
    assert ".metrics.is-words .metric dt { font-size: var(--text-h2)" in css and "grid-template-rows: subgrid" in css
    assert "justify-content: space-between" not in css.split(".metric dd::before")[0].split(".s-metrics .metrics")[-1]
