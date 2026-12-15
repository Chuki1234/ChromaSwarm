"""Sample copy follows what the business sells, not only the kind of site (developer/industry.py)."""

import pytest

from chromaswarm.developer.content import build_copy
from chromaswarm.developer.copywriter import facts_for, validate
from chromaswarm.developer.industry import (
    BAKERY,
    BEAUTY,
    CAFE,
    CLINIC,
    FASHION,
    FOOD,
    FURNITURE,
    HAIR,
    NAIL,
    RESTAURANT,
    RULES,
    SAAS_BOOKING,
    SAAS_HR,
    SAAS_LMS,
    SAAS_SALES,
    SPA,
    detect,
    stray,
)
from chromaswarm.developer.real_content import fields
from chromaswarm.qa.ai_tells import copy_tells
from chromaswarm.state_machine.pipeline_state import Domain, Pillars, PipelineState

E, B = Domain.ECOMMERCE, Domain.BOOKING


@pytest.mark.parametrize("prompt,domain,pack", [
    ("mình mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán bánh mì sourdough", E, BAKERY),
    ("shop quần áo trẻ em tên Bé Mon ở Sơn Trà", E, FASHION),  # "Trà" in a place name is not tea
    ("bán cà phê rang mộc Cầu Đất online", E, FOOD),
    ("mỹ phẩm thuần chay cho da nhạy cảm", E, BEAUTY),
    ("web bán đồ nội thất gỗ sồi", E, FURNITURE),
    ("quán cà phê Gác Nhỏ muốn web để khách đặt bàn", B, CAFE),
    ("quán lẩu bò cho nhóm bạn", B, RESTAURANT),
    ("tiệm nail Hồng Nhung quận 7", B, NAIL),
    ("salon tóc nam nữ Cầu Giấy", B, HAIR),
    ("nha khoa gia đình ở Thanh Khê", B, CLINIC),
    ("spa gội đầu dưỡng sinh quận 3", B, SPA),
    ("web bán hàng online", E, None),
    ("đặt lịch tư vấn tài chính", B, None),
    ("Phần mềm Sổ Nhanh giúp quán nhỏ quản lý đơn hàng và kho trên điện thoại", Domain.SAAS, SAAS_SALES),
    ("app đặt lịch cho tiệm tóc và spa", Domain.SAAS, SAAS_BOOKING),
    ("phần mềm chấm công và tính lương", Domain.SAAS, SAAS_HR),
    ("nền tảng khóa học online cho giáo viên", Domain.SAAS, SAAS_LMS),
    ("công cụ quản lý dự án cho nhóm", Domain.SAAS, None),
])
def test_the_prompt_picks_the_industry(prompt, domain, pack):
    assert detect(prompt, domain) is pack


def state(prompt: str, domain: Domain) -> PipelineState:
    return PipelineState(session_id="i", raw_prompt=prompt, domain=domain, selected_page="landing",
                         pillars=Pillars(scope="mấy mẹ bỉm sữa 25-40 tuổi, muốn họ bấm đặt bánh"))


@pytest.mark.parametrize("pattern,pack,domains", RULES, ids=[p["label"] for _, p, _ in RULES])
def test_every_pack_is_clean_and_stays_in_its_industry(pattern, pack, domains):
    word = pattern.pattern.split("(?:")[1].split("|")[0]
    copy = build_copy(state(f"web cho {word} Mây", domains[0]))
    assert copy.headline == pack["headline"]
    text = " ".join([copy.headline, copy.subhead, copy.closing, *[f"{a} {b}" for a, b in copy.facts],
                     *[f"{i.name} {i.note}" for i in copy.items + copy.cards], *[f"{q} {a}" for q, a in copy.faqs],
                     *[f"{t} {b}" for t, b in copy.story], *[q for q, _ in copy.quotes]])
    assert stray(text, pack) == []
    assert copy_tells(copy, proof=False) == []
    assert all(f.placeholder for f in fields(domains[0], pack))


