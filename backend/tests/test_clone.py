"""Clone mode: reading a reference page, the B1-B7 flow, and owned-site content."""

import asyncio
from pathlib import Path

from chromaswarm.agents.planner import Interactive, Section, page_sections
from chromaswarm.clone.reader import CloneAnalysis, analyse, classify, sections_from_blocks
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.photos import CDN
from chromaswarm.state_machine.graph import Deps, PipelineRunner
from chromaswarm.state_machine.pipeline_state import Step

DEMO = (Path(__file__).parents[1] / "chromaswarm/playwright_engine/fixtures/demo_landing.html").resolve().as_uri()
PROMPT = "Shop bán gốm thủ công Bát Tràng, khách 25-40 tuổi, muốn họ bấm Nhắn tin đặt hàng"


def feat(**kw):
    base = dict(tag="section", role=None, index=1, height=500, top=0, h1=False, headings=1, nav=False, links=0,
                buttons=0, inputs=0, password=False, accordion=0, tablist=False, images=0, big_image=False,
                bg_differs=False, bg_image=False, columns=1, scroller=False, text_len=400, prices=0,
                numeric_items=0, card_widths=[], padding_y=128)
    return {"features": {**base, **kw}}


def test_blocks_are_classified_onto_buildable_structures():
    assert classify(feat(tag="header", nav=True, height=64), 0, 5) == "sticky-bar"
    assert classify(feat(h1=True, images=1), 1, 5) == "split-7-5"
    assert classify(feat(h1=True, bg_image=True), 1, 5) == "full-bleed-image"
    assert classify(feat(columns=4, numeric_items=4), 2, 5) == "inline-metrics"
    assert classify(feat(columns=4, images=4, prices=4), 2, 5) == "grid-4"
    assert classify(feat(columns=2, images=4, card_widths=[600, 300], row_items_with_img=2), 2, 5) == "bento"
    assert classify(feat(columns=4, images=0, row_items_with_img=4, card_widths=[300] * 4), 2, 5) == "bento"  # feature cards
    assert classify(feat(columns=2, images=3, card_widths=[500, 700], row_items_with_img=1), 2, 5) == "alternating-z"
    assert classify(feat(accordion=5), 3, 5) == "accordion"
    assert classify(feat(bg_differs=True, buttons=1, text_len=80), 3, 5) == "full-bleed-band"
    assert classify(feat(tag="footer", links=8), 4, 5) == "footer-columns"
    assert classify(feat(columns=2, quotes=2), 2, 6) == "testimonials"
    assert classify(feat(headings=1, height=228, text_len=60, links=2), 4, 6) == "full-bleed-band"  # closing CTA
    assert classify(feat(headings=1, height=1200, text_len=900), 2, 9) == "feature-showcase"
    assert classify(feat(columns=4, text_len=800, card_widths=[272] * 4), 2, 9) == "text-cards"


def test_section_ids_are_unique_and_a_header_is_always_present():
    secs = sections_from_blocks([feat(h1=True, images=1), feat(), feat()])
    assert [s.id for s in secs] == ["site-header", "hero", "split-5-7", "split-5-7-2"]


def test_reading_someone_elses_page_returns_no_content():
    a = asyncio.run(analyse(DEMO, owned=False))
    assert a.content is None  # the reader never returned text, links or images
    assert [s.structure for s in a.sections][:2] == ["sticky-bar", "hero-text"]  # the fixture hero has no visual
    assert a.pillars["theme"] == "editorial-luxury"  # serif headings on the reference
    assert a.pillars["color"].startswith("warm-paper #")  # warm neutrals + its accent colour
    assert a.pillars["margins"] == "airy"


def test_owned_page_content_is_read_per_section():
    a = asyncio.run(analyse(DEMO, owned=True))
    hero = a.content["sections"]["hero"]
    assert hero["heading"] == "Nội thất gỗ sồi, làm chậm để dùng lâu"
    assert "Đặt lịch xem showroom" in hero["buttons"]


