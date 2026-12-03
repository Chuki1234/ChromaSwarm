"""Defects found by the UI comparison of 2026-12-01 (research/ui-compare/BAO_CAO.md, part 5)."""

import json
import re


from chromaswarm.agents.planner import page_sections
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.copywriter import facts_for, validate
from chromaswarm.developer.motion_js import SCENE_TSX
from chromaswarm.developer.nextjs import render_section
from chromaswarm.developer.order import ORDER_DIALOG_TSX, VI, OrderSpec, order_file
from chromaswarm.developer.real_content import parse, true_facts, unbacked
from chromaswarm.developer.site import SiteInfo, site_file
from chromaswarm.developer.stylist import validate_css
from chromaswarm.developer.variants import VARIANTS
from chromaswarm.state_machine.pipeline_state import Pillars, PipelineState
from tests.test_layouts import state_for

SPA = {"items": "Gội đầu dưỡng sinh | 250.000đ | 60 phút\nChăm sóc da | 450.000đ | 75 phút", "contact": "88 Võ Văn Tần, Quận 3, TP.HCM · 9h–21h · 0909 333 444",
       "faqs": "Có cần đặt trước không? | Nên đặt trước 2 giờ", "policy": "Đổi lịch | Báo trước 3 giờ, không mất phí"}


def spa(content=SPA, page="home"):
    p = PipelineState(session_id="t", raw_prompt="Trang đặt lịch spa tên Lá Sen ở Quận 3", domain="booking", selected_page=page,
                      real_content=parse(content).model_dump() if content else None)
    p.pillars = Pillars(theme="editorial-luxury", layout="visual-first", color="light", margins="airy", scope="nữ 25-45, bấm Đặt lịch")
    return p


def test_empty_lists_are_typed_so_the_production_build_compiles():
    site, order = site_file(SiteInfo(name="A")).content, order_file(OrderSpec(kind="lead", brand="A", title="B", item_label="")).content
    assert "SITE: Site" in site and "policy: [string, string][]" in site
    assert "ORDER: Order" in order and "items: [string, string][]" in order


def test_the_owners_questions_and_policies_are_on_the_page():
    ids = [s.id for s in page_sections(spa())]
    assert "faq" in ids and "closing-cta" in ids and ids[-1] == "site-footer"
    copy = build_copy(spa())
    assert copy.faqs == [("Có cần đặt trước không?", "Nên đặt trước 2 giờ"), ("Đổi lịch", "Báo trước 3 giờ, không mất phí")]
    assert ("Chính sách", "/chinh-sach") in copy.footer_links  # every kind of site, not only a shop


def test_sections_only_samples_could_fill_are_left_out():
    ids = [s.id for s in page_sections(spa())]
    assert not {"brand-story", "categories"} & set(ids)
    assert {"brand-story", "categories"} <= {s.id for s in page_sections(spa(None))}  # nothing given: the samples, as before
    shop = state_for(None, real_content=parse({"items": "Bánh A | 10.000đ\nBánh B | 20.000đ"}).model_dump())
    assert not {"feature-story", "proof-strip", "faq"} & {s.id for s in page_sections(shop)}
    brief = {"sections": [{"kind": "hero"}, {"kind": "story"}, {"kind": "faq"}, {"kind": "products"}]}
    listed = state_for(None, brief=brief, real_content=shop.real_content)
    assert "feature-story" in {s.id for s in page_sections(listed)}  # sections the user listed always stay


def test_facts_come_from_the_owner_only():
    assert true_facts(parse(SPA)) == [("Đổi lịch", "Báo trước 3 giờ, không mất phí"), ("9h–21h", "giờ mở cửa"), ("Quận 3, TP.HCM", "88 Võ Văn Tần")]
    assert build_copy(spa()).facts == true_facts(parse(SPA))
    assert build_copy(spa()).items[0].tag == ""  # no "Bán chạy" nobody measured


def test_promises_the_owner_did_not_make_are_not_written():
    assert unbacked("Phòng riêng, xác nhận trong 15 phút, không dùng chất bảo quản", "") == ["Phòng riêng", "xác nhận trong", "không dùng chất bảo quản", "15"]
    assert unbacked("Không chất bảo quản", "bánh không chất bảo quản") == []
    p = spa()
    base = build_copy(p)
    raw = {"brand": "Lá Sen", "eyebrow": "Spa Quận 3", "headline": "Một giờ cho riêng bạn", "subhead": "Phòng riêng cho từng khách, xác nhận trong 15 phút.",
           "closing": "Chọn giờ và đặt lịch.", "story": [["a", "b"]] * len(base.story), "items": [["x", "y"]] * len(base.items),
           "cards": [["x", "y"]] * len(base.cards), "categories": ["c"] * len(base.categories), "faqs": [["q", "a"]] * len(base.faqs)}
    out = validate(raw, base, facts_for(p, base))
    assert out["subhead"] == base.subhead and "Phòng riêng" not in base.subhead
    assert not unbacked(" ".join([base.headline, base.subhead, base.closing]), json.dumps(p.real_content, ensure_ascii=False))
    assert facts_for(p, base)["ban_mau_hien_tai"] == {}


