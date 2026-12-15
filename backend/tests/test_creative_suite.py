"""Creative suite (qa/creative_suite.py): answers, probe and checks, offline (no build, no network)."""
import asyncio
from types import SimpleNamespace

import pytest

from chromaswarm.qa import creative_suite as suite

GOOD = """<!doctype html><html lang="vi"><head><style>
body{margin:0;font:18px/1.5 sans-serif} section{width:100%} p{max-width:60ch}
a,button{display:inline-block;min-width:48px;min-height:48px}
</style></head><body>
<header data-swarm-section="site-header" style="margin:0 24px"><a href="/">Mộc Gia</a></header>
<main>
<section data-swarm-section="hero"><h1>Bàn gỗ sồi</h1><p>Bàn gỗ sồi đặt làm theo kích thước phòng của bạn, giao tận nhà trong ba tuần.</p>
<button>Đặt lịch xem showroom</button>
<p style="max-width:none">48h giao nội thành · 30 ngày đổi trả miễn phí · 2 năm bảo hành tận nơi</p></section>
<section data-swarm-section="pricing"><h2>Bảng giá</h2><div class="pp">Đơn hàng 32</div><div class="pp">Tồn kho 248</div></section>
</main></body></html>"""

BAD = """<!doctype html><html lang="vi"><head><style>
body{margin:0;font:13px/1.5 sans-serif}
a,button{font-size:12px}
.wide{width:2000px;height:10px}
</style></head><body>
<header data-swarm-section="site-header"><a href="/">Tên mẫu</a></header>
<div style="height:1200px"></div>
<main>
<section data-swarm-section="hero" style="width:50%;margin-left:16px"><h1>A</h1><h1>B</h1><h4>C</h4>
<p>Một đoạn chữ rất dài chạy hết bề ngang màn hình mà không có giới hạn độ dài dòng, khiến mắt người đọc phải đi quá xa từ đầu dòng tới cuối dòng rồi quay lại.</p>
<button>Đặt lịch xem showroom</button><img src="data:image/png;base64,AAAA"></section>
<section data-swarm-section="feature"><div class="pp">Đơn hàng 32</div><div class="pp">Đơn hàng 32</div><div class="wide"></div></section>
</main></body></html>"""

EXPECT = {"brand": "Mộc Gia", "cta": "Đặt lịch xem showroom"}


def probe(html: str, width: int) -> dict:
    from playwright.async_api import async_playwright

    async def go():
        async with async_playwright() as pw:
            browser = await pw.chromium.launch()
            page = await browser.new_page(viewport={"width": width, "height": suite.HEIGHTS[width]})
            await page.set_content(html, wait_until="load")
            found = await page.evaluate(suite.PROBE.read_text(encoding="utf-8"), EXPECT)
            await browser.close()
            return found
    return asyncio.run(go())


def test_concepts_are_complete_and_cover_every_kind_of_site():
    concepts = suite.load()
    assert len({c["name"] for c in concepts}) == len(concepts)
    assert {c["answers"]["domain"] for c in concepts} >= {"ecommerce", "saas", "booking", "edtech", "portfolio"}
    for c in concepts:
        a = c["answers"]
        assert {"domain", "selected_page", "theme", "layout", "color", "margins", "scope"} <= set(a), c["name"]
        assert c["expect"]["brand"] in c["prompt"] and c["expect"]["cta"] in a["scope"], c["name"]
    # every visual pillar value is exercised at least once
    assert {c["answers"]["theme"] for c in concepts} == {"editorial-luxury", "precision-tech", "warm-organic", "neo-brutalist"}
    assert {c["answers"]["margins"] for c in concepts} == {"airy", "balanced", "dense"}
    assert {c["answers"]["layout"] for c in concepts} == {"visual-first", "narrative", "catalog"}
    assert {c["answers"]["color"].split()[0] for c in concepts} == {"light", "warm-paper", "dark"}


def test_reply_answers_each_question_from_the_concept():
    answers = {"theme": "warm-organic", "selected_page": "home"}
    assert suite.reply({"key": "mode"}, answers, "p") == "creative"
    assert suite.reply({"key": "raw_prompt"}, answers, "Làm web") == "Làm web"
    assert suite.reply({"key": "theme"}, answers, "p") == "warm-organic"
    assert suite.reply({"key": "assets", "kind": "assets"}, answers, "p")["done"] is True
    grouped = {"key": "pillars", "groups": [{"key": "theme"}, {"key": "surface", "options": [{"value": "flat"}]}]}
    assert suite.reply(grouped, answers, "p") == {"pillars": {"theme": "warm-organic", "surface": "flat"}}
    assert suite.reply({"key": "extra", "recommended": "x", "options": [{"value": "y"}]}, answers, "p") == "x"
    with pytest.raises(ValueError):
        suite.reply({"key": "unknown", "kind": "text"}, answers, "p")


def test_probe_passes_a_clean_page():
    m = probe(GOOD, 1440)
    assert m["overflow"] == 0 and m["narrow"] == [] and m["h1"] == 1 and m["headingSkips"] == 0
    assert m["brand"] and m["ctaFound"] == 1 and m["ctaAbove"]
    assert m["broken"] == 0 and m["noAlt"] == 0 and m["screens"] == 2 and m["dupScreens"] == 0
    assert m["smallBody"] == 0 and 0 < m["longestLine"] <= suite.MAX_LINE  # a short line in a full-width box is short