@pytest.mark.parametrize("domain", [E, B, Domain.OTHER])
def test_neutral_samples_name_no_industry(domain):
    copy = build_copy(state("web bán hàng online", domain))
    text = " ".join([copy.headline, copy.subhead, copy.closing, *[f"{a} {b}" for a, b in copy.facts],
                     *[f"{q} {a}" for q, a in copy.faqs], *[f"{t} {b}" for t, b in copy.story],
                     *[f"{i.name} {i.note}" for i in copy.cards], *[t for t, _ in copy.tabs]])
    assert stray(text, None) == []


def test_bakery_page_and_form_are_about_bread():
    st = state("mình mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán bánh mì sourdough", E)
    copy = build_copy(st)
    assert copy.items[0].name == "Sourdough nguyên cám" and copy.categories[0] == "Bánh mì"
    assert not copy.subhead.startswith("Dành cho")  # the owner's description of customers stays off the hero
    assert copy.cta == "Đặt bánh"
    form = " ".join(f.placeholder for f in fields(E, BAKERY))
    assert "bánh" in form.lower() and "gỗ" not in form


def test_stray_words_only_count_when_the_user_did_not_write_them():
    assert stray("Lắp đặt tại nhà, bảo hành 2 năm", BAKERY) == ["lắp đặt", "bảo hành"]
    assert stray("Bảo hành 2 năm", BAKERY, user="bánh kem bảo hành vị ngon 2 năm") == []
    assert stray("Lắp đặt tại nhà", FURNITURE) == []


def test_copywriter_sends_back_a_field_written_for_another_industry():
    st = state("mình mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán bánh mì sourdough", E)
    base = build_copy(st)
    facts = facts_for(st, base)
    assert facts["nganh"] == "tiệm bánh"
    raw = {"brand": base.brand, "eyebrow": "Tiệm bánh", "headline": "Bánh ra lò mỗi sớm",
           "subhead": "Giao tận nhà, lắp đặt miễn phí.", "closing": base.closing,
           "story": [[t, b] for t, b in base.story], "items": [[i.name, i.note] for i in base.items],
           "cards": [], "faqs": [[q, a] for q, a in base.faqs], "categories": base.categories}
    out = validate(raw, base, facts)
    assert out["subhead"] == base.subhead and out["headline"] == "Bánh ra lò mỗi sớm"


def test_a_software_page_shows_its_own_records_and_a_screen_per_row():
    from chromaswarm.developer.creative_sections import screen_props
    copy = build_copy(state("Phần mềm Sổ Nhanh giúp quán nhỏ quản lý đơn hàng và kho trên điện thoại", Domain.SAAS))
    assert copy.preview_nav[:2] == ["Đơn hàng", "Kho"] and "Đơn" in copy.preview_rows[0][0]
    screens = screen_props(copy)[:3]  # the story rows take the first three; the feature list may use the rest
    assert len(screens) == 3 and len({sc["title"] for sc in screens}) == 3
    assert [sc["on"] for sc in screens] == [0, 1, 3]  # orders, stock, report: each row lights its own menu item
    assert len({sc["rows"][0]["name"] for sc in screens}) == 3


