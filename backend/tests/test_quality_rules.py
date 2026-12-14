"""Rules that keep a generated site right whatever the model does (Website Intelligence, P0 part):
the AI says when it is down, the brand is whole, the user's colour is on the buttons, one price
format, a photo that shows the item, and industry packs beyond shops."""

import pytest

from chromaswarm.agents import llm
from chromaswarm.agents.planner import design_inputs
from chromaswarm.developer.app_pages import format_price
from chromaswarm.developer.content import build_copy
from chromaswarm.developer.creative_copy import named_brand, site_name
from chromaswarm.developer.industry import detect
from chromaswarm.developer.photos import NO_PHOTO, TOPICS, item_photos
from chromaswarm.engines.design_spec import neutral_actions, build_design_spec
from chromaswarm.state_machine.pipeline_state import Domain, PipelineState, Pillars


# ------------------------------------------------------------------ AI provider down (402 / 401)

class Refused(Exception):
    status_code = 402


class Client:
    def __init__(self):
        self.calls = 0
        self.chat = self
        self.completions = self

    def create(self, **_):
        self.calls += 1
        raise Refused("Error code: 402 - insufficient credits")


@pytest.fixture(autouse=True)
def fresh_provider():
    llm.reset_provider_health()
    yield
    llm.reset_provider_health()


def test_a_402_pauses_the_ai_and_says_why():
    client = Client()
    chat = llm.OpenAICompatChat(llm.LLMConfig(model="m", base_url="https://openrouter.ai/api/v1"), client=client, catalogue={})
    with pytest.raises(llm.LLMError, match="402"):
        chat.complete_json("s", "u")
    with pytest.raises(llm.LLMError, match="hết hạn mức"):
        chat.complete_json("s", "u")
    assert client.calls == 1  # no second network call: every role falls back to the rules at once
    assert "402" in llm.provider_down()


def test_the_pause_ends_so_a_topped_up_account_works_again():
    llm.mark_down("https://x", "lỗi 402", now=0.0)
    assert llm.provider_down(now=10.0) == "lỗi 402"
    assert llm.provider_down(now=llm.DOWN_SECONDS + 1) is None


def test_only_lasting_errors_pause_the_ai():
    assert llm.fatal_reason(Exception("timeout")) is None
    assert "401" in llm.fatal_reason(Exception("Error code: 401 - invalid key"))


# ------------------------------------------------------------------ brand name

@pytest.mark.parametrize("prompt,brand", [
    ("mình mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán sourdough", "Bếp Nhà Mây"),
    ("quán cà phê Gác Nhỏ muốn web để khách đặt bàn", "Gác Nhỏ"),
    ("tiệm nail Hồng Nhung quận 7 đặt lịch online", "Hồng Nhung"),
    ("spa Lavender Q3", "Lavender"),
    ('shop thời trang tên "Mây & Gió"', "Mây & Gió"),
    ("Tiệm Bánh Nhà Bơ chuyên bánh kem", "Tiệm Bánh Nhà Bơ"),
    ("khách sạn boutique tại Đà Lạt", None),  # no name given: never a place or the sentence
    ("homestay Đà Lạt view đồi", None),
])
def test_the_brand_is_taken_whole_and_never_the_sentence(prompt, brand):
    assert named_brand(prompt) == brand


def test_the_tab_title_is_the_brand_not_the_opening_of_the_prompt():
    st = PipelineState(session_id="b", raw_prompt="Mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán sourdough và bánh kem")
    assert site_name(st) == "Bếp Nhà Mây"
    assert site_name(st.model_copy(update={"brief": {"brand": "Mây Bakery"}})) == "Mây Bakery"


# ------------------------------------------------------------------ the user's colour

def test_a_colour_the_user_chose_is_on_the_main_buttons():
    def spec(color):
        st = PipelineState(session_id="c", raw_prompt="tiệm bánh", domain=Domain.ECOMMERCE, selected_page="landing",
                           pillars=Pillars(theme="warm-organic", layout="catalog", color=color, margins="airy", scope="mẹ bỉm sữa"))
        return build_design_spec(design_inputs(st, "Mây"))
    assert neutral_actions(spec("light")) is True  # no colour asked for: the theme's own near-black buttons
    assert neutral_actions(spec("light #7c4a2d")) is False  # "nâu như vỏ bánh mì" -> brown buttons