def test_probe_finds_each_seeded_defect():
    m = probe(BAD, 375)
    assert m["overflow"] > 0                    # 2000px block
    assert "hero" in m["narrow"]                # a section at half the window
    assert m["h1"] == 2 and m["headingSkips"] == 1
    assert not m["brand"]                       # the header shows a placeholder name
    assert m["ctaFound"] == 1 and not m["ctaAbove"]  # pushed under a 1200px spacer
    assert m["broken"] == 1 and m["noAlt"] == 1
    assert m["dupScreens"] == 1
    assert m["smallBody"] == 1 and m["smallTaps"] >= 1


def facts(**over) -> dict:
    base = {"overflow": 0, "narrow": [], "brand": True, "ctaFound": 1, "ctaAbove": True, "sections": ["hero", "pricing"],
            "smallTaps": 0, "smallBody": 0, "h1": 1, "headingSkips": 0, "longestLine": 70, "typeSizes": [14, 16, 24],
            "radii": [8], "broken": 0, "noAlt": 0, "dupImages": 0, "screens": 0, "dupScreens": 0}
    return {**base, **over}


def test_checks_turn_measurements_into_named_results():
    p = SimpleNamespace(qa_passed=True, escalated_to_user=False)
    m = {w: facts() for w in suite.WIDTHS}
    ok = suite.checks(p, None, m, {"sections": ["pricing"]})
    assert all(ok.values()) and "has-pricing" in ok and "no-repeated-screen" not in ok and ok["photo-matches-card"]
    m[320] = facts(overflow=40, smallTaps=3)
    m[1440] = facts(screens=3, dupScreens=1, longestLine=100)
    bad = suite.checks(p, None, m, {"sections": ["faq"]})
    assert [k for k, v in bad.items() if not v] == ["has-faq", "no-overflow-320", "taps-320", "line-length", "no-repeated-screen"]
    assert suite.checks(p, "npm exploded", {}, {}) == {"built": False}


def test_only_a_check_that_passed_before_counts_as_worse():
    before = {"built": True, "one-h1": True, "line-length": False}
    now = {"built": True, "one-h1": False, "line-length": True, "new-check": False}
    assert suite.compare(now, before) == (["one-h1"], ["line-length"])
    assert suite.compare(now, None) == ([], [])


def test_a_card_photo_must_show_what_the_card_says():
    family, scene = "photo-1511895426328-dc8714191300", "photo-1471341971476-ae15ff5dd4ea"
    assert suite.wrong_photos([{"alt": "Chụp gia đình", "src": family}, {"alt": "Bất kỳ", "src": scene},
                               {"alt": "Ảnh của bạn", "src": "own-upload.jpg"}]) == []
    assert suite.wrong_photos([{"alt": "Chân dung", "src": family}]) == ["Chân dung ← gia đình"]


def test_every_page_of_every_kind_of_site_is_in_the_suite():
    """The first pages plus `pages` cover each sitemap page once at least (23 pages, 5 kinds of site)."""
    from chromaswarm.agents.consultant import SITEMAPS
    from chromaswarm.state_machine.pipeline_state import Domain
    covered: dict[str, set[str]] = {}
    for c in suite.load():
        dom = c["answers"]["domain"]
        slugs = {s for s, _, _ in SITEMAPS[Domain(dom)][0]}
        assert c["answers"]["selected_page"] in slugs and set(c.get("pages", [])) <= slugs, c["name"]
        assert c["answers"]["selected_page"] not in c.get("pages", []), c["name"]
        covered.setdefault(dom, set()).update([c["answers"]["selected_page"], *c.get("pages", [])])
    for dom, pages in SITEMAPS.items():
        if dom.value in covered:
            assert covered[dom.value] == {s for s, _, _ in pages[0]}, dom


def test_the_driver_builds_the_first_page_then_each_further_page_through_b12(tmp_path):
    """Offline: the fake runtime of test_build; every page gets its own route and its own result."""
    from tests.test_build import FakeBuild
    concept = next(c for c in suite.load() if c["name"] == "booking-spa")
    fake = FakeBuild()
    pages, _ = asyncio.run(suite.build(concept, tmp_path, runtime=fake))
    assert [(p.slug, p.first, p.error) for p in pages] == [("home", True, None), ("services", False, None),
                                                         ("booking", False, None), ("my-bookings", False, None)]
    assert [p.url for p in pages] == ["http://localhost:3999/", "http://localhost:3999/services",
                                      "http://localhost:3999/booking", "http://localhost:3999/my-bookings"]
    assert all(p.qa_passed for p in pages) and "start:/booking" in fake.log


def test_further_pages_skip_the_first_pages_own_checks():
    p = SimpleNamespace(qa_passed=True, escalated_to_user=False)
    m = {w: facts() for w in suite.WIDTHS}
    later = suite.checks(p, None, m, {"sections": ["pricing"]}, first=False)
    assert "cta-present" not in later and "has-pricing" not in later and later["has-content"]
    page = SimpleNamespace(first=False, slug="cart")
    assert suite.page_dir(suite.ROOT, "shop", page).name == "shop--cart"
    assert suite.baseline_of({"baseline": {"cart": {"built": True}}}, "cart", False) == {"built": True}