def test_a_software_feature_list_shows_each_features_own_screen_never_a_stock_photo():
    from chromaswarm.agents.planner import BRIEF_SECTIONS
    from chromaswarm.developer.creative_sections import feature_screens
    from chromaswarm.developer.nextjs import BY_STRUCTURE
    copy = build_copy(PipelineState(session_id="f", raw_prompt="Phần mềm Sổ Nhanh quản lý đơn hàng và kho",
                                    domain=Domain.SAAS, selected_page="landing", mode="creative"))
    shown = {sc["title"]: sc["rows"][0]["name"] for sc in feature_screens(copy, [i.name for i in copy.cards])}
    assert shown["Nhập hàng"].startswith("Áo thun") and shown["Khách hàng"].startswith("Chị Thảo")
    for kind in ("work", "collection"):
        sec = BRIEF_SECTIONS[kind]
        tsx = BY_STRUCTURE[sec.structure](sec, copy)
        assert "{...FEATURES_SHOWN[" in tsx and "<Art label={it.name} src={it.image}" not in tsx, kind
        assert 'import { ProductPreview } from "@/components/ProductPreview"' in tsx
    clone = copy.model_copy(update={"mark": ""})  # Clone: the shared template as it was
    assert "FEATURES_SHOWN" not in BY_STRUCTURE["bento"](BRIEF_SECTIONS["collection"], clone)


def test_a_feature_list_never_draws_a_screen_the_page_already_shows_whole():
    """Story rows show the first screens whole, the hero the overview: a feature on one of those gets the list view."""
    from chromaswarm.developer.creative_sections import feature_screens, screen_props
    copy = build_copy(PipelineState(session_id="g", raw_prompt="Phần mềm Sổ Nhanh quản lý đơn hàng và kho",
                                    domain=Domain.SAAS, selected_page="landing", mode="creative"))
    story = [sc["title"] for sc in screen_props(copy)[:min(3, len(copy.story))]]
    shown = feature_screens(copy, [i.name for i in copy.cards])
    whole = [(tuple(map(tuple, sc["figures"])), tuple(r["name"] for r in sc["rows"])) for sc in shown if sc.get("view") != "list"]
    assert len(whole) == len(set(whole))  # no screen whole twice inside the list
    rows_of = {sc["title"]: tuple(r["name"] for r in sc["rows"]) for sc in screen_props(copy)}
    for sc in shown:
        if sc.get("view") != "list":
            assert tuple(r["name"] for r in sc["rows"]) not in {rows_of[t] for t in story}, sc["title"]


def test_a_tooth_mark_needs_the_word_rang_beside_a_dental_word():
    """"t-rang" … "chụp sản p-ham" once drew a tooth for a wedding photo studio."""
    from chromaswarm.developer.icons import mark_for
    assert mark_for("Trang portfolio cho studio chụp ảnh cưới Khoảnh Khắc, Chụp sản phẩm") == "camera"
    assert mark_for("phòng khám răng hàm mặt") == mark_for("chăm sóc răng miệng") == "tooth"
    assert mark_for("cà phê rang xay") == "bean"


def test_a_photo_studio_shows_photographs_each_package_its_own():
    from chromaswarm.developer import photos as ph
    text = "Trang portfolio cho studio chụp ảnh cưới tên Khoảnh Khắc"
    topic = ph.topic_of(text, Domain.PORTFOLIO)
    assert topic == "photography" and ph.topic_of("portfolio thiết kế đồ họa", Domain.PORTFOLIO) == "studio"
    pics = ph.item_photos(topic, ["Chụp chân dung", "Chụp gia đình", "Chụp sản phẩm", "Ảnh cưới ngoại cảnh"], text)
    subject = [ph.SUBJECTS[u.split("?")[0].rsplit("/", 1)[1]][0] for u in pics]
    assert subject[0] == "chân dung" and subject[1] == "gia đình" and subject[2] == "sản phẩm" and "cưới" in subject[3]
    assert len(set(pics)) == 4 and ph.topic_ids(topic, text)[0] not in {u.split("?")[0].rsplit("/", 1)[1] for u in pics}