def fake_reader(owned_content=None, fail=False):
    async def read(url, owned):
        if fail:
            raise RuntimeError("net::ERR_NAME_NOT_RESOLVED")
        secs = [Section(id="site-header", name="Header", structure="sticky-bar", content="x",
                        interactive=[Interactive(id="nav-logo", role="link", behavior="home")]),
                Section(id="hero", name="Hero", structure="split-7-5", content="x",
                        interactive=[Interactive(id="cta-primary", role="button", behavior="go")]),
                Section(id="grid-4", name="Lưới sản phẩm", structure="grid-4", content="x"),
                Section(id="site-footer", name="Footer", structure="footer-columns", content="x")]
        return CloneAnalysis(url=url, title="Gốm Mộc", owned=owned, sections=secs,
                             pillars={"theme": "warm-organic", "layout": "catalog", "color": "light #0f8f7f",
                                      "margins": "balanced"},
                             content=owned_content if owned else None)
    return read


async def drive(runner, sid, answers):
    await runner.start(sid)
    snap = None
    for a in answers:
        snap = await runner.answer(sid, a)
    return snap


def test_clone_flow_reaches_approval_with_the_reference_sections(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader()))
    snap = asyncio.run(drive(runner, "c1", ["clone", {"url": "gom-moc.vn", "prompt": PROMPT, "owned": False}]))
    p = snap["pipeline"]
    assert p.step is Step.B7_APPROVAL and snap["question"]["kind"] == "approval"  # B2-B6 ran on their own
    assert p.selected_page == "clone" and p.sitemap[0].title == "Bản dựng lại · Gốm Mộc"
    assert p.pillars.theme == "warm-organic" and p.pillars.layout == "catalog" and p.pillars.scope == PROMPT
    assert [s.id for s in page_sections(p)] == ["site-header", "hero", "grid-4", "site-footer"]
    assert "grid-4" in p.plan_md
    assert p.references[0].url == "https://gom-moc.vn"  # B5 learns its Style DNA from the same link


def test_clone_asks_again_for_a_bad_link_and_needs_nothing_but_the_link(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader()))
    snap = asyncio.run(drive(runner, "c2", ["clone", {"url": "khong phai link"}]))
    assert snap["question"]["kind"] == "clone_source" and "link hợp lệ" in snap["notice"]
    # A link alone goes straight to the plan: no description, no domain question.
    snap = asyncio.run(runner.answer("c2", {"url": "https://gom-moc.vn"}))
    p = snap["pipeline"]
    assert p.step.value == "B7" and p.clone.described is False and p.raw_prompt == "Dựng lại trang gom-moc.vn"
    assert p.domain is not None and p.pillars.scope


def test_kind_of_site_is_guessed_from_the_reference():
    from chromaswarm.clone.reader import guess_domain
    from chromaswarm.state_machine.pipeline_state import Domain

    def a(title, kinds=("split-7-5",)):
        return CloneAnalysis(url="https://x", title=title, owned=False, pillars={},
                             sections=[Section(id=k, name=k, structure=k, content="x") for k in kinds])
    assert guess_domain(a("Alexander Lehmann · Product Designer")) is Domain.PORTFOLIO
    assert guess_domain(a("Anything", ("sticky-bar", "grid-4"))) is Domain.ECOMMERCE
    assert guess_domain(a("Linear – The system for product development")) is Domain.OTHER
    assert guess_domain(a("Vercel: Build and deploy on the AI Cloud")) is Domain.SAAS


def test_unreachable_link_goes_back_to_the_link_question(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(fail=True)))
    snap = asyncio.run(drive(runner, "c3", ["clone", {"url": "https://khong-ton-tai.vn", "prompt": PROMPT}]))
    assert snap["pipeline"].step is Step.B1_READ_PROMPT and snap["question"]["kind"] == "clone_source"
    assert "Không mở được trang" in snap["notice"]