# ------------------------------------------------------------------ prices

@pytest.mark.parametrize("raw,shown", [("85k", "85.000₫"), ("120000", "120.000₫"), ("1.5 triệu", "1.500.000₫"),
                                        ("Từ 200000", "Từ 200.000₫"), ("85k/hộp", "85.000₫/hộp"),
                                        ("120.000đ", "120.000₫"), ("Liên hệ", "Liên hệ"), ("45 phút", "45 phút")])
def test_prices_are_written_one_way(raw, shown):
    assert format_price(raw) == shown


def test_the_page_shows_the_shops_prices_in_one_format():
    st = PipelineState(session_id="p", raw_prompt="tiệm bánh tên Mây", domain=Domain.ECOMMERCE, selected_page="landing",
                       pillars=Pillars(scope="mẹ bỉm sữa"),
                       real_content={"items": [{"name": "Sourdough", "price": "85k"}, {"name": "Bánh kem", "price": "1,5tr"}]})
    assert [i.price for i in build_copy(st).items][:2] == ["85.000₫", "1.500.000₫"]


# ------------------------------------------------------------------ a photo that shows the item

def test_each_item_gets_a_photo_of_itself_never_another_product_or_the_hero():
    ids = TOPICS["bakery"][1]
    names = ["Sourdough nguyên cám", "Bánh mì hoa cúc", "Croissant bơ", "Bánh kem bắp", "Bánh quy bơ"]
    got = [u.split("?")[0].rsplit("/", 1)[-1] if u != NO_PHOTO else NO_PHOTO for u in item_photos("bakery", names)]
    assert got[0] == ids[2] and got[2] == ids[1] and got[3] == ids[5]  # bread, croissants, cake
    assert ids[4] not in got  # the cupcakes photo is on no card: nothing here is a cupcake
    assert ids[0] not in got  # the hero photo is not repeated on a card
    real = [g for g in got if g != NO_PHOTO]
    assert len(real) == len(set(real))  # never one photo on two items
    assert got[4] == NO_PHOTO  # no photo shows cookies: a placeholder rather than a wrong photo


def test_the_built_page_carries_those_photos():
    st = PipelineState(session_id="i", raw_prompt="mình mở tiệm bánh tên Bếp Nhà Mây", domain=Domain.ECOMMERCE,
                       selected_page="landing", pillars=Pillars(scope="mẹ bỉm sữa"))
    copy = build_copy(st)
    sourdough = next(i for i in copy.items if i.name.startswith("Sourdough"))
    assert TOPICS["bakery"][1][2] in sourdough.image


# ------------------------------------------------------------------ industries beyond shops

@pytest.mark.parametrize("text,domain,label", [
    ("Tôi muốn tạo website cho khách sạn boutique tại Đà Lạt", Domain.BOOKING, "khách sạn, homestay"),
    ("homestay view đồi", Domain.OTHER, "khách sạn, homestay"),
    ("bán căn hộ Thủ Đức", Domain.ECOMMERCE, "bất động sản"),
    ("trung tâm tiếng anh IELTS", Domain.EDTECH, "trung tâm ngoại ngữ"),
    ("studio chụp ảnh cưới", Domain.PORTFOLIO, "studio chụp ảnh"),
    ("công ty xây dựng nhà ở", Domain.OTHER, "công ty dịch vụ"),
])
def test_more_industries_get_their_own_copy(text, domain, label):
    assert detect(text, domain)["label"] == label


def test_everyday_words_are_not_taken_for_a_trade():
    assert detect("mình muốn xây dựng website giới thiệu", Domain.OTHER) is None


def test_a_hotel_books_a_room_not_a_delivery():
    st = PipelineState(session_id="h", raw_prompt="khách sạn tên Đồi Thông ở Đà Lạt", domain=Domain.BOOKING,
                       selected_page="landing", pillars=Pillars(scope="cặp đôi đi du lịch"))
    order = build_copy(st).order
    assert order.kind == "booking" and order.item_label == "Loại phòng" and order.when == "Ngày nhận phòng"
    assert not order.delivery and order.party


# ------------------------------------------------------------------ found by testing as a visitor (21/11)