def test_category_tiles_never_show_a_product_cards_photo():
    from chromaswarm.agents.planner import BRIEF_SECTIONS
    from chromaswarm.developer.creative_sections import category_icons
    from chromaswarm.developer.nextjs import BY_STRUCTURE
    copy = build_copy(PipelineState(session_id="c", raw_prompt="Web cho tiệm bánh ngọt tên Bánh Nhà Mây, bán bánh kem và bánh mì",
                                    domain=Domain.ECOMMERCE, selected_page="home", mode="creative"))
    sec = BRIEF_SECTIONS["categories"]
    few = BY_STRUCTURE[sec.structure](sec, copy.model_copy(update={"spare_images": []}))
    assert "<Art" not in few and "CAT_ICONS" in few and 'import { Icon }' in few and "cat-tile" in few
    spare = [f"https://images.unsplash.com/photo-{n}?q=1" for n in range(len(copy.categories))]
    many = BY_STRUCTURE[sec.structure](sec, copy.model_copy(update={"spare_images": spare, "story": []}))
    assert "src={CAT_PICS[i]}" in many and all(u in many for u in spare)
    assert category_icons(["Bánh mì", "Bánh ngọt", "Bánh kem", "Hộp quà"]) == ["bread", "box", "cake", "tag"]


def test_a_category_photo_shows_what_the_category_says_or_the_row_is_drawn():
    from chromaswarm.developer.creative_sections import category_photos
    cdn = "https://images.unsplash.com/"
    family, headphones, wedding = (cdn + p + "?q" for p in ("photo-1511895426328-dc8714191300", "photo-1505740420928-5e560c06d30e",
                                                            "photo-1519741497674-611481863552"))
    assert category_photos(["Gia đình", "Sản phẩm", "Cưới"], [headphones, wedding, family]) == [family, headphones, wedding]
    assert category_photos(["Chân dung", "Gia đình", "Sản phẩm"], [family, headphones, wedding]) == []  # no portrait
    assert category_photos(["Massage", "Da mặt"], [cdn + "photo-x?q", cdn + "photo-y?q"]) == [cdn + "photo-x?q", cdn + "photo-y?q"]


def test_shop_pages_keep_heading_levels_and_say_which_photo_is_shown():
    """Catalog: the cards' names follow the h1 as h2 (no h1 → h3). PDP: each thumbnail says whether it is the
    photo shown (aria-pressed), and the price is not a paragraph in the heading font."""
    from chromaswarm.agents.planner import BLUEPRINTS
    from chromaswarm.developer.nextjs import BY_ID, BY_STRUCTURE
    copy = build_copy(PipelineState(session_id="s", raw_prompt="Cửa hàng nội thất Mộc Gia bán bàn ghế gỗ",
                                    domain=Domain.ECOMMERCE, selected_page="catalog", mode="creative"))
    grid_sec = next(s for s in BLUEPRINTS["catalog"] if s.structure == "sidebar-grid-4")
    grid = BY_STRUCTURE["sidebar-grid-4"](grid_sec, copy)
    assert '<h2 className="t-h4">' in grid and "<h3" not in grid
    pdp_sec = next(s for s in BLUEPRINTS["pdp"] if s.id == "product-main")
    pdp = BY_ID["product-main"](pdp_sec, copy)
    assert "aria-pressed={img === i}" in pdp and '<p className="t-h3">' not in pdp
    assert "<h3" in BY_STRUCTURE["sidebar-grid-4"](grid_sec, copy.model_copy(update={"mark": ""}))  # Clone as it was


def test_a_web_address_used_as_the_name_keeps_its_ending_and_no_form_example_is_another_trade():
    from chromaswarm.developer.creative_copy import named_brand
    assert named_brand("Web bán Gundam GunplaVN.net") == "GunplaVN.net"
    assert named_brand("phần mềm StockPilot cho kho") == "StockPilot"
    neutral = {f.key: f.placeholder for f in fields(Domain.ECOMMERCE)}
    assert "bánh" not in neutral["policy"]