def test_owned_clone_uses_the_sites_own_copy_and_photos(tmp_path):
    content = {"site_title": "Gốm Mộc · Trang chủ", "sections": {
        "site-header": {"structure": "sticky-bar", "logo": "Gốm Mộc",
                        "nav": [["Gốm Mộc", "/"], ["Sản phẩm", "/san-pham"], ["Liên hệ", "#lien-he"]],
                        "items": [{"title": "Sản phẩm"}, {"title": "Liên hệ"}]},
        "hero": {"structure": "split-7-5", "heading": "Gốm làm tay, nung củi",
                 "paragraphs": ["Mỗi chiếc bát qua 12 công đoạn tại Bát Tràng."],
                 "buttons": ["Nhắn tin đặt hàng"], "images": ["https://gom-moc.vn/hero.jpg"],
                 "items": [{"title": "Gốm làm tay, nung củi"}]},
        "grid-4": {"structure": "grid-4", "heading": "Bán chạy",
                   "items": [{"title": "Bát men lam", "note": "Đường kính 12cm", "price": "180.000₫"},
                             {"title": "Đĩa men rạn", "note": "Đường kính 20cm", "price": "250.000₫"}]}}}
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(content)))
    snap = asyncio.run(drive(runner, "c4", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT, "owned": True}]))
    assert snap["question"]["key"] == "clone_owner_confirm" and "Gốm Mộc" in snap["question"]["text"]
    p = asyncio.run(runner.answer("c4", "confirm"))["pipeline"]
    assert p.clone.owner_confirmed is True
    copy = build_copy(p)
    assert copy.brand == "Gốm Mộc" and copy.headline == "Gốm làm tay, nung củi" and copy.cta == "Nhắn tin đặt hàng"
    assert [i.name for i in copy.items] == ["Bát men lam", "Đĩa men rạn"] and copy.items[0].price == "180.000₫"
    assert copy.images == ["https://gom-moc.vn/hero.jpg"] and ("Sản phẩm", "/san-pham") in copy.nav_links
    assert ("Gốm Mộc", "/") not in copy.nav_links  # the logo is not a nav item
    # header links and the hero heading never leak into the product cards
    assert all(i.name not in ("Sản phẩm", "Liên hệ", "Gốm làm tay, nung củi") for i in copy.items)


def test_not_owned_clone_keeps_the_users_own_copy(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader({"site_title": "X", "sections": {}})))
    p = asyncio.run(drive(runner, "c5", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT, "owned": False}]))["pipeline"]
    # nothing is read from a site that is not theirs: only topic-matched stock photos
    assert p.clone.content is None
    assert all(u.startswith(CDN) for u in build_copy(p).images)


def test_unclear_domain_is_asked_not_guessed_in_clone_mode(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader()))
    snap = asyncio.run(drive(runner, "c6", ["clone", {"url": "https://gom-moc.vn",
                                                       "prompt": "Trang của tiệm gốm nhà mình ở Bát Tràng"}]))
    assert snap["question"]["key"] == "domain"
    snap = asyncio.run(runner.answer("c6", "ecommerce"))
    assert snap["pipeline"].step is Step.B7_APPROVAL


def test_style_dna_reads_oklch_colours():
    """Chromium reports oklch() colours as lab(); the DNA scraper must still see the accent."""
    from chromaswarm.playwright_engine.style_dna_scraper import scrape_html

    html = """<body style="margin:0;background:oklch(97% 0.012 75);color:oklch(20% 0.015 75)">
      <section style="padding:128px 64px"><h1>Gốm</h1><p>Mô tả sản phẩm đủ dài để được tính là chữ.</p>
      <button style="background:oklch(48% 0.134 47);color:white;padding:16px 32px;border:0">Đặt hàng</button></section></body>"""
    dna = asyncio.run(scrape_html(html))
    assert dna.accents, "accent colour lost (lab() not parsed)"
    assert not dna.is_dark and dna.neutral_temperature == "warm"


