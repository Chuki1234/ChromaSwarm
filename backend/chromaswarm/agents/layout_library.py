"""The layout library (Creative): 41 named layout styles the pipeline knows, recognises and can build.

A style is a closed-set choice on top of the layout pillar (`pillars.layout_style`), never inferred from
the product (decision 8): it comes from the user naming it (first message, B3 layout answer, B7 / B12
feedback) or picking it from the options suggested for their kind of site. What a style decides:

- `base`   the layout pillar it belongs to (so every older rule keeps working);
- `hero`   the opening, `order` the landing's section order, `swap` another buildable structure;
- `effects` B8.1 motion; `surface` the material it cannot exist without;
- its CSS composition, `developer/layouts.py` -> `app/layout.css` (tokens only, checked by Master QA);
- `rules` / `avoid` / `mobile`: what the models read (art director, chat) and DESIGN.md / PLAN.md state.

`knowledge-base/LAYOUT_LIBRARY.md` is this table as a document (`render_kb()`, kept in sync by a test).
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from chromaswarm.agents.brief import negates
from chromaswarm.agents.consultant import Option, fold
from chromaswarm.engines.presets import Layout, Surface
from chromaswarm.state_machine.pipeline_state import Domain

V, N, C = Layout.VISUAL_FIRST, Layout.NARRATIVE, Layout.CATALOG


class LayoutStyle(BaseModel):
    no: int
    id: str
    name: str
    vi: str  # what it looks like, for someone who is not a designer
    base: Layout
    hero: str | None = None  # hero structure (None = the base layout's own)
    order: tuple[str, ...] = ()  # landing body order, ids of planner.BLUEPRINTS["landing"]
    swap: dict[str, str] = {}  # section id -> BRIEF_SECTIONS kind that renders it
    effects: dict[str, str] = {}  # section id -> B8.1 effect
    surface: Surface | None = None
    names: tuple[str, ...] = ()  # distinctive: matched anywhere
    soft: tuple[str, ...] = ()  # everyday words: matched only as "bố cục / kiểu / layout ..." (or answering B3 layout)
    material: bool = False  # the name is also a material (presets.SURFACE_WORDS): needs "bố cục / layout" next to it
    fits: str
    rules: tuple[str, ...]
    avoid: str
    mobile: str


PRODUCTS_FIRST = ("collection", "proof-strip", "feature-story", "faq")
PROOF_LATE = ("feature-story", "proof-strip", "collection", "faq")
FIGURES_FIRST = ("proof-strip", "collection", "feature-story", "faq")
WORK_FIRST = ("collection", "feature-story", "proof-strip", "faq")
STILL = {"feature-story": "subtle entrance reveal"}  # framed photos: a drifting photo would leave its frame
PARALLAX = "subtle entrance reveal + scroll-triggered image parallax"


def _s(no: int, id_: str, name: str, vi: str, base: Layout, **kw) -> LayoutStyle:
    return LayoutStyle(no=no, id=id_, name=name, vi=vi, base=base, **kw)


_ALL = [
    _s(1, "saas-dashboard", "SaaS Dashboard", "Thanh bên trái, dải chỉ số, các khung dữ liệu", C, hero="split-7-5", effects=STILL, order=FIGURES_FIRST,
       names=("saas dashboard",), soft=("dashboard saas", "bang dieu khien"), fits="Phần mềm quản lý, công cụ nội bộ, fintech",
       rules=("Điều hướng nằm cố định bên trái, nội dung bên phải.", "Chỉ số quan trọng thành một hàng khung ngay đầu phần nội dung.",
              "Mỗi nhóm dữ liệu một khung viền mảnh, không đổ bóng."),
       avoid="Không dùng cho cửa hàng hoặc trang cần ảnh lớn kể chuyện.", mobile="Thanh bên thành thanh trên có nút menu; chỉ số hai cột."),
    _s(2, "bento-grid", "Bento Grid", "Các ô lớn nhỏ ghép khít như hộp cơm", C, hero="split-7-5", effects=STILL, order=WORK_FIRST,
       names=("bento",), fits="Giới thiệu sản phẩm, tính năng phần mềm, portfolio",
       rules=("Một ô lớn dẫn đầu, các ô còn lại nhỏ hơn; mỗi ô nói đúng một ý.", "Khe giữa các ô bằng nhau, cùng một độ bo góc.",
              "Số liệu và lý do chọn cũng nằm trong ô, không chỉ sản phẩm."),
       avoid="Không chia mọi ô bằng nhau; khi đó chỉ là lưới thẻ.", mobile="Mỗi ô một hàng, ô dẫn đầu lên trên cùng."),
    _s(3, "split-screen", "Split Screen", "Màn hình chia đôi: một nửa chữ, một nửa ảnh", V, hero="split-7-5", effects=STILL,
       names=("split screen",), soft=("chia doi man hinh", "man hinh chia doi"), fits="Dịch vụ, thương hiệu có ảnh mạnh, đăng ký",
       rules=("Hai nửa bằng nhau, ảnh chạy sát mép màn hình.", "Mỗi lần cuộn đổi bên ảnh để mắt có nhịp.", "Chữ canh giữa theo chiều dọc của ảnh."),
       avoid="Không để cả hai nửa đều nhiều chữ.", mobile="Ảnh trên, chữ dưới, vẫn đúng thứ tự đọc."),
    _s(4, "card-based", "Card-based", "Mỗi nội dung là một thẻ riêng", C, hero="split-7-5", effects=STILL, order=PRODUCTS_FIRST,
       names=("card based", "card-based"), soft=("card", "dang the", "the rieng"), fits="Khóa học, dịch vụ, danh sách có ảnh",
       rules=("Mọi thẻ dùng chung một kiểu viền, bo góc và lề trong.", "Cả thẻ cùng hàng cao bằng nhau, nút nằm cùng một đường.", "Một thẻ chỉ có một hành động."),
       avoid="Không lồng thẻ trong thẻ.", mobile="Một cột, thẻ rộng hết lề."),
    _s(5, "floating-panels", "Floating Panels", "Các khung nổi tách rời trên nền", N, hero="hero-centered",
       names=("floating panel", "floating panels"), soft=("khung noi", "panel noi"), fits="Ứng dụng, sản phẩm công nghệ, trang giới thiệu hiện đại",
       rules=("Mỗi phần là một khung bo góc tách khỏi mép trang.", "Nền trang tối hơn khung một bậc để khung nổi lên.", "Thanh menu cũng là một khung nổi."),
       avoid="Không đặt khung nổi trong khung nổi.", mobile="Khung sát lề 16px, khe giữa các khung nhỏ lại."),
    _s(6, "swiss-grid", "Swiss Grid", "Lưới 12 cột rõ ràng, chữ căn trái, đường kẻ mảnh", N, hero="hero-editorial", effects=STILL,
       names=("swiss grid", "luoi thuy si", "swiss design", "international style"), soft=("swiss", "thuy si"), fits="Portfolio, tư vấn, kiến trúc, văn hóa",
       rules=("Tiêu đề ở cột hẹp bên trái, nội dung ở cột rộng bên phải.", "Mọi phần mở bằng một đường kẻ đậm.", "Căn trái tuyệt đối, không căn giữa."),
       avoid="Không trang trí, không bo góc lớn.", mobile="Tiêu đề lên trên nội dung, đường kẻ giữ nguyên."),
    _s(7, "editorial", "Editorial", "Như trang tạp chí: tiêu đề rất lớn, cột chữ hẹp", N, hero="hero-editorial", order=PROOF_LATE,
       soft=("editorial", "tap chi", "bien tap"), fits="Thương hiệu thủ công, thời trang, ẩm thực, blog",
       rules=("Tiêu đề chạy ngang trang, đoạn dẫn nằm cột hẹp.", "Ảnh khổ rộng xen giữa các đoạn chữ.", "Nhiều khoảng trắng, ít khung."),
       avoid="Không chia quá nhiều cột chữ nhỏ.", mobile="Một cột, tiêu đề vẫn lớn hơn hẳn phần chữ."),
    _s(8, "asymmetric", "Asymmetric", "Lệch có chủ ý, khối lớn khối nhỏ so le", V, hero="split-7-5",
       names=("asymmetric layout",), soft=("asymmetric", "bat doi xung", "so le", "lech"), fits="Thời trang, studio sáng tạo, portfolio",
       rules=("Mỗi hàng có một khối rộng hơn hẳn khối kia.", "Các ô so le theo chiều dọc.", "Một trục căn trái chung giữ trang không rối."),
       avoid="Không lệch ở phần giá và biểu mẫu.", mobile="Bỏ so le, xếp một cột theo thứ tự đọc."),
    _s(9, "monochrome", "Monochrome", "Chỉ đen, trắng và xám; ảnh đen trắng", N, hero="hero-editorial",
       names=("monochrome",), soft=("don sac", "trang den", "den trang"), fits="Nhiếp ảnh, kiến trúc, thời trang cao cấp",
       rules=("Mọi nút và liên kết dùng màu chữ, không dùng màu nhấn.", "Ảnh chuyển đen trắng, rê chuột hiện màu.", "Phân cấp bằng cỡ và độ đậm của chữ."),
       avoid="Không dùng khi màu sản phẩm quyết định việc mua.", mobile="Ảnh giữ đen trắng, không phụ thuộc rê chuột."),
    _s(10, "typography-first", "Typography First", "Chữ là hình ảnh chính, rất ít ảnh", N, hero="hero-text", order=PROOF_LATE,
       names=("typography first", "typography-first"), soft=("typography", "chu lon", "chu la chinh"), fits="Agency, tư vấn, sự kiện, viết lách",
       rules=("Một câu cỡ rất lớn chiếm màn hình đầu.", "Phần kể chuyện là danh sách tiêu đề lớn, không kèm ảnh.", "Đường kẻ mảnh tách các ý."),
       avoid="Không dùng khi khách cần nhìn sản phẩm trước khi mua.", mobile="Cỡ chữ co theo màn hình, không tách dòng giữa từ."),
    _s(11, "parallax", "Parallax", "Ảnh trôi chậm hơn chữ khi cuộn", V, hero="hero-overlay", order=PROOF_LATE,
       effects={"hero": PARALLAX, "feature-story": PARALLAX, "collection": "subtle entrance reveal"},
       soft=("parallax",), fits="Du lịch, khách sạn, thương hiệu kể chuyện",
       rules=("Ảnh khổ cao, chạy hết chiều ngang khung.", "Biên độ trôi nhỏ để chữ luôn dễ đọc.", "Tắt hẳn khi người xem chọn giảm chuyển động."),
       avoid="Không trôi chữ và nút.", mobile="Giảm còn hiện dần; ảnh giữ đúng tỷ lệ."),
    _s(12, "glassmorphism", "Glassmorphism", "Khung kính mờ trên ảnh và ánh sáng nhẹ", V, hero="hero-overlay", surface=Surface.GLASS,
       names=("glassmorphism",), material=True, fits="Ứng dụng, âm nhạc, công nghệ tiêu dùng",
       rules=("Phía sau kính phải có ảnh hoặc ánh sáng để kính có ý nghĩa.", "Chữ luôn nằm trên lớp kính đủ đục.", "Viền sáng mảnh thay cho đường kẻ."),
       avoid="Không chồng kính lên kính.", mobile="Giảm độ mờ; có bản đặc cho máy không hỗ trợ."),
    _s(13, "neumorphism", "Neumorphism", "Khối mềm như nổi lên từ nền", N, hero="hero-centered",
       names=("neumorphism", "neumorphic", "soft ui"), fits="Ứng dụng sức khỏe, đồng hồ, điều khiển thông minh",
       rules=("Khối cùng màu nền, nổi bằng hai bóng mềm ngược chiều.", "Nút và ô nhập vẫn có viền đủ tương phản (chuẩn WCAG 1.4.11).", "Chỉ dùng cho khung chứa, không dùng cho chữ."),
       avoid="Không để nút chỉ phân biệt bằng bóng.", mobile="Bóng nhỏ lại, lề trong giữ nguyên."),
    _s(14, "horizontal-scroll", "Horizontal Scroll", "Trượt ngang qua từng khung", V, hero="hero-editorial", order=WORK_FIRST,
       names=("horizontal scroll",), soft=("cuon ngang", "truot ngang"), fits="Portfolio, bộ sưu tập, dòng thời gian",
       rules=("Luôn lộ một phần khung kế tiếp để biết còn nội dung.", "Dừng đúng mép từng khung.", "Trang vẫn cuộn dọc bình thường; chỉ dải nội dung trượt ngang."),
       avoid="Không giấu giá, điều khoản hoặc nút mua trong dải trượt.", mobile="Vuốt ngang bằng tay, khung chiếm khoảng 4/5 màn hình."),
    _s(15, "immersive-3d", "3D Immersive", "Không gian 3D sau tiêu đề, khung nghiêng có chiều sâu", N, hero="hero-centered",
       effects={"hero": "subtle entrance reveal + 3D scene (Three.js) behind the headline"},
       names=("3d immersive", "immersive 3d"), soft=("immersive", "3d"), fits="Công nghệ, game, sản phẩm điện tử",
       rules=("Cảnh 3D nằm sau tiêu đề, không che chữ.", "Khung ảnh nghiêng nhẹ theo phối cảnh, thẳng lại khi rê chuột.", "Không có WebGL thì trang vẫn đủ nội dung."),
       avoid="Không bắt khách chờ 3D tải xong mới đọc được.", mobile="Bỏ phối cảnh, cảnh 3D nhẹ hơn."),
    _s(16, "notion-style", "Notion-style", "Như một trang tài liệu: một cột, gọn, có thanh bên", N, hero="hero-text", order=PROOF_LATE,
       names=("notion style", "notion-style"), soft=("notion", "tai lieu"), fits="Tài liệu, ghi chú, sản phẩm năng suất, blog",
       rules=("Một cột chữ hẹp, dòng ngắn dễ đọc.", "Thanh bên nhạt màu chứa mục lục.", "Khối nội dung phân bằng khoảng trắng và đường kẻ mảnh."),
       avoid="Không chèn dải màu lớn.", mobile="Thanh bên thành menu, một cột giữ nguyên."),
    _s(17, "linear-style", "Linear-style", "Chuẩn xác, khung nối liền bằng đường kẻ 1px, ánh sáng nhẹ", N, hero="hero-editorial", effects=STILL,
       names=("linear style", "linear-style"), soft=("linear",), fits="SaaS, công cụ lập trình, sản phẩm kỹ thuật",
       rules=("Tiêu đề lớn, chữ chặt, đoạn dẫn và nút nằm một hàng.", "Các ô dính nhau, ngăn bằng đường kẻ 1px.", "Một quầng sáng rất nhẹ theo màu thương hiệu ở đầu trang."),
       avoid="Không dùng bóng đổ nặng hay nhiều màu.", mobile="Các ô xếp dọc, vẫn ngăn bằng đường kẻ."),
    _s(18, "developer-console", "Developer Console", "Như cửa sổ dòng lệnh: khung, dấu nhắc, số dòng", C, hero="split-7-5", effects=STILL,
       names=("developer console", "dev console"), soft=("console", "terminal", "dong lenh"), fits="API, công cụ lập trình, hạ tầng, an ninh mạng",
       rules=("Khung có thanh tiêu đề như cửa sổ ứng dụng.", "Tiêu đề phần mở bằng dấu nhắc lệnh.", "Danh sách đánh số dòng."),
       avoid="Không bắt người không biết kỹ thuật đọc lệnh.", mobile="Khung hết lề, số dòng giữ nguyên."),
    _s(19, "e-commerce", "E-commerce", "Sản phẩm hiện ngay, giá và nút mua rõ", C, hero="split-7-5", order=PRODUCTS_FIRST, swap={"collection": "products"},
       names=("e-commerce layout", "ecommerce layout"), soft=("e-commerce", "ecommerce", "thuong mai dien tu", "ban hang online"), fits="Cửa hàng trực tuyến",
       rules=("Phần mở đầu thấp để sản phẩm lọt vào màn hình đầu.", "Lưới bốn cột, ảnh cùng tỷ lệ, giá nằm cùng một đường.", "Lý do yên tâm mua nằm ngay dưới sản phẩm."),
       avoid="Không để khách cuộn quá hai màn hình mới thấy giá.", mobile="Hai cột sản phẩm, nút đủ lớn để bấm."),
    _s(20, "ai-workspace", "AI Workspace", "Thanh bên, một khung trung tâm như ô trò chuyện", N, hero="hero-centered", order=FIGURES_FIRST,
       names=("ai workspace", "khong gian lam viec ai"), soft=("chatbot", "tro chuyen ai"), fits="Sản phẩm AI, trợ lý, công cụ sáng tạo",
       rules=("Khung chính ở giữa, rộng vừa phải, là nơi mắt dừng đầu tiên.", "Gợi ý xếp thành hàng khung nhỏ ngay dưới.", "Thanh bên trái yên tĩnh, không tranh chú ý."),
       avoid="Không dùng hiệu ứng lấp lánh để nói “đây là AI”.", mobile="Thanh bên thành menu; khung chính hết lề."),
    _s(21, "dashboard-minimalism", "Dashboard Minimalism", "Ít khung, số lớn, nhiều khoảng trắng", N, hero="hero-editorial", order=FIGURES_FIRST,
       names=("dashboard minimalism", "minimal dashboard", "dashboard toi gian"), fits="Tài chính cá nhân, sức khỏe, báo cáo gọn",
       rules=("Số là nhân vật chính, nhãn nhỏ và nhạt.", "Không viền khung; ngăn bằng khoảng trắng và một đường kẻ.", "Mỗi màn hình tối đa bốn số."),
       avoid="Không dùng khi người xem cần nhiều dữ liệu cùng lúc.", mobile="Hai số mỗi hàng."),
    _s(22, "brutalist", "Brutalist Web", "Thô, thẳng, viền dày, không trang trí", C, hero="hero-editorial", effects=STILL, order=WORK_FIRST,
       names=("brutalist web", "brutalist", "brutalism"), material=True, fits="Nghệ thuật, sự kiện, studio, thương hiệu gai góc",
       rules=("Lưới lộ rõ bằng viền dày, không bo góc, không bóng.", "Chữ in hoa rất lớn.", "Ảnh đặt nguyên khối, không hiệu ứng mềm."),
       avoid="Không dùng cho y tế, tài chính hoặc khách lớn tuổi.", mobile="Ô xếp dọc, viền dày giữ nguyên."),
    _s(23, "neo-brutalism", "Neo-brutalism", "Viền đậm, bóng cứng, mảng màu vui", C, hero="split-7-5", effects=STILL, order=WORK_FIRST, surface=Surface.BRUTAL,
       names=("neo-brutalism", "neo brutalism", "neobrutalism"), material=True, fits="Sản phẩm cho người trẻ, giáo dục, công cụ sáng tạo",
       rules=("Viền 2px và bóng lệch cứng cho mọi khối bấm được.", "Một mảng màu nhấn lớn duy nhất.", "Bố cục vẫn theo lưới để dễ đọc."),
       avoid="Không rải nhiều màu mạnh cùng lúc.", mobile="Bóng lệch nhỏ lại để không tràn lề."),
    _s(24, "material-design", "Material Design", "Bề mặt phân tầng, khung sắc độ nhạt theo màu thương hiệu", C, hero="split-7-5",
       names=("material design", "material you"), soft=("material",), fits="Ứng dụng, dịch vụ công, giáo dục",
       rules=("Khung tô sắc độ rất nhạt của màu thương hiệu.", "Độ nổi thể hiện thứ bậc: càng quan trọng càng nổi.", "Nút bo tròn, vùng bấm ít nhất 48px."),
       avoid="Không dùng nhiều độ nổi trên cùng một hàng.", mobile="Một cột, thanh trên cố định."),
    _s(25, "apple-minimalism", "Apple-style Minimalism", "Một sản phẩm, tiêu đề giữa, ô ảnh lớn bo tròn", V, hero="hero-centered", effects=STILL, order=PROOF_LATE,
       names=("apple style", "apple-style", "kieu apple"), fits="Sản phẩm đơn lẻ, thiết bị, mỹ phẩm cao cấp",
       rules=("Mỗi màn hình một ý, một ảnh lớn.", "Ô ảnh nền nhạt ghép đôi.", "Chữ ngắn, rất ít màu."),
       avoid="Không căn giữa đoạn dài hơn hai dòng.", mobile="Ô ảnh xếp dọc, tiêu đề căn trái."),
    _s(26, "grid-magazine", "Grid Magazine", "Một bài lớn dẫn đầu, các bài nhỏ xếp cột bên", N, hero="hero-editorial", effects=STILL, order=WORK_FIRST,
       names=("grid magazine", "luoi tap chi", "tap chi dang luoi"), fits="Tin tức, blog, ẩm thực, văn hóa",
       rules=("Một nội dung chính lớn gấp đôi phần còn lại.", "Cột phụ là ảnh nhỏ kèm chữ.", "Đường kẻ dọc ngăn các cột."),
       avoid="Không để nhiều nội dung cùng cỡ cạnh tranh nhau.", mobile="Bài chính trước, các bài nhỏ dạng hàng."),
    _s(27, "masonry", "Masonry", "Ảnh cao thấp khác nhau xếp so le như tường gạch", V, hero="hero-editorial", order=WORK_FIRST,
       names=("masonry",), soft=("pinterest", "tuong gach"), fits="Ảnh, cảm hứng, thời trang, tranh",
       rules=("Giữ tỷ lệ riêng của từng ảnh.", "Khe dọc và ngang bằng nhau.", "Chú thích ngắn nằm ngay dưới ảnh."),
       avoid="Không dùng khi cần so sánh giá giữa các món.", mobile="Một cột, ảnh giữ tỷ lệ."),
    _s(28, "fullscreen-hero", "Full-screen Hero", "Ảnh tràn màn hình đầu, chữ nằm trên ảnh", V, hero="hero-overlay",
       names=("full-screen hero", "full screen hero", "fullscreen hero", "hero toan man hinh"), fits="Nhà hàng, khách sạn, du lịch, thời trang",
       rules=("Ảnh đầu cao bằng màn hình, có lớp tối để chữ đọc được.", "Một tiêu đề, một nút chính.", "Phần sau bắt đầu ngay khi cuộn."),
       avoid="Không dùng ảnh mờ hoặc có chữ sẵn.", mobile="Cao theo màn hình thật, chữ ở nửa dưới."),
    _s(29, "sidebar-navigation", "Sidebar Navigation", "Menu cố định bên trái suốt trang", N, hero="hero-editorial",
       names=("sidebar navigation", "sidebar nav"), soft=("sidebar", "menu ben trai", "thanh ben trai"), fits="Portfolio, tài liệu, thương hiệu nhỏ nhiều mục",
       rules=("Menu luôn thấy, đứng yên khi cuộn.", "Logo trên cùng, liên kết bên dưới.", "Nội dung dùng hết phần còn lại."),
       avoid="Không dùng khi menu có quá nhiều tầng.", mobile="Thành thanh trên có nút menu."),
    _s(30, "command-center", "Command Center", "Phòng điều hành: nhiều khung dữ liệu khít nhau", C, hero="split-7-5", effects=STILL, order=FIGURES_FIRST,
       names=("command center",), soft=("control room", "phong dieu hanh", "trung tam dieu hanh"), fits="Vận hành, logistics, an ninh, giám sát",
       rules=("Số liệu lên ngay dưới phần mở đầu.", "Khung khít nhau, ngăn bằng đường kẻ, ít khoảng trống.", "Số căn thẳng cột, cùng độ rộng chữ số."),
       avoid="Không dùng cho khách lần đầu cần được dẫn dắt.", mobile="Khung xếp dọc, số liệu hai cột."),
    _s(31, "multi-column", "Multi-column Workspace", "Nhiều cột làm việc song song", C, hero="split-7-5", effects=STILL,
       names=("multi-column", "multi column"), soft=("nhieu cot",), fits="Công cụ làm việc, email, quản lý dự án",
       rules=("Các cột cùng chiều cao, ngăn bằng đường kẻ dọc.", "Mỗi cột một việc, đọc từ trái sang phải.", "Câu hỏi thường gặp cũng chia cột."),
       avoid="Không quá bốn cột.", mobile="Xếp dọc theo thứ tự trái sang phải."),
    _s(32, "asymmetric-split", "Asymmetric Split Grid", "Chia lệch 8/4 rồi đảo bên", V, hero="split-7-5", effects=STILL,
       names=("asymmetric split", "asymmetric split grid"), soft=("chia lech",), fits="Kiến trúc, nội thất, thương hiệu cao cấp",
       rules=("Mỗi hàng chia hai phần lệch, hàng sau đảo lại.", "Các phần nối liền bằng đường kẻ.", "Phần rộng luôn chứa ảnh hoặc ý chính."),
       avoid="Không chia lệch khi hai bên quan trọng như nhau.", mobile="Phần rộng trước, phần hẹp sau."),
    _s(33, "layered-ui", "Layered UI", "Các lớp chồng nhẹ lên nhau tạo chiều sâu", V, hero="split-7-5", effects=STILL,
       names=("layered ui", "layered layout"), soft=("layered", "xep lop", "chong lop"), fits="Ứng dụng, sản phẩm công nghệ, thương hiệu trẻ",
       rules=("Khung chữ chồng nhẹ lên mép ảnh.", "Phần sau trượt đè lên phần trước bằng góc bo.", "Lớp trên luôn đặc để chữ dễ đọc."),
       avoid="Không chồng chữ lên chữ.", mobile="Bỏ chồng ảnh, giữ góc bo giữa các phần."),
    _s(34, "glass-dashboard", "Glass Panel Dashboard", "Bảng điều khiển bằng khung kính mờ", C, hero="split-7-5", effects=STILL, order=FIGURES_FIRST, surface=Surface.GLASS,
       names=("glass panel dashboard", "glass dashboard", "dashboard kinh"), fits="Nhà thông minh, tài chính, phân tích",
       rules=("Thanh bên và chỉ số là khung kính.", "Ánh sáng nền rất nhẹ theo màu thương hiệu.", "Số liệu luôn trên nền đủ đục."),
       avoid="Không đặt bảng nhiều hàng trên kính trong.", mobile="Khung kính xếp dọc, thanh bên thành thanh trên."),
    _s(35, "data-dense", "Data-dense Dashboard", "Nhiều dữ liệu, hàng sát nhau, gần như bảng", C, hero="split-7-5", effects=STILL, order=FIGURES_FIRST,
       names=("data-dense", "data dense", "mat do du lieu cao"), fits="Giao dịch, phân tích, kho vận",
       rules=("Mục xếp thành hàng: ảnh nhỏ, tên, số.", "Khoảng cách theo bậc nhỏ nhất của thang nhưng vùng bấm vẫn 48px.", "Hai cột danh sách trên màn hình rộng."),
       avoid="Không dùng cho trang bán cảm xúc.", mobile="Một cột hàng, giá nằm bên phải."),
    _s(36, "marketplace", "Marketplace", "Chợ: lọc nhanh, nhiều món, mua ngay", C, hero="split-7-5", order=PRODUCTS_FIRST, swap={"collection": "products"},
       soft=("marketplace", "san giao dich", "cho truc tuyen"), fits="Sàn nhiều người bán, đặt món, thuê đồ",
       rules=("Mở đầu thấp như một dải, sản phẩm chiếm phần lớn trang.", "Thẻ có khung để phân biệt nhiều người bán.", "Bộ lọc nằm ngay trên lưới."),
       avoid="Không bỏ trống lưới khi ít món.", mobile="Một cột, bộ lọc kéo ngang."),
    _s(37, "portfolio-showcase", "Portfolio Showcase", "Tác phẩm lớn lên đầu, chữ rất ít", V, hero="hero-editorial", order=WORK_FIRST,
       names=("portfolio showcase", "trung bay tac pham"), soft=("showcase",), fits="Nhà thiết kế, nhiếp ảnh, kiến trúc, studio",
       rules=("Tác phẩm xuất hiện ngay sau câu giới thiệu.", "Hai cột ảnh lớn so le.", "Tên và năm nhỏ, nằm dưới ảnh."),
       avoid="Không giấu tác phẩm sau phần giới thiệu dài.", mobile="Một ảnh mỗi hàng, hết lề."),
    _s(38, "storytelling-scroll", "Storytelling Scroll", "Cuộn tới đâu kể tới đó, mỗi chương một màn hình", N, hero="hero-overlay", order=PROOF_LATE,
       effects={"hero": "subtle entrance reveal", "feature-story": PARALLAX, "collection": "subtle entrance reveal"},
       names=("storytelling scroll", "scrollytelling", "cuon ke chuyen"), fits="Thương hiệu có câu chuyện, chiến dịch, phi lợi nhuận",
       rules=("Mỗi chương cao gần một màn hình, đánh số.", "Ảnh đứng yên trong lúc chữ trôi qua.", "Kết bằng đúng một lời mời."),
       avoid="Không dùng khi khách chỉ cần giá và nút mua.", mobile="Chương xếp dọc, ảnh trước chữ."),
    _s(39, "dark-luxury", "Dark Luxury", "Tối, sang, đường chỉ mảnh màu thương hiệu", V, hero="hero-overlay", order=PROOF_LATE,
       names=("dark luxury",), fits="Trang sức, rượu, nước hoa, khách sạn cao cấp",
       rules=("Hợp nhất với tông nền tối.", "Đường chỉ mảnh màu thương hiệu thay cho khung.", "Khoảng trắng rộng, ảnh lớn, chữ thưa."),
       avoid="Không dùng nhiều màu nhấn.", mobile="Giữ khoảng trắng, ảnh hết lề."),
    _s(40, "organic-fluid", "Organic / Fluid", "Đường cong mềm, ảnh bo tự nhiên", N, hero="split-7-5",
       names=("organic layout", "fluid layout", "organic fluid", "organic / fluid"), soft=("organic", "fluid", "uon luon", "duong cong"), fits="Spa, thực phẩm sạch, trẻ em, sức khỏe",
       rules=("Ảnh bo cong không đều như viên sỏi.", "Các phần nối nhau bằng mép cong.", "Không dùng góc vuông sắc."),
       avoid="Không uốn cong khung chữ dài.", mobile="Giữ ảnh cong, mép phần cong nhẹ hơn."),
    _s(41, "studio-minimal", "Studio Minimal", "Tối giản kiểu studio thiết kế: nhãn nhỏ bên trái, nội dung bên phải, một màu nhấn", N,
       hero="hero-editorial", effects=STILL, order=WORK_FIRST, swap={"collection": "work", "bestsellers": "work"},
       names=("studio minimal", "toi gian kieu studio", "kieu studio thiet ke", "studio toi gian"),
       fits="Agency, studio thiết kế, portfolio, tư vấn, phần mềm",
       rules=("Một kiểu chữ cho cả trang; tiêu đề lớn, chữ khít, không đậm quá.",
              "Mỗi phần mở bằng một nhãn nhỏ màu xám ở cột trái, nội dung bắt đầu từ giữa trang.",
              "Nền một màu, khoảng trắng rộng thay cho dải nền xen kẽ.",
              "Màu nhấn chỉ đặt ở chỗ muốn khách bấm: khối lời mời cuối trang và nút chính.",
              "Câu giới thiệu hai tông: ý chính đậm, phần giải thích xám.",
              "Tác phẩm / sản phẩm là một danh sách tên lớn; rê chuột hay chạm vào tên nào thì ảnh lớn bên cạnh đổi theo.",
              "Giao diện sản phẩm đặt trong khung thiết bị viền tối.",
              "Chân trang kết bằng tên thương hiệu rất lớn chạy hết chiều ngang."),
       avoid="Không thêm màu nhấn thứ hai, không đổ bóng, không khung lồng khung.",
       mobile="Nhãn lên trên nội dung, số liệu xếp hai cột, tên ở chân trang vẫn hết chiều ngang."),
]
STYLES: dict[str, LayoutStyle] = {s.id: s for s in _ALL}

# Suggested in the B3 question, by kind of site: options to pick from, never applied on their own.
SUGGESTED: dict[Domain, tuple[str, ...]] = {
    Domain.ECOMMERCE: ("e-commerce", "bento-grid", "editorial", "fullscreen-hero", "masonry"),
    Domain.SAAS: ("linear-style", "bento-grid", "ai-workspace", "dashboard-minimalism", "developer-console"),
    Domain.BOOKING: ("fullscreen-hero", "split-screen", "organic-fluid", "storytelling-scroll", "card-based"),
    Domain.EDTECH: ("card-based", "notion-style", "bento-grid", "material-design", "split-screen"),
    Domain.PORTFOLIO: ("portfolio-showcase", "studio-minimal", "swiss-grid", "typography-first", "grid-magazine"),
}
DEFAULT_SUGGESTED = ("bento-grid", "swiss-grid", "split-screen", "editorial", "card-based")


def style(id_: str | None) -> LayoutStyle | None:
    return STYLES.get(id_ or "")


# ------------------------------------------------------------------ recognising a style in the user's words
_LAYOUT_BEFORE = re.compile(r"\b(?:layout|bo cuc)(?:\s+(?:dang|theo|kieu|la|phong cach))?\s+$")
_KIND_BEFORE = re.compile(r"\b(?:kieu|phong cach|style|giong)(?:\s+(?:dang|theo|bo cuc|layout))?\s+$")
_LAYOUT_AFTER = re.compile(r"^\s*[- ]?\s*(?:layout|style)\b")


def named_styles(text: str, answering: bool = False) -> list[str]:
    """Styles the text names, in the order written. `answering`: the text answers the layout question, so
    everyday words ("console", "card") count without "bố cục" beside them. A negated name is not taken."""
    t = fold(text or "")
    table = [(phrase, s, kind) for s in _ALL for kind, phrases in
             (("name", s.names), ("soft", (s.id, s.name, *s.soft))) for phrase in phrases]
    found: list[tuple[int, str]] = []
    taken: list[tuple[int, int]] = []
    for phrase, s, kind in sorted(table, key=lambda x: -len(x[0])):  # longest first: "neo-brutalism" before "brutalism"
        for m in re.finditer(rf"(?<![\w-]){re.escape(fold(phrase))}(?!\w|-luxury|-organic)", t):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            before, after = t[:m.start()], t[m.end():]
            layout_word = bool(_LAYOUT_BEFORE.search(before) or _LAYOUT_AFTER.match(after))
            ok = answering or layout_word or (not s.material and (kind == "name" or bool(_KIND_BEFORE.search(before))))
            if not ok:
                continue
            taken.append(m.span())
            # the user's own letters when they line up with the folded text ("đừng" is a no, "dùng" is not)
            if not negates(text[:m.start()] if len(text or "") == len(t) else before):
                found.append((m.start(), s.id))
    return list(dict.fromkeys(i for _, i in sorted(found)))


def style_in_text(text: str, answering: bool = False) -> str | None:
    """The one style the text names; None when it names none or several (asked again, decision 8)."""
    named = named_styles(text, answering)
    return named[0] if len(named) == 1 else None


_ASKING = re.compile(r"\?|\bla gi\b|\bnghia la\b|\bkhac gi\b|\bkhac nhau\b|\bthe nao\b|\bnhu nao\b|\bra sao\b|\bgiai thich\b")


def explain(message: str) -> str | None:
    """A question about styles ("Bento là gì?") -> what they are, in plain words; None when it is not one."""
    if not _ASKING.search(fold(message or "")):
        return None
    named = [STYLES[i] for i in named_styles(message, answering=True)[:3]]
    if not named:
        return None
    return " ".join(f"{s.name}: {s.vi[0].lower()}{s.vi[1:]}. Hợp với {s.fits[0].lower()}{s.fits[1:]}. {s.avoid}" for s in named)


# ------------------------------------------------------------------ B3 question
def layout_options(domain: Domain | None) -> list[Option]:
    ids = SUGGESTED.get(domain, DEFAULT_SUGGESTED) if domain else DEFAULT_SUGGESTED
    return [Option(value=i, label=STYLES[i].name, hint=STYLES[i].vi) for i in ids]


MORE_NOTE = (f" Ba hướng đầu là cách chung; các kiểu còn lại hợp với loại trang của bạn. "
             f"Bạn cũng có thể gõ tên một trong {len(_ALL)} kiểu Chroma biết (ví dụ: Swiss Grid, Masonry, Notion-style).")


def layout_changes(value: str, surface: str | None) -> dict[str, str]:
    """Pillar values a layout answer sets: a style brings its base layout, and its material when it needs one."""
    s = STYLES.get(value)
    if s is None:
        return {"layout": value, "layout_style": ""}
    out = {"layout": s.base.value, "layout_style": s.id}
    if s.surface and s.surface.value != surface:
        out["surface"] = s.surface.value
    return out


# ------------------------------------------------------------------ planning
FIXED = {"announcement", "site-header", "hero", "closing-cta", "site-footer"}


def restyle(sections: list, style_id: str | None, *, keep_order: bool, swaps: dict) -> list:
    """The page's sections in this style: its opening, its order (unless the user listed theirs), its effects.
    Two neighbours never end up with the same structure; a swap that would do that is dropped."""
    s = style(style_id)
    if s is None:
        return sections
    out = [x.model_copy(deep=True) for x in sections]
    for x in out:
        if x.id == "hero" and s.hero and "Yêu cầu của bạn:" not in x.content:
            x.structure = s.hero
        if x.id in s.effects:
            x.effect = s.effects[x.id]
    if not keep_order:
        for n, x in enumerate(out):
            if (kind := s.swap.get(x.id)) and kind in swaps:
                out[n] = swaps[kind].model_copy(deep=True, update={"id": x.id, "name": x.name, "surface": x.surface})
        by_id = {x.id: x for x in out}
        order = [i for i in s.order if i in by_id]  # a page without some of these sections keeps the others' order
        if len(order) > 1:
            slots = [n for n, x in enumerate(out) if x.id in order]
            for n, i in zip(slots, order):
                out[n] = by_id[i]
            body = [x for x in out if x.id in order]
            for n, x in enumerate(body):  # plain / tinted rhythm follows the new order
                x.surface = "alt" if n % 2 == 0 else None
    if any(a.structure == b.structure for a, b in zip(out, out[1:])):
        return sections
    return out


# ------------------------------------------------------------------ what the models and documents read
def rules_for(style_id: str | None) -> list[str]:
    s = style(style_id)
    if s is None:
        return []
    return [f"Layout style: {s.name} — {s.vi}.", *[f"Layout style: {r}" for r in s.rules],
            f"Layout style, avoid: {s.avoid}", f"Layout style, mobile: {s.mobile}"]


def intent_line(style_id: str | None) -> list[str]:
    s = style(style_id)
    return [f"- **Kiểu bố cục:** {s.name} ({s.vi}). {' '.join(s.rules)} {s.avoid}"] if s else []


def catalogue() -> str:
    """One line per style, for a model that has to recognise or explain them."""
    return "\n".join(f"- {s.id}: {s.name} — {s.vi}. Hợp: {s.fits}." for s in _ALL)


def render_kb() -> str:
    lines = [f"# Kho {len(_ALL)} kiểu bố cục (Creative)", "",
             "> File này được tạo từ `backend/chromaswarm/agents/layout_library.py` (một nguồn duy nhất). Sửa ở đó rồi chạy",
             "> `cd backend && uv run python -m chromaswarm.agents.layout_library > ../knowledge-base/LAYOUT_LIBRARY.md`.",
             "> Mỗi kiểu là quy luật bố cục chung, dựng bằng token và thành phần của ChromaSwarm; không sao chép giao diện",
             "> của sản phẩm nào (tên như Linear, Notion, Apple chỉ để gọi phong cách).", "",
             "Cách dùng: người dùng gọi tên kiểu (lời đầu tiên, câu hỏi bố cục ở B3, góp ý ở B7/B12) hoặc chọn từ gợi ý.",
             "Không gọi tên thì không áp dụng kiểu nào; hệ thống không tự chọn thay.", "",
             "## Gợi ý theo loại trang", ""]
    lines += [f"- **{d.value}**: {', '.join(STYLES[i].name for i in ids)}" for d, ids in SUGGESTED.items()]
    for s in _ALL:
        lines += ["", f"## {s.no}. {s.name} (`{s.id}`)", "", f"{s.vi}.", "",
                  f"- **Hợp với:** {s.fits}.",
                  f"- **Nền tảng:** `{s.base.value}`; mở đầu `{s.hero or 'theo hướng bố cục'}`"
                  + (f"; thứ tự {' → '.join(s.order)}" if s.order else "")
                  + (f"; {', '.join(f'{k} dựng như {v}' for k, v in s.swap.items())}" if s.swap else "")
                  + (f"; chất liệu `{s.surface.value}`" if s.surface else "") + ".",
                  *[f"- {r}" for r in s.rules], f"- **Tránh:** {s.avoid}", f"- **Điện thoại:** {s.mobile}"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(render_kb(), end="")