def test_no_list_heading_claims_a_popularity():
    for p, sid in ((state_for(None), "collection"), (spa(), "bestsellers")):
        sec = next(s for s in page_sections(p) if s.id == sid)
        code = render_section(sec, build_copy(p), "x").content
        assert not re.search("nhiều nhất|LIST_", code)


def test_the_eyes_cannot_leave_a_lone_card_or_touch_the_menu_button():
    css = VARIANTS["bento"][0].for_section("collection")
    ok, rejected = validate_css(css, ["collection"])
    assert ":nth-child(4):last-child" in ok and not rejected
    ok, _ = validate_css('[data-swarm-section="site-header"] .nav-toggle { display: flex; }', ["site-header"])
    assert "nav-toggle" not in ok


def test_forms_mark_required_fields_check_on_blur_and_keep_what_was_typed():
    assert ORDER_DIALOG_TSX.count("<Req />") + ORDER_DIALOG_TSX.count(" required") >= 6 and "onBlur" in ORDER_DIALOG_TSX and VI["required"]
    assert "sessionStorage" in ORDER_DIALOG_TSX and "writeDraft(null)" in ORDER_DIALOG_TSX  # forgotten once sent
    assert '=== "back_forward") openOrder' in ORDER_DIALOG_TSX  # a reload never covers the page with the form
    footer = next(s for s in page_sections(spa()) if s.id == "site-footer")
    assert "onBlur" in render_section(footer, build_copy(spa()), "x").content


def test_search_filter_and_scene():
    p = state_for(None)
    nav = render_section(page_sections(p)[0], build_copy(p), "x").content
    assert 'role="search"' in nav and "ORDER.items.filter" in nav and 'e.key !== "/"' in nav
    sec = next(s for s in page_sections(state_for("e-commerce")) if s.id == "collection")
    copy = build_copy(state_for("e-commerce"))
    copy = copy.model_copy(update={"items": [i.model_copy(update={"category": c}) for i, c in zip(copy.items, copy.categories)]})
    assert 'searchParams.set("loc"' in render_section(sec, copy, "x").content
    assert "Dừng chuyển động" in SCENE_TSX and "paused" in SCENE_TSX


def test_a_street_number_is_not_an_opening_hour():
    facts = true_facts(parse({"contact": "30 Hai Bà Trưng, Ninh Kiều, Cần Thơ · 8h–19h · 0939 444 555"}))
    assert facts == [("8h–19h", "giờ mở cửa"), ("Ninh Kiều, Cần Thơ", "30 Hai Bà Trưng")]


def test_software_speaks_the_owners_offer_not_a_sample_trade():
    p = state_for(None, real_content=parse({"offer": "Kho Gọn đếm hàng và nhắc hàng sắp hết", "different": "Quét mã bằng điện thoại | Không cần máy quét"}).model_dump())
    p.domain, p.raw_prompt = "saas", "Phần mềm quản lý kho tên Kho Gọn"
    copy = build_copy(p)
    assert copy.headline == "Kho Gọn đếm hàng và nhắc hàng sắp hết" and copy.subhead == "Quét mã bằng điện thoại."
    assert "14" not in copy.closing


def test_the_closing_band_keeps_its_ground_and_a_repair_never_darkens_the_page():
    from chromaswarm.agents.creative_director import fallback
    from chromaswarm.design.dept import TokenFile, fix_contrast
    from chromaswarm.playwright_engine.swarm import ColorReading, Rect
    p = state_for(None, mode="creative")
    d = fallback(p).model_dump()
    for s in d["sections"]:
        if s["id"] == "closing-cta":
            s["surface"] = "alt"
    p.creative_direction = {**d, "page": "landing"}
    assert next(s for s in page_sections(p) if s.id == "closing-cta").surface is None
    tokens = TokenFile(":root {\n  --bg-primary: oklch(97.0% 0.012 75.0);\n  --text-primary: oklch(18.0% 0.015 75.0);\n}\n")
    reading = ColorReading(fg="oklch(97% 0.012 75)", bg="oklch(94.5% 0.014 75)", font_size=16, font_weight=400, rect=Rect(x=0, y=0, w=1, h=1), wcag=1.1, apca=5)
    assert fix_contrast(tokens, reading) is None and "97.0%" in tokens.css