def test_product_md_states_the_clone_level_and_plan_flags_approximations(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader()))
    p = asyncio.run(drive(runner, "c7", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT, "owned": False}]))["pipeline"]
    assert "Clone cấu trúc" in p.product_md and "§2.5" in p.product_md
    secs = sections_from_blocks([feat(h1=True, images=1), feat(text_len=900)])
    assert "khối nội dung gần nhất" in secs[-1].content  # an unmatched block is flagged in PLAN.md


def test_design_md_shows_the_clone_policy_not_the_anti_cloning_boundary(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader(),
                                 scrape=_fake_dna))
    p = asyncio.run(drive(runner, "c8", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT}]))["pipeline"]
    assert "Clone mode (FRONTEND_STANDARDS §2.5)" in p.design_md
    assert "Ranh giới chống sao chép" not in p.design_md


async def _fake_dna(url):
    from chromaswarm.engines.style_dna import RawStyleSample, analyze
    return analyze(RawStyleSample(source_url=url, viewport_w=1440, viewport_h=900, page_height=3000,
                                  backgrounds=[{"color": "rgb(250, 247, 240)", "area": 1e6}],
                                  texts=[{"color": "rgb(20, 20, 20)", "chars": 400, "font_family": "Inter",
                                          "font_size": 16, "font_weight": 400}],
                                  spacing=[16, 24, 32], block_padding=[128], radii=[8], border_count=2,
                                  shadow_count=0, backdrop_blur_count=0, motion=[]))


def test_sections_of_the_same_kind_never_repeat_sample_copy():
    from chromaswarm.developer.content import copy_for
    from chromaswarm.state_machine.pipeline_state import Domain, PipelineState

    copy = build_copy(PipelineState(session_id="x", raw_prompt="phần mềm quản lý", domain=Domain.SAAS))
    seq = ["alternating-z", "split-5-7", "feature-showcase", "split-5-7", "text-cards"]
    used = []
    for i, st in enumerate(seq):
        n = {"alternating-z": 3, "text-cards": 3}.get(st, 1)
        used += [t for t, _ in copy_for(st, seq[:i], copy).story[:n]]
    assert len(used) == 9 and len(set(used[:6])) == 6  # the first 6 rows are all different
    assert "vật liệu" not in " ".join(used)  # SaaS copy, not the furniture story


def test_testimonials_with_css_quote_marks_are_recognised():
    """Quote marks drawn with ::before and 'Role, Company' lines (as on linear.app)."""
    import urllib.parse

    card = ('<a href="#" class="t"><p class="q">This tool changed how our whole team plans and ships every week.</p>'
            '<span>Jane Tran</span><span>Head of Engineering, Acme</span></a>')
    html = ("<style>body{margin:0;font:16px sans-serif} .t{display:block;width:500px;padding:24px}"
            ".q::before{content:'“'} .row{display:flex;gap:24px;padding:48px}</style>"
            "<header><nav><a href='/'>Brand</a></nav></header>"
            "<section><h1>Hero heading</h1><p>Some text here for the hero section.</p></section>"
            f"<section class='row'>{card}{card}</section>"
            "<footer><a>a</a><a>b</a><a>c</a><a>d</a></footer>")
    a = asyncio.run(analyse("data:text/html," + urllib.parse.quote(html), owned=False))
    assert "testimonials" in [s.structure for s in a.sections]