def test_a_shop_outside_food_never_speaks_of_dishes():
    """'món' is a food word: a Gundam shop (no industry pack) gets neutral words in its list, buttons and closing
    line; a food shop keeps its own."""
    import re
    from chromaswarm.agents.planner import BLUEPRINTS
    from chromaswarm.developer.nextjs import BY_STRUCTURE
    def page(prompt):
        st = PipelineState(session_id="m", raw_prompt=prompt, domain=Domain.ECOMMERCE, selected_page="landing", mode="creative")
        copy = build_copy(st)
        tsx = "".join(BY_STRUCTURE[s.structure](s, copy) for s in BLUEPRINTS["landing"])
        return tsx + " ".join(i.name for i in copy.items) + copy.closing
    assert not re.search(r"\bmón\b", page("Web bán Gundam GunplaVN.net"))
    assert re.search(r"\bmón\b", page("Tiệm cơm nhà làm giao tận nơi, đồ ăn healthy"))


def test_app_pages_have_one_h1_a_reason_for_every_disabled_slot_and_a_gallery_of_fresh_photos():
    from chromaswarm.agents.planner import BLUEPRINTS
    from chromaswarm.developer.nextjs import BY_ID, BY_STRUCTURE

    def code(domain, page, structure=None, sid=None, prompt="Spa Lá Trà đặt lịch gội đầu dưỡng sinh"):
        copy = build_copy(PipelineState(session_id="a", raw_prompt=prompt, domain=domain, selected_page=page, mode="creative"))
        sec = next(s for s in BLUEPRINTS[page] if (s.structure == structure if structure else s.id == sid))
        return (BY_ID.get(sec.id) or BY_STRUCTURE[sec.structure])(sec, copy), copy

    booking, _ = code(Domain.BOOKING, "booking", "booking-flow")
    assert "<h1" in booking and "<h2 className=\"t-h2\">Đặt lịch hẹn" not in booking
    assert "<h3" not in booking  # no level skipped under the h1
    assert booking.count('aria-describedby={day === null || full ? "bk-time-hint" : undefined}') == 1 and 'id="bk-time-hint"' in booking
    mine, _ = code(Domain.BOOKING, "my-bookings", "data-table")
    assert '<h1 className="t-h2">Lịch hẹn của bạn</h1>' in mine
    recent, _ = code(Domain.SAAS, "dashboard", "data-table", prompt="Phần mềm quản lý kho")
    assert "<h2" in recent and "<h1" not in recent  # under the figures' h1
    # a sign-in page keeps the site's header (brand + the way back)
    assert BLUEPRINTS["login"][0].id == "site-header" and BLUEPRINTS["account"][0].id == "site-header"
    # gallery: after the hero and the story rows' photos (Creative); Clone keeps its own indexes
    gal, copy = code(Domain.PORTFOLIO, "project", "gallery", prompt="Studio chụp ảnh cưới Minh Anh")
    assert f"tone={{i + {1 + min(len(copy.story), 3)}}}" in gal


def test_form_pages_may_shrink_to_a_phone_and_no_class_is_shared_with_a_table_button():
    """A text field's default width must not widen a one-column form past a 320px phone; the catalog's sort box does
    not reuse the table's `.sort` button class (it made the label look clickable)."""
    from chromaswarm.developer import app_pages
    from chromaswarm.developer.creative_sections import _title_count
    from chromaswarm.agents.planner import BLUEPRINTS
    css = app_pages.CSS if hasattr(app_pages, "CSS") else open(app_pages.__file__, encoding="utf-8").read()
    assert ".split > .checkout, .split > .stack { min-width: 0; }" in css
    assert "grid-template-columns: 112px minmax(0, 1fr)" in css and ".cart-line .product-meta { flex-wrap: wrap" in css
    copy = build_copy(PipelineState(session_id="c", raw_prompt="Cửa hàng nội thất Mộc Gia", domain=Domain.ECOMMERCE,
                                    selected_page="catalog", mode="creative"))
    sec = next(s for s in BLUEPRINTS["catalog"] if s.structure == "title-with-count")
    assert 'sort-box' in _title_count(sec, copy) and 'className="row t-body sort"' not in _title_count(sec, copy)
