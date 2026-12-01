"""A Creative page is a complete product: every item pictured, a drawn mark, icons, a headline that says what is sold."""

import pytest

from chromaswarm.developer import icons
from chromaswarm.developer.copywriter import says_what
from chromaswarm.developer.photos import HEROES, SUBJECTS, TOPICS, item_photos, topic_ids
from chromaswarm.developer.site import icon_svg


@pytest.mark.parametrize(("text", "mark"), [("Bán cà phê rang", "bean"), ("phòng khám răng", "tooth"), ("tiệm bánh mì", "bread"), ("shop hoa tươi", "flower")])
def test_mark_says_the_trade(text: str, mark: str) -> None:
    assert icons.mark_for(text) == mark and icons.paths(mark)


def test_a_pack_is_not_a_phone_call() -> None:
    assert icons.meaning("Đổi hàng Gói rách") != "phone"
    assert icons.meaning("Gọi cho chúng tôi") == "phone"


def test_icon_set_is_complete() -> None:
    assert all(icons.paths(m) for m in icons.ICONS)
    assert len(set(icons.distinct(["Giao hàng", "Giờ mở cửa", "Đổi trả"]))) == 3


def test_favicon_draws_the_mark_or_the_initial() -> None:
    assert "<path" in icon_svg("Nhà Dốc", "#111111", "#ffffff", "bean")
    assert ">N</text>" in icon_svg("Nhà Dốc", "#111111", "#ffffff")


ROASTERY = "Xưởng rang cà phê ở Đà Lạt, bán cà phê hạt online"


def test_roastery_items_all_get_their_own_photo() -> None:
    names = ["Arabica Cầu Đất", "Robusta Honey", "Cà phê phin", "Cold brew"]
    pics = item_photos("coffee", names, ROASTERY)
    assert "-" not in pics and len(set(pics)) == 4
    assert not any(topic_ids("coffee", ROASTERY)[0] in u for u in pics)  # never the hero's


def test_hero_follows_the_business() -> None:
    assert topic_ids("coffee", ROASTERY)[0] == HEROES["coffee"][0][1]
    assert topic_ids("coffee", "quán cà phê nhỏ")[0] == TOPICS["coffee"][1][0]
    assert all(pid in TOPICS[t][1] and pid in SUBJECTS for t, rows in HEROES.items() for _, pid in rows)


def test_headline_must_name_what_is_sold() -> None:
    facts = {"mo_ta_du_an": ROASTERY, "noi_dung_that": {"offer": "Cà phê rang theo đơn", "items": [{"name": "Arabica Cầu Đất"}]}}
    assert not says_what("Rang mỗi tuần, gửi tới nhà bạn", facts)
    assert says_what("Cà phê rang theo đơn từ Đà Lạt", facts)
    assert says_what("Anything", {"mo_ta_du_an": ""})  # nothing known: nothing demanded


def test_photo_bot_uses_only_what_the_look_approves() -> None:
    from types import SimpleNamespace

    from chromaswarm.developer.photo_bot import PhotoBot
    bot = PhotoBot.__new__(PhotoBot)
    bot.text = SimpleNamespace(complete_json=lambda *a, **k: {"queries": {"A": "a", "B": "b"}})
    bot.vision = SimpleNamespace(complete_json=lambda *a, **k: {"picks": {"A": 1, "B": 1}})  # B claims A's photo
    bot.search = lambda q: [{"url": f"https://x/{q[0]}.jpg", "creator": "c", "license": "cc0", "source": "s", "needs_credit": False}]
    bot.fetch = lambda cands: [(c, "img") for c in cands]
    from chromaswarm.state_machine.pipeline_state import PipelineState
    out = bot.for_items(PipelineState(session_id="s"), ["A", "B"])
    assert list(out) == ["A"] and out["A"]["url"] == "https://x/a.jpg"


def test_controls_are_drawn_by_the_site() -> None:
    from chromaswarm.developer.order import ORDER_DIALOG_TSX
    assert not any(x in ORDER_DIALOG_TSX for x in ("<select", 'type="number"', 'type="date"', 'type="time"'))
    assert "<Select" in ORDER_DIALOG_TSX and "<Stepper" in ORDER_DIALOG_TSX


def test_pressing_a_product_photo_opens_it() -> None:
    from chromaswarm.developer import nextjs
    from test_quality_rules import _bakery, _section
    from chromaswarm.developer.content import build_copy
    copy = build_copy(_bakery())
    for structure in ("bento", "grid-4"):
        tsx = _section(structure, copy, "collection")
        assert "photo-open" in tsx and "quick-view-order" in tsx
    assert "QUICK_VIEW" in vars(nextjs)


def test_the_users_photo_wish_leads_the_search() -> None:
    from chromaswarm.developer.photo_bot import brief_text, photo_key
    from chromaswarm.state_machine.pipeline_state import PipelineState
    s = PipelineState(session_id="s", raw_prompt="Bán cà phê")
    asked = s.model_copy(update={"plan_feedback": ["đổi ảnh sang xưởng rang, tông sáng", "chữ to hơn"]})
    assert "xưởng rang" in brief_text(asked) and "chữ to hơn" not in brief_text(asked)
    assert photo_key(s) != photo_key(asked)


def test_art_director_leaves_finished_parts_alone() -> None:
    from chromaswarm.developer.stylist import FINISHED
    for sel in (".metrics .metric .icon", ".faq-item", ".grid-4 article.product img", ".icon-chip"):
        assert FINISHED.search(sel)
    assert not FINISHED.search(".split .t-lead")


def test_curated_photo_of_the_item_beats_the_searched_one_and_authors_are_credited() -> None:
    from test_quality_rules import _bakery
    from chromaswarm.developer.content import build_copy
    from chromaswarm.developer.photos import stock_photos
    p = _bakery(real_content={"items": [{"name": "Sourdough", "price": "85k"}, {"name": "Món lạ zzz", "price": "90k"}]})
    found = {n: {"url": f"https://x/{i}.jpg", "creator": "Lan", "needs_credit": True} for i, n in enumerate(["Sourdough", "Món lạ zzz"])}
    pool = [{"url": u, "creator": "", "needs_credit": False} for u in stock_photos(p.raw_prompt, p.domain)]
    copy = build_copy(p.model_copy(update={"item_photos": found, "page_photos": pool}))
    by = {i.name: i.image for i in copy.items}
    assert "unsplash" in by["Sourdough"] and by["Món lạ zzz"]
    if by["Món lạ zzz"] == "https://x/1.jpg":
        assert "Lan" in copy.footer_line


def test_headline_turns_in_two_tones() -> None:
    from chromaswarm.developer.nextjs import _TURN
    assert _TURN.match("Cà phê rang theo đơn từ Nhà Dốc") and not _TURN.match("Cà phê sạch")