def test_two_column_page_and_loose_headings():
    """Product-page layout (as on themex.studio): promo strip, nav, content column of headings and
    figures, side column with the h1 buy box. The h1 box becomes the hero; loose headings join the
    block after them only within the same column; nothing is lost."""
    import urllib.parse

    fig = "<figure style='margin:0;height:300px;display:flex;gap:16px'><img style='width:300px;height:280px' src='data:image/gif;base64,R0lGODlhAQABAAAAACw='><img style='width:300px;height:280px' src='data:image/gif;base64,R0lGODlhAQABAAAAACw='></figure>"
    html = ("<style>body{margin:0;font:16px sans-serif}.wrap{display:flex;gap:40px;padding:0 64px}"
            ".main{width:860px}.side{width:420px}</style>"
            "<div style='height:40px'>Ưu đãi có hạn</div>"
            "<header style='height:80px'><nav><a href='/'>Brand</a><a>Docs</a></nav></header>"
            f"<div class='wrap'><div class='main'>{fig}<h2>Mẫu trang</h2><p>Mô tả các mẫu trang có sẵn trong theme.</p>{fig}"
            "<h2>Hỗ trợ</h2><p>Chúng tôi trả lời trong vòng 24 giờ qua email và form liên hệ.</p></div>"
            "<div class='side'><div style='height:300px'><h1>Kyoto</h1><a>Mua ngay</a><a>Xem demo</a></div></div></div>"
            "<footer><a>a</a><a>b</a><a>c</a><a>d</a></footer>")
    a = asyncio.run(analyse("data:text/html;charset=utf-8," + urllib.parse.quote(html), owned=True))
    ids = [s.id for s in a.sections]
    # the promo strip is kept as the announcement bar, nav kept, side-column h1 moved up as hero
    assert ids[:3] == ["announcement", "site-header", "hero"]
    headings = [a.content["sections"][i].get("heading") for i in ids]
    assert "Mẫu trang" in headings and "Hỗ trợ" in headings  # loose headings kept, not glued to the buy box
    assert a.content["sections"]["hero"]["heading"] == "Kyoto"


def test_consecutive_picture_blocks_become_one_gallery():
    from chromaswarm.clone.reader import group_blocks

    pic = lambda **kw: feat(**{"images": 2, "text_len": 10, **kw})  # noqa: E731
    blocks = [feat(tag="header", nav=True, height=80), feat(h1=True, images=1), pic(lead_text=30, text_len=40),
              pic(), pic(), feat(text_len=600), pic(images=8, lead_text=20, text_len=30), feat(tag="footer", links=8)]
    groups = group_blocks(blocks)
    assert ([2, 3, 4], "gallery") in groups and ([6], "gallery") in groups  # 3 figures merged; 8-photo grid alone
    assert ([5], None) in groups and ([1], None) in groups
    secs = sections_from_blocks(blocks)
    gallery = next(s for s in secs if s.structure == "gallery")
    assert gallery.count == 6 and gallery.sources == [2, 3, 4] and "gộp 3 khối ảnh" in gallery.content


def test_personal_site_sections_logo_strip_list_rows_and_tall_header():
    # kyoto.themex.studio: a 240px header (logo + menu + avatar), "featured on" logos, posts with dates.
    assert classify(feat(tag="header", nav=True, height=240, links=20, columns=2), 0, 10) == "sticky-bar"
    assert classify(feat(height=240, links=20), 0, 10) != "sticky-bar"  # a tall plain block is not a header
    assert classify(feat(height=181, columns=4, images=3, logos=4, text_len=11, row_items_with_img=3), 2, 10) == "logo-strip"
    assert classify(feat(height=447, rows=7, headings=8, text_len=379, links=8), 4, 10) == "list-rows"
    assert classify(feat(height=447, rows=7, images=4, row_items_with_img=0), 4, 10) != "list-rows"  # media: not a list


def test_list_rows_and_logo_strip_render_with_live_controls():
    from chromaswarm.developer.content import copy_for
    from chromaswarm.developer.nextjs import render_section
    from chromaswarm.state_machine.pipeline_state import Domain, PipelineState
    state = PipelineState(session_id="s", raw_prompt="Trang cá nhân của một nhà thiết kế", domain=Domain.PORTFOLIO)
    copy = build_copy(state)
    assert copy.rows and all(meta for _, meta in copy.rows)  # sample rows carry a meta (date)
    rows = render_section(Section(id="list-rows", name="Danh sách", structure="list-rows", content="x",
                                  interactive=[Interactive(id="list-row", role="link", behavior="open")]), copy).content
    assert 'data-swarm-id="list-more"' in rows and "useState" in rows and "list-row-" in rows
    logos = render_section(Section(id="logo-strip", name="Dải logo", structure="logo-strip", content="x", count=4), copy).content
    assert logos.count("Logo {i + 1}") == 1 and "length: 4" in logos
    # A second list on the page continues the pool instead of repeating the first one.
    assert copy_for("list-rows", ["list-rows"], copy).rows != copy.rows


