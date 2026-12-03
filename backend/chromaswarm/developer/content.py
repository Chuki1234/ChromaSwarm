"""Page copy for the rule-based Developer department.

Without an LLM the copy is assembled from what the user actually said (prompt,
CTA, audience, assets such as "Slogan: ...") plus restrained domain defaults.
Every default is marked in PRODUCT.md as sample content to replace at B12.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel

from chromaswarm.agents.consultant import extract_cta, project_title
from chromaswarm.developer.i18n import CLONE_PLACEHOLDERS_EN, copy_en, page_lang
from chromaswarm.developer.industry import pack_for as industry_pack
from chromaswarm.developer.order import OrderSpec, order_spec
from chromaswarm.developer.photo_bot import credit_line
from chromaswarm.developer.photos import stock_photos
from chromaswarm.developer.real_content import RealContent, plain_subhead, true_facts, unbacked
from chromaswarm.developer.uploads import own_files, public_path, shared_photos
from chromaswarm.state_machine.pipeline_state import Domain, PipelineState


class Item(BaseModel):
    name: str
    note: str
    price: str = ""
    tag: str = ""
    category: str = ""  # for the category tabs of a product grid
    image: str = ""  # the user's own photo of this item ("/images/…"); the shared photo list otherwise


class PageCopy(BaseModel):
    brand: str
    eyebrow: str = ""  # small label above the hero headline; the brand when empty
    headline: str
    subhead: str
    cta: str
    cta_secondary: str
    nav: list[str]
    nav_links: list[tuple[str, str]]  # (label, href): built pages first, then in-page anchors
    facts: list[tuple[str, str]]
    story: list[tuple[str, str]]
    items: list[Item]
    categories: list[str]
    faqs: list[tuple[str, str]]
    closing: str
    footer_line: str
    tabs: list[tuple[str, str]]
    images: list[str] = []  # Clone mode, owned site: the reference's own photos (used before tonal placeholders)
    mark: str = ""  # drawn logo (developer/icons.py) for a brand without a logo of its own; "" = Clone
    logo: str | None = None  # the user's logo (composer attachment, else the B4 upload); the brand name otherwise
    videos: list[str] = []
    quotes: list[tuple[str, str]] = []  # (quote, who) — sample testimonials, clearly marked as samples
    usp: list[str] = []  # brand promises (brief), shown in the usp strip
    quiz_options: list[str] = []  # choices of the interactive picker (brief), e.g. skin types
    announcement: str = ""  # one-line offer above the header
    shop: bool = False  # a store: header gets search / account / cart, footer gets policy links
    cards: list[Item] = []  # bento cards: products for shops / projects for portfolios, features otherwise
    rows: list[tuple[str, str]] = []  # list rows: (entry, meta) — posts with dates, work history with periods
    lang: str = "vi"  # page language (developer/i18n.py): a Clone keeps the reference's language
    product_ui: bool = False  # software without a real screenshot: the hero shows the product's interface
    # Decorative app window of a software page (app_pages.preview_props): the product's own records,
    # written by the copywriter for this product; empty = the team-board samples.
    preview_nav: list[str] = []
    preview_figures: list[tuple[str, str]] = []
    preview_rows: list[tuple[str, str, str]] = []
    contact: str = ""  # the owner's contact line (B4): address, hours, phone — shown on the contact page
    routes: dict[str, str] = {}  # built pages, sitemap slug -> route (content/routes.ts)
    more_href: str = "#details"  # the secondary CTA ("Xem chi tiết"): the story rows, else the part after the hero
    learn_href: str = ""  # the feature showcase's "Tìm hiểu thêm": the page's FAQ, else no link
    site: dict = {}  # SiteInfo (developer/site.py) for content/site.ts: name, share photo, channels, socials, bank
    spare_images: list[str] | None = None  # stock photos no card shows (content.item_photos); None = not known
    footer_links: list[tuple[str, str]] = []  # shop footer help links that lead somewhere (content.footer_links)
    order: OrderSpec | None = None  # the form the main button opens (developer/order.py)
    taken: list[str] = []  # Clone measured sections: lines earlier sections of the page already show


DEFAULTS: dict[Domain, dict] = {
    Domain.ECOMMERCE: dict(  # neutral: nothing that belongs to one kind of shop (developer/industry.py has those)
        nav=["Sản phẩm", "Cách đặt hàng", "Hỏi đáp", "Liên hệ"],
        facts=[("2–4 ngày", "giao toàn quốc"), ("Kiểm hàng", "trước khi trả tiền"), ("7 ngày", "đổi nếu lỗi từ cửa hàng"),
               ("Tư vấn", "qua tin nhắn trước khi mua")],
        items=[Item(name="Mẫu bán chạy", note="Được đặt nhiều nhất tháng này", price="390.000₫", tag="Bán chạy"),
               Item(name="Mẫu mới về", note="Số lượng ít", price="450.000₫"),
               Item(name="Combo hai món", note="Rẻ hơn mua lẻ", price="690.000₫"),
               Item(name="Quà tặng", note="Gói sẵn, kèm thiệp", price="250.000₫")],
        categories=["Bán chạy", "Mới về", "Combo", "Quà tặng"],
        faqs=[("Bao lâu thì nhận được hàng?", "Nội thành 1–2 ngày, tỉnh khác 2–4 ngày làm việc."),
              ("Có được kiểm hàng không?", "Có, bạn mở gói kiểm hàng trước khi trả tiền."),
              ("Hàng lỗi thì sao?", "Cửa hàng đổi trong 7 ngày nếu lỗi từ phía cửa hàng."),
              ("Thanh toán bằng cách nào?", "Chuyển khoản, ví điện tử hoặc thanh toán khi nhận hàng."),
              ("Mua số lượng nhiều có giá riêng không?", "Có, nhắn cửa hàng để nhận báo giá.")],
    ),
    Domain.SAAS: dict(
        nav=["Tính năng", "Bảng giá", "Khách hàng", "Tài liệu"],
        facts=[("14 ngày", "dùng thử, không cần thẻ"), ("5 phút", "để bắt đầu"), ("24/7", "hỗ trợ"), ("ISO 27001", "bảo mật dữ liệu")],
        items=[Item(name="Gói Cơ bản", note="Cho nhóm đến 5 người", price="0₫"),
               Item(name="Gói Nhóm", note="Không giới hạn dự án", price="390.000₫/tháng", tag="Phổ biến"),
               Item(name="Gói Doanh nghiệp", note="SSO, phân quyền, SLA", price="Liên hệ")],
        categories=["Quản lý", "Báo cáo", "Tự động hóa", "Tích hợp"],
        faqs=[("Có dùng thử miễn phí không?", "Có, 14 ngày đầy đủ tính năng, không cần thẻ."),
              ("Dữ liệu lưu ở đâu?", "Trên máy chủ đặt tại Việt Nam, sao lưu hằng ngày."),
              ("Có hủy được bất cứ lúc nào không?", "Có, hủy trong phần cài đặt, không phát sinh phí."),
              ("Có xuất hóa đơn VAT không?", "Có, hóa đơn điện tử gửi qua email mỗi kỳ."),
              ("Hỗ trợ tích hợp thế nào?", "Có API và kết nối sẵn với các công cụ phổ biến.")],
    ),
    Domain.BOOKING: dict(
        nav=["Dịch vụ", "Bảng giá", "Đặt lịch", "Liên hệ"],
        facts=[("8:00–21:00", "mỗi ngày"), ("15 phút", "xác nhận lịch"), ("Giá", "ghi rõ từng dịch vụ"), ("Miễn phí", "đổi lịch trước 2 giờ")],
        items=[Item(name="Dịch vụ tiêu chuẩn", note="60 phút", price="350.000₫"),
               Item(name="Dịch vụ nâng cao", note="90 phút", price="550.000₫", tag="Được chọn nhiều"),
               Item(name="Gói thành viên", note="5 lần, dùng trong 3 tháng", price="1.500.000₫")],
        categories=["Dịch vụ", "Gói", "Thành viên", "Quà tặng"],
        faqs=[("Tôi có cần đặt trước không?", "Nên đặt trước để giữ khung giờ, nhận khách vãng lai khi còn chỗ."),
              ("Đổi lịch thế nào?", "Đổi miễn phí trước 2 giờ qua link trong tin nhắn xác nhận."),
              ("Có chỗ đỗ xe không?", "Có chỗ đỗ xe máy và ô tô ngay trước cửa."),
              ("Thanh toán ra sao?", "Thanh toán tại quầy bằng tiền mặt, thẻ hoặc chuyển khoản."),
              ("Có thẻ quà tặng không?", "Có thẻ quà tặng theo giá trị hoặc theo dịch vụ.")],
    ),
    Domain.EDTECH: dict(
        nav=["Khóa học", "Lộ trình", "Giảng viên", "Hỏi đáp"],
        facts=[("12 tuần", "lộ trình"), ("Bài tập", "sau mỗi buổi"), ("1:1", "chấm bài"), ("Trọn đời", "xem lại bài giảng")],
        items=[Item(name="Khóa nền tảng", note="Dành cho người mới", price="1.990.000₫"),
               Item(name="Khóa chuyên sâu", note="Dự án thực tế", price="3.490.000₫", tag="Khuyên dùng"),
               Item(name="Kèm cặp 1:1", note="8 buổi với giảng viên", price="5.900.000₫")],
        categories=["Cơ bản", "Nâng cao", "Dự án", "Luyện thi"],
        faqs=[("Tôi chưa biết gì có học được không?", "Được, khóa nền tảng bắt đầu từ con số 0."),
              ("Học trên thiết bị nào?", "Máy tính, điện thoại hoặc máy tính bảng."),
              ("Có chứng chỉ không?", "Có chứng chỉ hoàn thành sau khi nộp đủ bài tập."),
              ("Có hoàn tiền không?", "Hoàn tiền 100% trong 7 ngày đầu nếu chưa phù hợp."),
              ("Hỏi bài ở đâu?", "Trong nhóm học viên và buổi hỏi đáp trực tiếp hằng tuần.")],
    ),
}
DEFAULTS[Domain.PORTFOLIO] = dict(
    nav=["Dự án", "Giới thiệu", "Kinh nghiệm", "Liên hệ"],
    facts=[("4–8 tuần", "một dự án"), ("Hằng tuần", "cập nhật tiến độ"), ("Từ xa", "hoặc tại chỗ"), ("30 ngày", "hỗ trợ sau ra mắt")],
    items=[Item(name="Dự án nổi bật", note="Thiết kế & triển khai"), Item(name="Dự án thứ hai", note="Nghiên cứu người dùng"),
           Item(name="Dự án thứ ba", note="Hệ thống nhận diện")],
    categories=["Thiết kế", "Phát triển", "Nghiên cứu", "Viết"],
    faqs=[("Bạn nhận dự án loại nào?", "Website, sản phẩm số và hệ thống nhận diện."),
          ("Thời gian một dự án?", "Thường 4–8 tuần tùy phạm vi."),
          ("Làm việc từ xa được không?", "Được, trao đổi qua họp trực tuyến hằng tuần."),
          ("Báo giá thế nào?", "Báo giá theo phạm vi sau buổi trao đổi đầu tiên."),
          ("Có bảo trì sau bàn giao không?", "Có gói bảo trì theo tháng.")],
)
DEFAULTS[Domain.OTHER] = DEFAULTS[Domain.ECOMMERCE]

# Sample story rows / feature points per domain (marked as sample content at B12; replaced by real copy).
STORY: dict[Domain, list[tuple[str, str]]] = {
    Domain.ECOMMERCE: [("Ảnh chụp hàng thật", "Mỗi sản phẩm có ảnh chụp thật, không dùng ảnh mạng."),
                       ("Giá ghi rõ từ đầu", "Giá và phí giao hiện trước khi đặt, không phát sinh khi nhận hàng."),
                       ("Đóng gói cẩn thận", "Hàng được chèn kỹ để đến tay bạn như lúc rời cửa hàng."),
                       ("Hỏi trước khi mua", "Nhắn tin để được tư vấn, trả lời trong giờ làm việc."),
                       ("Kiểm hàng khi nhận", "Mở gói xem hàng trước khi trả tiền."),
                       ("Đổi nếu lỗi", "Hàng lỗi từ cửa hàng được đổi trong 7 ngày.")],
    Domain.SAAS: [("Lên kế hoạch trong vài phút", "Tạo dự án, chia việc và đặt hạn cho cả nhóm từ một màn hình."),
                  ("Mọi việc ở cùng một chỗ", "Yêu cầu, lỗi và ý tưởng đổ về một hàng đợi; không còn tìm trong chat."),
                  ("Theo dõi tiến độ không cần họp", "Bảng tiến độ tự cập nhật khi từng việc chuyển trạng thái."),
                  ("Tự động hóa việc lặp lại", "Quy tắc tự gán người, đổi trạng thái và nhắc hạn thay cho thao tác tay."),
                  ("Kết nối công cụ đang dùng", "Đồng bộ với lịch, email và kho mã nguồn qua tích hợp có sẵn."),
                  ("Báo cáo cho quản lý", "Số liệu tuần được tổng hợp sẵn, xuất ra bảng tính bằng một nút.")],
    Domain.BOOKING: [("Đặt lịch trong 30 giây", "Chọn dịch vụ, chọn giờ trống và xác nhận, không cần gọi điện."),
                     ("Nhắc lịch tự động", "Tin nhắn nhắc trước một ngày và trước hai giờ để không lỡ hẹn."),
                     ("Người phục vụ có kinh nghiệm", "Mỗi người phụ trách đều được đào tạo trước khi nhận khách."),
                     ("Sạch sẽ sau mỗi lượt", "Chỗ ngồi và dụng cụ được vệ sinh sau mỗi lượt khách."),
                     ("Bảng giá công khai", "Giá từng dịch vụ hiển thị rõ trước khi đặt."),
                     ("Đổi lịch linh hoạt", "Đổi miễn phí trước hai giờ ngay trong tin nhắn xác nhận.")],
    Domain.EDTECH: [("Học theo lộ trình", "Bài học sắp theo thứ tự, mỗi bài có mục tiêu và bài tập riêng."),
                    ("Thực hành trên dự án thật", "Mỗi chương kết thúc bằng một sản phẩm bạn tự làm."),
                    ("Giảng viên chấm bài 1:1", "Nhận nhận xét chi tiết cho từng bài nộp trong 48 giờ."),
                    ("Học mọi lúc", "Xem lại bài giảng trên điện thoại hay máy tính, không giới hạn."),
                    ("Cộng đồng học viên", "Hỏi bài và chia sẻ dự án với các bạn cùng khóa."),
                    ("Chứng chỉ hoàn thành", "Nhận chứng chỉ sau khi nộp đủ bài tập của khóa.")],
    Domain.PORTFOLIO: [("Bắt đầu từ vấn đề", "Mỗi dự án mở đầu bằng câu hỏi khách hàng cần trả lời."),
                       ("Thử nhanh, sửa nhanh", "Bản mẫu được thử với người dùng thật trước khi hoàn thiện."),
                       ("Bàn giao trọn vẹn", "Tài liệu, mã nguồn và hướng dẫn được giao đầy đủ."),
                       ("Làm việc minh bạch", "Tiến độ cập nhật hằng tuần, có bảng theo dõi chung."),
                       ("Đo kết quả", "Mỗi dự án có chỉ số đo được trước và sau khi ra mắt."),
                       ("Đồng hành sau ra mắt", "Hỗ trợ điều chỉnh trong 30 ngày đầu.")],
}
STORY[Domain.OTHER] = STORY[Domain.ECOMMERCE]
# Feature cards for bento rows where the domain's "items" are not things to show as cards (plans, services).
FEATURES: dict[Domain, list[tuple[str, str]]] = {
    Domain.SAAS: [("Chu kỳ làm việc", "Chia việc theo chu kỳ hai tuần, tự chuyển việc dở sang chu kỳ sau."),
                  ("Lộ trình sản phẩm", "Kéo thả các mốc lớn, thấy ngay việc nào đang chặn việc nào."),
                  ("Phân quyền theo nhóm", "Mỗi nhóm thấy đúng dự án của mình; khách chỉ xem được phần được chia sẻ."),
                  ("Ứng dụng di động", "Duyệt việc và trả lời bình luận ngay trên điện thoại."),
                  ("Tìm kiếm tức thì", "Gõ vài chữ là ra việc, tài liệu hay người phụ trách."),
                  ("API mở", "Kết nối hệ thống nội bộ qua API và webhook có tài liệu đầy đủ.")],
    Domain.BOOKING: [("Chọn người phục vụ", "Xem lịch trống của từng người và chọn người quen."),
                     ("Thanh toán trước", "Giữ chỗ bằng chuyển khoản hoặc ví điện tử."),
                     ("Thẻ thành viên", "Tích điểm sau mỗi lần đến, đổi lấy buổi miễn phí."),
                     ("Quà tặng", "Mua thẻ quà theo dịch vụ hoặc theo giá trị."),
                     ("Đánh giá sau buổi", "Góp ý trực tiếp sau mỗi lần đến."),
                     ("Nhắc lịch định kỳ", "Lời nhắc khi đến hạn quay lại.")],
    Domain.EDTECH: [("Video ngắn", "Mỗi bài dưới 15 phút, có phụ đề tiếng Việt."),
                    ("Bài tập tự chấm", "Chạy thử và nhận kết quả ngay trong trình duyệt."),
                    ("Lộ trình cá nhân", "Gợi ý bài tiếp theo theo điểm của bạn."),
                    ("Hỏi đáp trực tiếp", "Buổi hỏi đáp với giảng viên mỗi tuần."),
                    ("Tài liệu tải về", "Slide và mã nguồn của từng bài."),
                    ("Theo dõi tiến độ", "Biểu đồ số giờ học và bài đã hoàn thành.")],
}

QUOTE_NOTE = "Lời khách hàng mẫu — thay bằng đánh giá thật ở bước bàn giao"
QUOTES: dict[Domain, list[str]] = {
    Domain.ECOMMERCE: ["Hàng giống ảnh, đóng gói cẩn thận, giao đúng hẹn.",
                       "Tư vấn kỹ, không ép mua, giá đúng như trên web."],
    Domain.SAAS: ["Nhóm mình bỏ được hai cuộc họp mỗi tuần vì tiến độ đã hiện sẵn.",
                  "Cài đặt trong một buổi chiều, cả nhóm dùng được ngay hôm sau."],
    Domain.BOOKING: ["Đặt lịch nhanh, đến nơi không phải chờ.", "Nhân viên nhẹ nhàng, sạch sẽ, giá rõ ràng."],
    Domain.EDTECH: ["Bài tập sát thực tế, giảng viên chấm rất kỹ.", "Học xong mình làm được dự án đầu tiên cho công ty."],
    Domain.PORTFOLIO: ["Làm việc rõ ràng, đúng hạn, bàn giao đủ tài liệu.", "Hiểu vấn đề nhanh và đề xuất đúng thứ chúng tôi cần."],
}
QUOTES[Domain.OTHER] = QUOTES[Domain.ECOMMERCE]

# Sample hero / closing lines per domain: plain statements, no formula (qa/ai_tells.py checks them).
HEADLINE: dict[Domain, str] = {
    Domain.ECOMMERCE: "Hàng thật, giá rõ, giao tận nơi", Domain.SAAS: "Cả nhóm thấy cùng một tiến độ",
    Domain.BOOKING: "Chọn giờ trống, đến là được phục vụ", Domain.EDTECH: "Học có lộ trình, có người chấm bài",
    Domain.PORTFOLIO: "Website và sản phẩm số, từ buổi trao đổi đầu tiên đến ngày ra mắt",
}
SUBHEAD: dict[Domain, str] = {
    Domain.ECOMMERCE: "xem ảnh thật, giá và phí giao trước khi đặt.",
    Domain.SAAS: "việc, hạn và người phụ trách nằm trên một bảng, tự cập nhật khi việc đổi trạng thái.",
    Domain.BOOKING: "xem giờ còn trống và đặt ngay, không cần gọi điện.",
    Domain.EDTECH: "mỗi buổi có bài giảng, bài tập và nhận xét của giảng viên.",
    Domain.PORTFOLIO: "thiết kế và làm cho nhóm nhỏ, cập nhật hằng tuần và bàn giao đầy đủ.",
}
CLOSING: dict[Domain, str] = {
    Domain.ECOMMERCE: "Chưa biết chọn món nào? Nhắn cửa hàng, có người tư vấn trong giờ làm việc.",
    Domain.SAAS: "Dùng thử 14 ngày với việc thật của nhóm bạn, không cần thẻ.",
    Domain.BOOKING: "Tuần này vẫn còn giờ trống, đặt trước để giữ chỗ.",
    Domain.EDTECH: "Học thử bài đầu tiên trước khi đăng ký.",
    Domain.PORTFOLIO: "Đang nhận dự án mới, gửi vài dòng về việc bạn cần làm.",
}
for _pool in (HEADLINE, SUBHEAD, CLOSING):
    _pool[Domain.OTHER] = _pool[Domain.ECOMMERCE]

_SLOGAN = re.compile(r"^\s*(?:slogan|thông điệp|tagline)\s*[:\-]\s*(.+)$", re.I)


# A brand comes after a word that introduces it ("tên", "tiệm", "quán cà phê", "khách sạn"…) as a run of
# capitalised words, and ends at the first lowercase word: "tiệm nail Hồng Nhung quận 7" -> "Hồng Nhung",
# "mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng" -> "Bếp Nhà Mây". Never the whole sentence, never cut short.
_INTRO = re.compile(r"(?<!\w)(?:tên(?:\s+là)?|thương hiệu|nhãn hiệu|brand|tiệm|quán|cửa hàng|shop|salon|spa|studio|"
                    r"công ty|nhà hàng|khách sạn|homestay|resort|villa|phòng khám|nha khoa|trung tâm|thẩm mỹ viện|"
                    r"cafe|café|tiệm bánh|thương hiệu riêng)(?!\w)", re.I)
_QUOTED = re.compile(r"(?:tên|thương hiệu|brand)\s+(?:là\s+)?[“\"']([^”\"']{2,40})[”\"']", re.I)
_STOPS = {"ở", "tại", "muốn", "bán", "cho", "để", "với", "và", "quận", "phường", "huyện", "tp", "thành", "chuyên",
          "của", "gần", "trên", "dành", "cần", "mới", "có", "đang", "web", "website", "trang", "làm", "mở", "khu"}
PLACES = {"hà nội", "sài gòn", "đà nẵng", "đà lạt", "huế", "hội an", "nha trang", "phú quốc", "vũng tàu", "cần thơ",
          "hải phòng", "tp hcm", "tphcm", "hồ chí minh", "quảng ninh", "hạ long", "sa pa", "sapa", "quy nhơn", "biên hòa"}
CAMEL = re.compile(r"\b([A-Z][a-z]+[A-Z][A-Za-z]+|[A-Z]{2,}[a-z][A-Za-z]*)\b")


def _capital_run(rest: str) -> str | None:
    words, lower_skipped = [], 0
    for raw in rest.split():
        w = raw.strip(",.;:!?()“”\"'")
        if not w:
            break
        if re.fullmatch(r"[QP]\d{1,2}", w):  # "Q3", "P7": a district, not part of the name
            break
        if w[:1].isupper() or (words and w[:1].isdigit()):
            words.append(w)
            if raw[-1:] in ",.;:!?)”\"'" or len(words) == 6:
                break
            continue
        if words or w.lower() in _STOPS or lower_skipped == 3:
            break
        lower_skipped += 1  # "tiệm *bánh* tên …", "quán *cà phê* …": what it is, before its name
    name = " ".join(words)
    return name if words and name.lower() not in PLACES and len(name) <= 48 else None


def named_brand(prompt: str) -> str | None:
    """The brand the prompt names ("tên Mộc Trà", "quán cà phê Gác Nhỏ", "StockPilot"), whole and exact;
    None when it names none (the B4 form or the brief gives it then)."""
    text = prompt or ""
    if m := _QUOTED.search(text):
        return m.group(1).strip()
    for m in _INTRO.finditer(text):
        if name := _capital_run(text[m.end():]):
            # "Tiệm Bánh Nhà Bơ": the capitalised intro word belongs to the name
            intro = m.group(0)
            return f"{intro} {name}" if intro[:1].isupper() and " " not in intro.strip() and intro.lower() != "tên" else name
    if m := CAMEL.search(text):
        return m.group(1)
    return None


def site_name(state: PipelineState) -> str:
    """The name of the site for the tab title, DESIGN.md and PRODUCT.md: the brand the user gave (brief,
    B4 form, prompt), else a short title of the project — never the opening of the prompt cut mid-sentence."""
    return ((state.brief or {}).get("brand") or (state.real_content or {}).get("brand")
            or named_brand(state.raw_prompt or "") or project_title(state.raw_prompt or "Dự án", limit=40).rstrip("…"))


def _brand(title: str) -> str:
    """'Web bán đồ nội thất gỗ sồi tối giản' -> 'Nội thất gỗ sồi tối giản'."""
    t = re.sub(r"^(?:web|website|trang web|trang)\s+(?:bán|cho|về|của)?\s*(?:đồ|các)?\s*", "", title, flags=re.I).strip()
    t = t or title
    return t[:1].upper() + t[1:]


# Short menu label of each sitemap page (the sitemap titles are long English names: "Product Detail Page").
PAGE_LABELS: dict[str, tuple[str, str]] = {
    "home": ("Trang chủ", "Home"), "landing": ("Trang chủ", "Home"), "catalog": ("Sản phẩm", "Shop"),
    "pdp": ("Chi tiết sản phẩm", "Product"), "cart": ("Giỏ hàng", "Cart"), "account": ("Tài khoản", "Account"),
    "login": ("Đăng nhập", "Log in"), "dashboard": ("Bảng điều khiển", "Dashboard"), "workspace": ("Làm việc", "Workspace"),
    "settings": ("Cài đặt", "Settings"), "services": ("Dịch vụ", "Services"), "booking": ("Đặt lịch", "Book"),
    "my-bookings": ("Lịch của tôi", "My bookings"), "contact": ("Liên hệ", "Contact"), "directory": ("Khóa học", "Courses"),
    "learn": ("Phòng học", "Learn"), "student": ("Học viên", "Students"), "projects": ("Dự án", "Projects"),
    "project": ("Dự án", "Project"),
}
# Reached another way, never from the menu: the cart and account icons, a product / project card.
OFF_MENU = {"cart", "pdp", "project", "account"}
ORDER_ANCHOR = "#dat-hang"  # any link to it opens the order form (components/OrderDialog.tsx)

# A menu word -> what it points at on the home page: section structures, "order" (the order form) or
# "contact" (the contact page, else the footer that carries the owner's contact line). First match wins.
_ANCHORS: list[tuple[re.Pattern, tuple[str, ...]]] = [(re.compile(p, re.I), kinds) for p, kinds in [
    (r"liên hệ|contact|địa chỉ|tìm (đường|tiệm)", ("contact",)),
    (r"hỏi|faq|question", ("accordion",)),
    (r"kiểm tra|trắc nghiệm|quiz|tìm .*hợp|chọn .*hợp|loại da|skin type", ("picker-recommend",)),
    (r"đánh giá|khách (hàng )?nói|cảm nhận|review|testimonial", ("testimonials",)),
    (r"giá|gói|pricing|plan", ("price-list", "plan-cards")),
    (r"câu chuyện|về (chúng|tiệm|mình|nhà)|giới thiệu|about|story|cách dùng|quy trình|how it works|tính năng|feature",
     ("alternating-z", "feature-showcase", "split-5-7")),
    (r"menu|thực đơn|sản phẩm|bộ sưu tập|mới về|bán chạy|món|dịch vụ|cửa hàng|danh mục|bảng size|shop|product|collection|"
     r"service|khóa học|course|dự án|project|work",
     ("grid-4", "bento", "sidebar-grid-4", "horizontal-scroller", "price-list", "picker-recommend")),
    (r"đặt|order|book|mua|đăng ký|sign ?up|dùng thử|try", ("order",)),
]]


def nav_links(state: PipelineState, labels: list[str]) -> list[tuple[str, str]]:
    """Menu links that all lead somewhere: the built pages (short labels in the page's language), then the
    menu words matched to a part of the home page ("/#faq"), the order form or the contact page. A word
    nothing on the site answers is left out — never a "#" link. Hrefs are absolute ("/#faq") because the
    header is shared by every page."""
    en = page_lang(state) != "vi"
    routes = {slug: route for slug, route in state.page_routes.items()}
    labels_of = dict(PAGE_LABELS)
    if state.domain is Domain.ECOMMERCE:  # a storefront besides the landing page is "the shop", not "home"
        labels_of["home"] = ("Cửa hàng", "Shop")
    else:
        labels_of["home"] = ("Giới thiệu", "About")
    built = [((labels_of.get(slug) or (slug, slug))[en], route) for slug, route in routes.items()
             if route != "/" and slug not in OFF_MENU]
    by_kind = _home_parts(state)
    out = list(built)
    for label in labels:
        if any(_same(label, b) for b, _ in out):
            continue
        href = _anchor(label, by_kind, routes)
        if href:
            out.append((label, href))
    return out[:5]


def _home_parts(state: PipelineState) -> dict[str, str]:
    """Section structure -> section id on the home page ("/"), which every page's shared header links into."""
    home = next((slug for slug, route in state.page_routes.items() if route == "/"), state.selected_page)
    try:
        from chromaswarm.agents.planner import page_sections  # local: the planner reads this module's neighbours
        sections = page_sections(state.model_copy(update={"selected_page": home}))
    except Exception:
        return {}
    by_kind: dict[str, str] = {}
    for s in sections:
        by_kind.setdefault(s.structure, s.id)
    return by_kind


def footer_links(state: PipelineState, cta: str, en: bool) -> list[tuple[str, str]]:
    """The shop footer's help links that lead somewhere: FAQ, the order form, the contact page, and the policy
    page every site has (/chinh-sach: how visitors' details are kept, plus the owner's delivery / return policy)."""
    by_kind, routes = _home_parts(state), state.page_routes
    links = [("FAQ" if en else "Câu hỏi thường gặp", f"/#{by_kind['accordion']}" if "accordion" in by_kind else ""),
             (cta, ORDER_ANCHOR), ("Contact" if en else "Liên hệ", routes.get("contact", "")),
             ("Policies" if en else "Chính sách", "/chinh-sach")]
    return [(label, href) for label, href in links if href]


def _same(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


def _anchor(label: str, by_kind: dict[str, str], routes: dict[str, str]) -> str:
    for pattern, kinds in _ANCHORS:
        if not pattern.search(label):
            continue
        for kind in kinds:
            if kind == "order":
                return ORDER_ANCHOR
            if kind == "contact":
                return routes.get("contact") or ("/#site-footer" if "footer-columns" in by_kind else "")
            if kind in by_kind:
                return f"/#{by_kind[kind]}"
        return ""  # the word is clear but the site has no such part
    # Any other word the owner put in the menu is most often a group of what they sell ("Dưỡng da").
    listing = next((by_kind[k] for k in _LISTINGS if k in by_kind), "")
    return f"/#{listing}" if listing else ""


_LISTINGS = ("grid-4", "bento", "sidebar-grid-4", "price-list", "horizontal-scroller")


def owned_clone_copy(copy: PageCopy, content: dict) -> PageCopy:
    """Clone mode on the user's own site: their real text and images replace the sample copy."""
    secs: dict[str, dict] = content.get("sections", {})
    by_kind = lambda *kinds: [v for v in secs.values() if v.get("structure") in kinds]  # noqa: E731
    hero = next(iter(by_kind("split-7-5", "full-bleed-image", "hero-text")), {})
    header = next(iter(by_kind("sticky-bar")), {})
    updates: dict = {}
    brand = header.get("logo") or content.get("site_title")
    if brand:
        updates["brand"] = brand[:40]
    if hero.get("heading"):
        updates["headline"] = hero["heading"]
    if hero.get("paragraphs"):
        updates["subhead"] = hero["paragraphs"][0]
    if hero.get("buttons"):
        updates["cta"] = hero["buttons"][0]
    nav = [(label, href) for label, href in header.get("nav", []) if label != brand]  # the logo is not a nav item
    if nav:
        updates["nav"] = [label for label, _ in nav][:5]
        # entries with no address on this site are left out (QA dead-link), never "#"
        updates["nav_links"] = [(label, href) for label, href in nav if href.startswith(("/", "http")) or len(href) > 1 and href.startswith("#")][:5]
    # Each kind of copy comes only from the section kind that holds it on the reference page.
    items = [i for v in by_kind("bento", "grid-4", "horizontal-scroller") for i in v.get("items", []) if i.get("title")]
    if len(items) >= 2:
        updates["items"] = [Item(name=i["title"][:60], note=i.get("note", "")[:140], price=i.get("price", "")) for i in items[:8]]
        updates["cards"] = updates["items"]
    faqs = [tuple(f) for v in by_kind("accordion") for f in v.get("faqs", []) if f and f[0]]
    if faqs:
        updates["faqs"] = faqs[:8]
    story = [pair for v in by_kind("alternating-z", "split-5-7")
             for pair in zip([h for h in v.get("headings", []) if h], v.get("paragraphs", []))]
    if story:
        updates["story"] = story[:3]
    metrics = next(iter(by_kind("inline-metrics")), {})
    facts = [(i["title"], i.get("note", "")) for i in metrics.get("items", []) if i.get("title")]
    if len(facts) >= 2:
        updates["facts"] = facts[:4]
    rows = [tuple(r) for v in by_kind("list-rows") for r in v.get("rows", []) if r and r[0]]
    if rows:
        updates["rows"] = rows[:10]
    band = next(iter(by_kind("full-bleed-band")), {})
    if band.get("heading"):
        updates["closing"] = band["heading"]
    images = list(dict.fromkeys(u for v in secs.values() for u in v.get("images", []) if u.startswith("https://")))
    if images:
        updates["images"] = images[:12]
    if content.get("site_title"):
        updates["footer_line"] = f"© {content['site_title'][:40]}"
    return copy.model_copy(update=updates)


def build_copy(state: PipelineState) -> PageCopy:
    copy = _build_copy(state)
    from chromaswarm.developer.app_pages import format_price  # local: app_pages stays free of content at import
    def tidy(i: Item) -> Item:  # one price format; a note starts with a capital ("đặt trước 1 ngày" as typed)
        return i.model_copy(update={"price": format_price(i.price), "note": i.note[:1].upper() + i.note[1:]})
    copy = copy.model_copy(update={"items": [tidy(i) for i in copy.items], "cards": [tidy(i) for i in copy.cards]})
    copy = item_photos(state, copy)
    real = state.real_content or {}
    # The main button opens a real order / booking / contact form, built from the page's own list
    # and the contact line the owner typed (its phone / Zalo / email become the fallback channels).
    spec = order_spec(state.domain, copy.brand, copy.cta, copy.items, str(real.get("contact") or ""),
                      industry_pack(state), copy.lang)
    # A cart only once the cart page exists (developer/cart.py); content/order.ts is rewritten on every page build.
    if copy.shop and (route := state.page_routes.get("cart")):
        spec = spec.model_copy(update={"cart": route})
    extra = {"footer_links": footer_links(state, copy.cta, copy.lang != "vi")} if state.selected_page != "clone" else {}
    if state.selected_page != "clone":
        from chromaswarm.developer.icons import mark_for
        said = f"{state.raw_prompt or ''} {real.get('offer') or ''} {' '.join(i.name for i in copy.items[:3])}"
        copy = copy.model_copy(update={"mark": mark_for(said) or "initial"})
    from chromaswarm.developer.site import site_info
    site = site_info(copy, real).model_dump()
    return copy.model_copy(update={"order": spec, "routes": dict(state.page_routes), "site": site, **_in_page_links(state), **extra})


def _in_page_links(state: PipelineState) -> dict:
    """Targets of the in-page links, from the sections this page is built with (each section root has id=<its id>)."""
    try:
        from chromaswarm.agents.planner import page_sections  # local: keeps this module free of the planner at import
        sections = page_sections(state)
    except Exception:
        return {}
    ids = [s.id for s in sections if s.structure not in ("sticky-bar", "announcement-bar", "footer-columns")]
    if not ids:
        return {}
    hero = next((n for n, sid in enumerate(ids) if "hero" in sid), -1)
    after = ids[hero + 1] if hero + 1 < len(ids) else ids[-1]
    more = "#details" if any(s.structure == "alternating-z" for s in sections) else f"#{after}"
    faq = next((s.id for s in sections if s.structure == "accordion"), "")
    return {"more_href": more, "learn_href": f"#{faq}" if faq else ""}


def _build_copy(state: PipelineState) -> PageCopy:
    dom = state.domain or Domain.OTHER
    d = DEFAULTS.get(dom, DEFAULTS[Domain.ECOMMERCE])
    # What the business sells (bakery, nail salon…) picks the samples within the domain (developer/industry.py)
    pk = industry_pack(state) or {}
    title = project_title(state.raw_prompt or "Dự án", limit=40).rstrip("…")
    brand = named_brand(state.raw_prompt or "") or _brand(title)
    cta = extract_cta(state.pillars.scope or "") or "Liên hệ ngay"
    cta = cta[:1].upper() + cta[1:]
    slogan = next((m.group(1).strip() for a in state.assets if (m := _SLOGAN.match(a.path_or_text))), None)
    headline = slogan or pk.get("headline") or HEADLINE[dom]
    # The hero speaks to the customer: never the owner's description of them ("Dành cho mấy mẹ bỉm sữa…")
    sub = pk.get("subhead") or SUBHEAD[dom]
    story = pk.get("story") or STORY.get(dom, STORY[Domain.ECOMMERCE])
    items = [Item(name=n, note=note, price=price, tag=tag) for n, note, price, tag in pk["items"]] if "items" in pk else d["items"]
    features = pk.get("features") or FEATURES.get(dom)
    nav = pk.get("nav") or d["nav"]
    copy = PageCopy(
        brand=brand, headline=headline, subhead=sub[:1].upper() + sub[1:], cta=cta, cta_secondary="Xem chi tiết",
        shop=state.domain is Domain.ECOMMERCE,
        nav=nav, nav_links=nav_links(state, nav), facts=pk.get("facts") or d["facts"],
        story=story,
        quotes=[(q, QUOTE_NOTE) for q in pk.get("quotes") or QUOTES.get(dom, QUOTES[Domain.ECOMMERCE])],
        cards=([Item(name=t, note=n) for t, n in features] if features and dom is not Domain.ECOMMERCE else items),
        items=items, categories=pk.get("categories") or d["categories"], faqs=pk.get("faqs") or d["faqs"],
        rows=sample_rows(story),
        closing=pk.get("closing") or CLOSING[dom],
        # The sample-content note lives in PRODUCT.md and the B12 handover, not on the page itself:
        # a disclaimer in the footer makes every page read as an unfinished mockup (design critic).
        footer_line=f"© {brand}. Bảo lưu mọi quyền.",
        tabs=pk.get("tabs") or [("Mô tả", "Thông tin tổng quan về sản phẩm và cách sử dụng."),
                                ("Thông tin", "Thành phần, kích cỡ và cách bảo quản."),
                                ("Giao hàng", "Thời gian giao, phí vận chuyển và đổi hàng.")],
    )
    if state.brief:
        copy = apply_brief(copy, state.brief, state.pillars.scope or "", state)
    real = RealContent.model_validate(state.real_content) if state.real_content else None
    if real and state.selected_page != "clone":
        copy = apply_real(copy, real)
    lang = page_lang(state)
    if lang != "vi":  # a Clone keeps its reference's language: sample copy in that language
        en = copy_en(state.domain, brand)
        copy = copy.model_copy(update={**en, "lang": lang, "nav_links": nav_links(state, en["nav"])})
    clone = state.clone
    if state.selected_page == "clone" and clone and clone.owned and clone.content:
        return with_attachment_media(owned_clone_copy(copy, clone.content), state.attachments)
    # A Clone never adds pictures the reference did not have: its picture slots stay exact-size skeletons
    # (the Art placeholder) until the user brings their own (B4 uploads).
    is_clone = state.selected_page == "clone" and clone is not None
    own = [public_path(f) for f in shared_photos(state)]
    if state.domain is Domain.SAAS and not own_files(state, "product-image") and state.selected_page != "clone" \
            and not any(a.get("kind") == "image" for a in state.attachments):  # a real screenshot beats a drawn one
        copy = copy.model_copy(update={"product_ui": True})
    if logos := own_files(state, "logo"):
        copy = copy.model_copy(update={"logo": public_path(logos[0])})
    # The user's own photos first (B4 upload); none: photos found by the bot, then curated stock (§1.3)
    if own:
        copy = copy.model_copy(update={"images": own})
    elif state.page_photos:  # found and checked by eye by the photo bot for this brief
        pool = [public_path(x["url"]) if x["url"].startswith("uploads/") else x["url"] for x in state.page_photos]
        copy = copy.model_copy(update={"images": lead_photo(pool, f"{state.raw_prompt or ''} {brand} {state.pillars.scope or ''}", state.domain)})
    elif not is_clone and (photos := stock_photos(f"{state.raw_prompt or ''} {brand} {state.pillars.scope or ''}", state.domain)):
        copy = copy.model_copy(update={"images": photos})
    if state.page_copy and lang == "vi":  # written (in Vietnamese) by the LLM copywriter and validated there
        copy = apply_written_copy(copy, state.page_copy)
        if real and state.selected_page != "clone":  # the user's own list, numbers and words always win
            copy = apply_real(copy, real, written=True)
    if state.selected_page == "clone" and clone and not clone.owned:
        # Structure clone: the page is a template for the user's own words. The lines a visitor reads
        # first are clear placeholders (never the reference's text, never a name guessed from the prompt).
        copy = copy.model_copy(update=CLONE_PLACEHOLDERS if lang == "vi" else CLONE_PLACEHOLDERS_EN)
        copy = user_clone_content(copy, clone.user_texts, clone.user_images)
    copy = with_attachment_media(copy, state.attachments)
    # the licence of a Creative Commons photo asks for its author: last, so no rewritten copy can drop it
    shown = {str(u).split("?")[0] for u in [*copy.images, *(i.image for i in copy.items if i.image)]}
    credit = credit_line([x for x in [*(state.page_photos or []), *(state.item_photos or {}).values()] if str(x.get("url", "")).split("?")[0] in shown])
    return copy.model_copy(update={"footer_line": f"{copy.footer_line} {credit}".strip()}) if credit else copy


def lead_photo(pool: list[str], text: str, domain) -> list[str]:
    """The opening photo shows what the business does when one of its trade's scenes does (a roastery: its roaster)."""
    from chromaswarm.developer.photos import CDN, HEROES, topic_of
    topic = topic_of(text, domain)
    for words, pid in HEROES.get(topic or "", []):
        if words.search(text):
            lead = next((u for u in pool if pid in u), f"{CDN}{pid}?auto=format&fit=crop&q=80")
            return [lead, *[u for u in pool if u != lead]]
    return pool


def with_attachment_media(copy: PageCopy, attachments: list[dict]) -> PageCopy:
    media = {kind: [f"/media/{a['filename']}" for a in attachments if a.get("kind") == kind]
             for kind in ("image", "logo", "video")}
    update = {}
    if media["image"]:
        update["images"] = media["image"]
    if media["logo"]:
        update["logo"] = media["logo"][0]
    if media["video"]:
        update["videos"] = media["video"]
    return copy.model_copy(update=update)


def item_photos(state: PipelineState, copy: PageCopy) -> PageCopy:
    """Curated stock photos go to the items they show (photos.item_photos), not by position: a page about
    sourdough never shows cupcakes on the sourdough card, and the hero photo is not repeated on a card.
    The user's own photos and the photo bot's (checked by eye for this brief) are left as they are."""
    if not copy.items or state.selected_page == "clone":
        return copy
    from chromaswarm.developer.photos import CDN, item_photos as photos_for, topic_ids, topic_of
    brand = copy.brand
    text = f"{state.raw_prompt or ''} {brand} {state.pillars.scope or ''}"
    topic = topic_of(text, state.domain)
    curated = photos_for(topic, [i.name for i in copy.items], text) if topic else []
    stock = bool(topic and copy.images and copy.images[0].startswith(f"{CDN}{topic_ids(topic, text)[0]}"))
    pics = curated if stock or curated and state.item_photos is not None else [""] * len(copy.items)
    # photos found for single items (photo_bot.for_items, checked by eye for that item's name)
    found = state.item_photos or {}
    # (a curated photo of that very subject, checked by a person, comes first)
    pics = [pic if pic not in ("", "-") else found.get(i.name, {}).get("url") or pic for i, pic in zip(copy.items, pics)]
    if not stock:
        if state.item_photos is not None:
            # every item was searched by name: one without a photo of its own gets the trade's photo of that subject,
            # else the drawn placeholder, never whichever photo comes next in the pool
            pics = [pic or "-" for pic in pics]
        if not any(pics):
            return copy
        items = [i if i.image or not pic else i.model_copy(update={"image": pic}) for i, pic in zip(copy.items, pics)]
        by_name = {i.name: i.image for i in items}
        shown = {(i.image or "").split("?")[0] for i in items}
        return copy.model_copy(update={"items": items, "cards": [c if c.image or not by_name.get(c.name) else c.model_copy(update={"image": by_name[c.name]}) for c in copy.cards],
                                       **({"spare_images": story_photos(copy, topic, text, shown | {copy.images[0].split("?")[0]} if copy.images else shown,
                                                                                    [u for u in copy.images[1:] if u.split("?")[0] not in shown])} if state.item_photos is not None else {})})
    items = [i if i.image else i.model_copy(update={"image": pic}) for i, pic in zip(copy.items, pics)]
    by_name = {i.name: i.image for i in items}
    cards = [c if c.image or c.name not in by_name else c.model_copy(update={"image": by_name[c.name]}) for c in copy.cards]
    used = {u.split("?")[0] for u in [copy.images[0], *pics]}
    # a story row never shows what a card's name belongs to ("cold brew" beside "Rang theo đơn"): only scenes are spare
    spare = story_photos(copy, topic, text, used, [u for u in copy.images[1:] if u.split("?")[0] not in used])
    return copy.model_copy(update={"items": items, "cards": cards, "spare_images": spare})


def story_photos(copy: PageCopy, topic: str | None, text: str, used: set[str], spare: list[str]) -> list[str]:
    """The story's photos, those of what it tells first ("Rang theo đơn" → the roaster at work)."""
    from chromaswarm.developer.photos import CDN, HEROES, SUBJECTS
    told = " ".join(f"{t} {x}" for t, x in copy.story).lower()
    scenes = [pid for words, pid in HEROES.get(topic or "", []) if words.search(text)]
    if not scenes:
        return spare
    more = [f"{CDN}{pid}?auto=format&fit=crop&q=80" for pid in SUBJECTS if pid not in scenes
            and SUBJECTS[pid] and SUBJECTS[pid] == SUBJECTS[scenes[0]] and any(re.search(rf"\b{re.escape(w)}\b", told) for w in SUBJECTS[pid])]
    lead = [u for u in more if u.split("?")[0] not in used]
    return [*lead, *[u for u in spare if u.split("?")[0] not in {x.split("?")[0] for x in lead}]]


def guess_category(name: str, categories: list[str]) -> str:
    """The category an item's own name says it is in ("Bánh kem bắp" -> "Bánh kem"); "" when it does not say.
    Never a category handed out in turn: a filter would then show a croissant under "Bánh kem"."""
    low = name.lower()
    hits = [c for c in categories if c and c.lower() in low]
    return max(hits, key=len) if hits else ""


def apply_real(copy: PageCopy, real: RealContent, written: bool = False) -> PageCopy:
    """The business's real content (B4 form) in place of the samples; empty fields keep the samples.

    `written`: applied again over the copywriter's text, which was given the same facts — only what
    must stay exactly as the user typed it (their list, numbers, customers' words, answers, contact)."""
    up: dict = {}
    if real.items:
        items = [Item(name=i.name, price=i.price, note=i.note, image=public_path(i.image) if i.image else "",
                      category=guess_category(i.name, copy.categories))
                 for i in real.items]
        up["items"] = items
        up["cards"] = items[:max(len(copy.cards), 3)]  # the owner's list, never sample features beside it
    if real.given():  # no sample number beside the owner's own: what they did not say is not shown
        up["facts"] = true_facts(real)
    if real.reviews:
        up["quotes"] = [(q, who or "Khách hàng") for q, who in real.reviews]
    if real.faqs:
        up["faqs"] = list(real.faqs)  # a sample question would come with a made-up answer
    if real.policy:
        up["faqs"] = [*up.get("faqs", []), *[p for p in real.policy if p[0] not in {q for q, _ in real.faqs}]]
    if real.contact:
        up["contact"] = real.contact  # shown as its own lines in the footer, never run into the © line
    if not written and real.given() and copy.lang == "vi":
        mine = " ".join([json.dumps(real.model_dump(), ensure_ascii=False)])
        if real.offer and len(real.offer) <= 64 and copy.headline in HEADLINE.values():
            up["headline"] = real.offer[:1].upper() + real.offer[1:].rstrip(".")  # no trade's own headline: what they said they do
        elif unbacked(copy.headline, mine):
            up["headline"] = f"{copy.cta} tại {copy.brand}"
        if unbacked(copy.closing, mine):
            up["closing"] = f"{copy.cta} tại {copy.brand}."
        if not real.offer and (line := plain_subhead(real)):
            up["subhead"] = line
        elif unbacked(copy.subhead, mine):
            up["subhead"] = f"{copy.brand}."
    if not written:
        if real.offer and "headline" in up and up["headline"].lower().startswith(real.offer.lower().rstrip(".")):
            up["subhead"] = ". ".join(t for t, _ in real.different[:3]) + "." if real.different else plain_subhead(real) or copy.subhead
        elif real.offer:
            up["subhead"] = real.offer[:1].upper() + real.offer[1:]
        if real.different:
            up["story"] = [(t, b) for t, b in real.different]
            up["usp"] = [t for t, _ in real.different][:4]
    return copy.model_copy(update=up)


def apply_brief(copy: PageCopy, brief: dict, scope: str, state: PipelineState | None = None) -> PageCopy:
    """What the user's brief states in their own words replaces the sample copy."""
    up: dict = {}
    if brief.get("brand"):
        up["brand"] = brief["brand"]
        up["footer_line"] = f"© {brief['brand']}. Bảo lưu mọi quyền."
    if brief.get("primary_cta") and not extract_cta(scope):
        up["cta"] = brief["primary_cta"]
    if brief.get("secondary_cta"):
        up["cta_secondary"] = brief["secondary_cta"]
    cats = [c for c in brief.get("categories") or [] if c.strip().lower() not in ("tất cả", "all")]
    items = list(copy.items)
    if brief.get("products"):
        items = [it.model_copy(update={"name": n}) for it, n in zip(items, brief["products"])] + items[len(brief["products"]):]
    if cats:
        up["categories"] = cats
        items = [it.model_copy(update={"category": cats[i % len(cats)]}) for i, it in enumerate(items)]
    up["items"] = items
    if copy.cards and [c.name for c in copy.cards] == [i.name for i in copy.items[:len(copy.cards)]]:
        up["cards"] = items[:len(copy.cards)]
    if brief.get("nav"):
        up["nav"] = brief["nav"]
        if state is not None:  # real pages first, then the user's menu words that lead somewhere
            up["nav_links"] = nav_links(state, brief["nav"])
    if brief.get("usp"):
        up["usp"] = brief["usp"]
        up["announcement"] = " · ".join(brief["usp"][:2])
    if brief.get("quiz_options"):
        up["quiz_options"] = brief["quiz_options"]
    return copy.model_copy(update=up)


def apply_written_copy(copy: PageCopy, written: dict) -> PageCopy:
    """Overlay validated copywriter output on the rule-based copy (prices and facts stay the rules')."""
    updates: dict = {k: written[k] for k in ("eyebrow", "headline", "subhead", "closing", "announcement")
                     if written.get(k)}
    if written.get("brand"):
        updates["brand"] = written["brand"]
        updates["footer_line"] = f"© {written['brand']}. Bảo lưu mọi quyền."
    for pool in ("story", "faqs"):
        if written.get(pool):
            updates[pool] = [tuple(x) for x in written[pool]]
    if pv := written.get("preview"):
        updates.update(preview_nav=pv["nav"], preview_figures=[tuple(x) for x in pv["figures"]],
                       preview_rows=[tuple(x) for x in pv["rows"]])
    if written.get("categories"):
        updates["categories"] = written["categories"]
    for pool in ("items", "cards"):
        if written.get(pool):
            base = getattr(copy, pool)
            updates[pool] = [b.model_copy(update={"name": n, "note": t}) for b, (n, t) in zip(base, written[pool])]
    return copy.model_copy(update=updates)


# Neutral meta for sample list rows (posts with dates): replaced by the real list at handover.
ROW_META = ["12 Th3", "28 Th2", "15 Th2", "02 Th2", "20 Th1", "08 Th1", "18 Th12", "05 Th12"]


def sample_rows(story: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(title, ROW_META[i % len(ROW_META)]) for i, (title, _) in enumerate(story)]


CLONE_PLACEHOLDERS = {
    "brand": "[Tên của bạn]",
    "headline": "[Câu tiêu đề: bạn làm gì, cho ai]",
    "subhead": "[Một hai câu giới thiệu ngắn về bạn hoặc sản phẩm của bạn]",
    "footer_line": "© [Tên của bạn]. Sửa nội dung trong thư mục content/.",
}


def user_clone_content(copy: PageCopy, texts: dict[str, str], images: list[str]) -> PageCopy:
    """Structure clone: the photos and words the user brought at B4 (by slot) replace placeholders and samples."""
    updates: dict = {}
    if images:
        updates["images"] = [f"/images/{name}" for name in images]
    if name := texts.get("name"):
        updates["brand"] = name[:60]
        updates["footer_line"] = f"© {name[:60]}"
    if headline := texts.get("headline"):
        updates["headline"] = headline
    if intro := texts.get("intro"):
        updates["subhead"] = intro
    projects = [p.strip() for p in re.split(r"[\n;]", texts.get("projects", "")) if p.strip()]
    if projects:
        cards = [it.model_copy(update={"name": title[:80]}) for it, title in zip(copy.cards or copy.items, projects)]
        cards += [Item(name=title[:80], note="") for title in projects[len(cards):]]
        updates["cards"] = cards[:8]
        updates["items"] = cards[:8]
        story = list(copy.story)
        updates["story"] = [(title, story[i][1] if i < len(story) else "") for i, title in enumerate(projects[:6])]
    return copy.model_copy(update=updates) if updates else copy


def _rot(xs: list, k: int) -> list:
    return xs[k % len(xs):] + xs[:k % len(xs)] if xs else xs


# How much of each copy pool a section structure shows (so the next section continues after it).
USES = {
    "story": {"alternating-z": 3, "split-5-7": 1, "feature-showcase": 1, "text-cards": 3, "gallery": 1},
    "items": {"grid-4": 8, "sidebar-grid-4": 8},
    "cards": {"bento": 4},
    "quotes": {"testimonials": 2},
    "categories": {"horizontal-scroller": 4},
    "faqs": {"accordion": 5},
    "tabs": {"tabs": 3},
    "rows": {"list-rows": 6},
}


def copy_for(structure: str, earlier: list[str], copy: PageCopy) -> PageCopy:
    """Copy for one section: each pool continues where the earlier sections of the page stopped,
    so two sections never show the same sample text until the pool runs out."""
    updates = {}
    for pool, uses in USES.items():
        if structure not in uses:
            continue
        offset = sum(uses.get(prev, 0) for prev in earlier)
        values = getattr(copy, pool)
        if offset and values:
            # When the pool is smaller than what the page shows, shift by one more each full pass,
            # so a repeated section at least shows a different order instead of an identical copy.
            updates[pool] = _rot(values, offset + offset // len(values))
    return copy.model_copy(update=updates) if updates else copy