def _section(structure, copy, sid="x"):
    from chromaswarm.agents.planner import Section
    from chromaswarm.developer.nextjs import render_section
    return render_section(Section(id=sid, name=sid, structure=structure, content=""), copy).content


def _bakery(**kw):
    return PipelineState(session_id="v", raw_prompt="mình mở tiệm bánh tên Bếp Nhà Mây", domain=Domain.ECOMMERCE,
                         selected_page="landing", pillars=Pillars(scope="mẹ bỉm sữa"), **kw)


def test_the_footer_lists_the_contact_with_links_and_keeps_the_copyright_apart():
    from chromaswarm.developer.order import contact_lines
    lines = contact_lines("45 Lê Đình Dương, Đà Nẵng · 6h30–20h · zalo 0905 111 222 · banh@nhamay.vn")
    assert lines == [("45 Lê Đình Dương, Đà Nẵng", ""), ("6h30–20h", ""),
                     ("Zalo 0905 111 222", "https://zalo.me/0905111222"), ("banh@nhamay.vn", "mailto:banh@nhamay.vn")]
    copy = build_copy(_bakery(real_content={"contact": "45 Lê Đình Dương · 0905 111 222"}))
    assert "45 Lê Đình Dương" not in copy.footer_line
    footer = _section("footer-columns", copy, "site-footer")
    assert "footer-contact" in footer and "tel:0905111222" in footer and "footer-bottom" in footer


def test_the_newsletter_is_sent_and_its_field_never_collapses():
    from chromaswarm.developer.nextjs import BASE_CSS
    from chromaswarm.developer.order import ORDER_ROUTE_TS
    footer = _section("footer-columns", build_copy(_bakery()), "site-footer")
    assert 'sendOrder({ source: "newsletter", contact: email })' in footer and 'placeholder="ten@email.com"' in footer
    assert '"newsletter"' in ORDER_ROUTE_TS
    assert ".row > .input { flex: 1 1 220px; }" in BASE_CSS
    assert "1.4fr 1fr 1.6fr" in BASE_CSS and "1.4fr 1fr 1fr 1.6fr" not in BASE_CSS  # no empty fourth column


def test_faq_questions_line_up_with_their_answers():
    from chromaswarm.developer.nextjs import BASE_CSS
    assert "padding: 16px 0;" in BASE_CSS.split(".faq-q {")[1].split("}")[0]


def test_quick_view_never_lowercases_the_product_name():
    bento = _section("bento", build_copy(_bakery()), "collection")
    assert "toLowerCase" not in bento and 'className="sr-only"' in bento


def test_story_rows_do_not_show_the_cards_photos_again():
    copy = build_copy(_bakery())
    assert copy.spare_images is not None and len(copy.spare_images) < 3  # bakery: 6 photos, hero + 4 cards
    rows = _section("alternating-z", copy, "feature-story")
    cards = {(i.image or "").split("?")[0] for i in copy.items}
    if copy.spare_images:  # short points beside one photo no card shows
        assert "story-points" in rows and rows.count("<Art") == 1 and copy.spare_images[0].split("?")[0] not in cards
    none = _section("alternating-z", copy.model_copy(update={"spare_images": []}), "feature-story")
    assert "z-list" in none and "<Art" not in none  # no free photo at all: text columns
    roomy = copy.model_copy(update={"spare_images": ["https://images.unsplash.com/a", "https://images.unsplash.com/b",
                                                     "https://images.unsplash.com/c"]})
    long = [(t, "Một đoạn kể đủ dài để đứng cạnh một tấm ảnh lớn: " * 5) for t, _ in roomy.story]
    assert "src={PICS[i]}" in _section("alternating-z", roomy.model_copy(update={"story": long}), "feature-story")


def test_notes_start_with_a_capital():
    copy = build_copy(_bakery(real_content={"items": [{"name": "Bánh kem", "price": "280k", "note": "đặt trước 1 ngày"}]}))
    assert copy.items[0].note == "Đặt trước 1 ngày"


def test_the_order_form_lists_prices_in_the_same_format_as_the_page():
    copy = build_copy(_bakery(real_content={"items": [{"name": "Sourdough", "price": "85k"}]}))
    assert ("Sourdough", "85.000₫") in copy.order.items