def test_text_only_hero_and_narrow_column_are_kept(monkeypatch):
    from chromaswarm.agents.planner import design_inputs
    from chromaswarm.clone.reader import build_analysis
    from chromaswarm.engines.design_spec import build_design_spec, render_design_md
    import chromaswarm.clone.reader as reader
    monkeypatch.setattr(reader, "derive_pillars", lambda *a: {})  # pillars are not under test here
    StyleDNA = lambda: None  # noqa: E731
    assert classify(feat(h1=True), 1, 5) == "hero-text"
    assert classify(feat(h1=True, images=1), 1, 5) == "split-7-5"
    hero = feat(h1=True, index=1, inputs=1, text_len=200)
    raw = {"url": "https://example.com", "title": "Ví dụ", "content_width": 787,
           "blocks": [feat(tag="header", nav=True, height=120, index=0), hero, feat(tag="footer", links=6, index=2)]}
    a = build_analysis(raw, StyleDNA(), owned=False)
    assert a.content_width == 784
    signup = next(s for s in a.sections if s.structure == "hero-text")
    assert [i.id for i in signup.interactive] == ["hero-email", "hero-signup"]
    wide = build_analysis({**raw, "content_width": 1280}, StyleDNA(), owned=False)
    assert wide.content_width is None  # a normal-width page keeps the density preset
    # The measured column reaches DESIGN.md / tokens.css through the spec engine.
    from chromaswarm.state_machine.pipeline_state import CloneSource, PipelineState
    state = PipelineState(session_id="s", raw_prompt="x", selected_page="clone",
                          clone=CloneSource(url="https://example.com", content_width=784))
    state.pillars.theme, state.pillars.layout, state.pillars.color, state.pillars.margins = "warm-organic", "catalog", "light", "balanced"
    spec = build_design_spec(design_inputs(state, "Ví dụ"))
    assert spec.spatial.container_max == 784 + 2 * spec.spatial.page_gutter_desktop
    assert "đo từ trang mẫu" in render_design_md(spec)


def test_exact_copy_request_is_explained_once_never_asked(tmp_path):
    from chromaswarm.clone.reader import wants_exact_copy
    assert wants_exact_copy("yêu cầu giống hoàn toàn 100% từ giao diện đến effect")
    assert wants_exact_copy("copy y hệt trang này") and not wants_exact_copy(PROMPT)
    exact = PROMPT + ", giống 100% trang mẫu"
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader({"sections": {}})))
    notices: list[str] = []

    async def seen(snap):
        if snap.get("notice"):
            notices.append(snap["notice"])

    async def run():
        await runner.start("e1")
        await runner.answer("e1", "clone")
        return await runner.answer("e1", {"url": "https://gom-moc.vn", "prompt": exact, "owned": False}, seen)
    snap = asyncio.run(run())
    p = snap["pipeline"]
    # No question about ownership: most people clone someone else's page. Straight on to the plan.
    assert p.step.value == "B7" and p.clone.exact_requested and p.clone.owned is False and p.clone.content is None
    assert any("không được chép" in n and "template" in n for n in notices)


def test_declining_ownership_at_confirmation_drops_the_read_content(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader({"site_title": "Gốm Mộc", "sections": {}})))
    asyncio.run(drive(runner, "d1", ["clone", {"url": "https://gom-moc.vn", "prompt": PROMPT, "owned": True}]))
    p = asyncio.run(runner.answer("d1", "structure"))["pipeline"]
    assert p.clone.owned is False and p.clone.content is None and p.clone.owner_confirmed is False


def test_reading_notice_lists_what_will_not_match():
    from chromaswarm.clone.reader import clone_limits
    a = CloneAnalysis(url="https://x.vn", title="X", owned=False, pillars={},
                      notes=["Font 'Switzer' được giữ nguyên nhưng không có dấu tiếng Việt: chữ có dấu hiển thị bằng Be Vietnam Pro.",
                             "Font 'Brand Sans' là font riêng của trang mẫu (không có nguồn tải miễn phí); dùng font gần giống của preset."],
                      sections=[Section(id="a", name="A", structure="split-5-7",
                                        content="Dựng lại từ section #2 — chưa có mẫu đúng kiểu, dựng bằng khối nội dung gần nhất (§2.5 quy tắc 4)")])
    limits = " | ".join(clone_limits(a))
    assert "font Switzer được giữ" in limits and "Be Vietnam Pro" in limits and "font Brand Sans là font riêng" in limits
    assert "1 section" in limits and "của bạn" in limits


def test_reference_fonts_are_kept_with_a_vietnamese_fallback():
    from chromaswarm.clone.fonts import font_note, resolve_font
    from chromaswarm.clone.reader import build_analysis

    def fake(responses):
        return lambda url: next(((200, css) for host, css in responses.items() if host in url), (400, ""))
    google_vi = fake({"fonts.googleapis.com": "/* vietnamese */ @font-face {} /* latin */ @font-face {}"})
    inter = resolve_font("Inter", google_vi)
    assert (inter.provider, inter.vietnamese, inter.fallback) == ("google", True, "Be Vietnam Pro")
    latin = resolve_font("Instrument Serif", fake({"fonts.googleapis.com": "/* latin */ @font-face {}"}))
    assert latin.provider == "google" and not latin.vietnamese and latin.fallback == "Playfair Display"
    share = resolve_font("Switzer", fake({"api.fontshare.com": "@font-face {}"}))
    assert share.provider == "fontshare" and "fontshare.com" in share.css_url
    gone = resolve_font("Brand Sans", fake({}))
    # A licensed font no free host serves: the closest free font of its kind stands in, and the user is told.
    assert (gone.family, gone.original) == ("Be Vietnam Pro", "Brand Sans") and "font riêng" in font_note(gone)
    assert font_note(resolve_font("Inter", google_vi)) is None
    assert resolve_font("Inter Website", google_vi).family == "Inter"  # a site-renamed copy of a free font

    raw = {"url": "https://x.vn", "title": "X", "heading_font": "Instrument Serif", "body_font": "Brand Sans",
           "blocks": [feat(tag="header", nav=True, height=80, index=0), feat(h1=True, index=1), feat(tag="footer", links=6, index=2)]}
    a = build_analysis(raw, StyleDNA_stub(), owned=False, fonts={"Instrument Serif": latin, "Brand Sans": gone})
    assert a.heading_font == "Instrument Serif" and a.body_font == "Be Vietnam Pro"  # licensed body font: free stand-in
    assert [f["family"] for f in a.fonts] == ["Instrument Serif", "Be Vietnam Pro"]
    assert any("Playfair Display" in n for n in a.notes) and any("Brand Sans" in n for n in a.notes)


def StyleDNA_stub():
    from tests.test_fidelity import dna
    return dna()


def test_picture_led_reference_warns_and_takes_the_users_photos_and_words(tmp_path):
    import base64
    from chromaswarm.clone.content_slots import image_slots, needs_content, save_images
    from chromaswarm.state_machine.pipeline_state import Domain

    secs = [Section(id=i, name=i, structure=k, content="x", count=c) for i, k, c in
            [("site-header", "sticky-bar", 0), ("hero", "full-bleed-image", 1), ("feature-showcase", "feature-showcase", 1),
             ("bento", "bento", 4), ("site-footer", "footer-columns", 0)]]
    assert [s.count for s in image_slots(secs)] == [1, 1, 4]
    assert needs_content(secs, 0.4, portfolio=False) and needs_content(secs[:2], 0.0, portfolio=True)
    assert not needs_content(secs[:2], 0.1, portfolio=False)
    # Many picture slots alone never ask (a software page's screenshots stay exact-size skeletons).
    assert not needs_content(secs, 0.24, portfolio=False) and needs_content(secs, 0.36, portfolio=False)

    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()
    names = save_images([{"slot": "hero", "data": png}, {"slot": "x", "data": "data:text/html;base64,PGI+"},
                         {"slot": "../../etc", "data": png}], tmp_path / "uploads")
    assert len(names) == 2 and all(name.endswith(".png") for name in names)
    assert not (tmp_path / "uploads").exists()

    async def reader(url, owned):
        return CloneAnalysis(url=url, title="Alex · Product Designer", owned=False, sections=secs, media_share=0.4,
                             pillars={"theme": "editorial-luxury", "layout": "visual-first", "color": "light #2238c7",
                                      "margins": "airy"})
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=reader))
    snap = asyncio.run(drive(runner, "pc1", ["clone", {"url": "https://alex.example"}]))
    q = snap["question"]
    assert q["kind"] == "clone_content" and "không chép ảnh và nội dung" in q["text"] and "6 chỗ đặt ảnh" in q["text"]
    assert [o["value"] for o in q["options"]] == ["hero", "feature-showcase", "bento"]
    snap = asyncio.run(runner.answer("pc1", {"images": [{"slot": "hero", "data": png}],
                                             "texts": {"name": "Minh Anh Studio", "headline": "Thiết kế phần mềm B2B",
                                                       "projects": "Cổng đặt tour\nQuản lý đội tàu", "evil": "x"}}))
    p = snap["pipeline"]
    assert p.step.value == "B7" and len(p.clone.user_images) == 1 and "evil" not in p.clone.user_texts
    copy = build_copy(p)
    assert copy.brand == "Minh Anh Studio" and copy.headline == "Thiết kế phần mềm B2B" and copy.images == [f"/media/{p.clone.user_images[0]}"]
    assert [c.name for c in copy.cards[:2]] == ["Cổng đặt tour", "Quản lý đội tàu"]
    from chromaswarm.attachments import AttachmentStore
    assert len(AttachmentStore(tmp_path, "pc1").list()) == 1 and p.domain is Domain.PORTFOLIO
    assert not (tmp_path / "pc1" / "uploads").exists()


def test_skipping_the_content_step_keeps_the_template_samples(tmp_path):
    secs = [Section(id="hero", name="Hero", structure="full-bleed-image", content="x", count=1),
            Section(id="gallery", name="G", structure="gallery", content="x", count=8)]

    async def reader(url, owned):
        return CloneAnalysis(url=url, title="Gallery", owned=False, sections=secs, media_share=0.5,
                             pillars={"theme": "warm-organic", "layout": "catalog", "color": "light", "margins": "balanced"})
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=reader))
    asyncio.run(drive(runner, "pc2", ["clone", {"url": "https://g.example"}]))
    p = asyncio.run(runner.answer("pc2", {"images": [], "texts": {}}))["pipeline"]
    assert p.step.value == "B7" and p.clone.content_asked and not p.clone.user_images
    assert build_copy(p).brand.startswith("[")


def test_clone_spec_is_built_at_b2_and_a_section_skipped_at_b7_leaves_the_plan(tmp_path):
    runner = PipelineRunner(Deps(artifacts_root=tmp_path, clone_reader=fake_reader()))
    snap = asyncio.run(drive(runner, "cs1", ["clone", {"url": "gom-moc.vn", "prompt": PROMPT, "owned": False}]))
    p = snap["pipeline"]
    assert p.clone.spec and any(i["id"] == "section:grid-4" for i in p.clone.spec["items"])
    assert "CloneSpec" in p.clone.brief and (tmp_path / "cs1" / "artifacts" / "CLONE_BRIEF.md").exists()
    snap = asyncio.run(runner.answer("cs1", {"spec": {"section:grid-4": "skip"}}))
    p = snap["pipeline"]
    assert p.step is Step.B7_APPROVAL and "Lưới sản phẩm: không dựng" in snap["notice"]
    assert [s.id for s in page_sections(p)] == ["site-header", "hero", "site-footer"]
    assert "grid-4" not in p.plan_md and "⛔" in p.clone.brief
