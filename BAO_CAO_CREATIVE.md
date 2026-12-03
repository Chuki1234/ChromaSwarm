# Báo cáo chế độ Creative — 30/11/2026

> **Đo lại 2026-12-01:** đếm từng lệnh gọi (OpenRouter trả phí kèm câu trả lời), một trang Creative tốn **$0,022** (50 lệnh, 131.231 token vào, 15.541 token ra,
> bot ảnh tắt) và **9,5 phút**. Khớp ước tính $0,015–0,022 bên dưới. Con số $0,28 từng ghi ở đây suy từ số dư nên không tin được;
> số dư trên key giảm nhiều hơn tổng phí các lệnh đo được, chưa rõ lý do (`research/two-ai/BAO_CAO.md`, mục Chi phí).

Nhánh `quoccuong`, commit `0aa8cb1` (đã gộp `main` mới nhất). PR: https://github.com/Chuki1234/ChromaSwarm/pull/3

## Tóm tắt

| Mục | Kết quả |
|---|---|
| Một lần chạy Creative trọn vẹn (B1 → B12, trang chủ tiệm bánh, 8 phần) | **3 phút 35 giây**, qua Master QA |
| Token AI đã dùng ở lần chạy này | **0**: tài khoản OpenRouter đang hết tiền (lỗi 402), trang được dựng hoàn toàn bằng luật |
| Token AI nếu tài khoản còn tiền (ước tính) | **khoảng 70.000 – 110.000 token / lần**, khoảng **0,015 – 0,022 USD (≈ 400 – 600₫)** |
| Thời gian nếu có AI (ước tính) | thêm khoảng 1 – 3 phút, tức **4 – 6 phút / lần** |
| Test tự động | **534 test qua**, 1 test bỏ qua; Studio không lỗi kiểu (tsc) |
| Sản phẩm | Trang dùng được thật: đặt bánh, giỏ hàng, chuyển khoản VietQR, Zalo / gọi, chính sách, SEO. Không tràn ngang ở 1440 / 1024 / 375. Chữ và ảnh vẫn là chữ mẫu theo ngành và ảnh stock vì không có AI. |

---

## 1. Đã làm được gì

### Trang web dựng ra làm việc thật (không còn nút giả)
- **Form đặt hàng thật sau nút chính:** món, số lượng, ngày giờ, nhận tại tiệm hoặc giao, tên, số điện thoại. Có kiểm lỗi từng ô; đơn lưu vào `data/orders.jsonl` hoặc gửi tới webhook.
- **Các form thanh toán, đặt lịch, liên hệ và đăng ký nhận tin** đều gửi đi thật.
- **Giỏ hàng giữ món khi chuyển trang:** đồng bộ giữa các tab; trang giỏ đọc và sửa được; giỏ tự xoá sau khi đặt xong.
- **Mọi link đều dẫn tới chỗ có thật:**
  - menu tiếng Việt ngắn gọn;
  - thẻ sản phẩm mở trang chi tiết của đúng món;
  - danh mục mở trang Sản phẩm đã lọc sẵn;
  - "Đặt trước" mở form ở mọi trang.
  - QA có luật `dead-link` để bắt link chết.
- **Ô sắp xếp theo giá và nút "Hiện thêm sản phẩm"** chạy thật.
- **VietQR:** khách chọn chuyển khoản thì hiện mã QR đúng số tiền, nội dung chuyển khoản là mã đơn.
- **Nút Zalo / Gọi nổi trên điện thoại:** tự ẩn khi khách cuộn tới chân trang.
- **Chân trang:**
  - địa chỉ, giờ mở cửa, Zalo, email đều bấm được;
  - link chỉ đường trên Google Maps;
  - link Facebook / Instagram;
  - link trang chính sách.
- **Trang `/chinh-sach`:** chỉ ghi chính sách chủ tiệm tự viết, cộng phần "thông tin của bạn được dùng thế nào". Không có chính sách nào bị tự bịa.
- **SEO:**
  - tiêu đề là tên tiệm, có mô tả trang;
  - ảnh hiện ra khi chia sẻ link lên Zalo / Facebook;
  - favicon;
  - `sitemap.xml`, `robots.txt`;
  - trang 404 tiếng Việt.
- **Chủ tiệm:**
  - xem đơn ở `/quan-ly-don`, cần mật khẩu `ADMIN_PASSWORD`;
  - nhận tin Telegram mỗi khi có đơn mới.

### Đúng nội dung, không bịa
- **Chữ mẫu theo 16 ngành:**
  - tiệm bánh, đồ ăn, thời trang, mỹ phẩm, nội thất;
  - quán cà phê, nhà hàng, nail, tóc, phòng khám, spa;
  - khách sạn / homestay, bất động sản, công ty dịch vụ, trung tâm ngoại ngữ, studio chụp ảnh.
- **Form "nội dung thật" ở B4:**
  - mô tả, điểm khác biệt, danh sách và giá (kèm ảnh từng món), số liệu, lời khách, hỏi đáp, liên hệ;
  - mạng xã hội, tài khoản nhận chuyển khoản, chính sách.
- **Tên tiệm lấy trọn:** "Bếp Nhà Mây", "Gác Nhỏ", "Hồng Nhung"; không còn bị cắt hay lấy cả câu.
- **Màu người dùng chọn** được dùng cho nút chính.
- **Giá viết một kiểu** ("85k" thành "85.000₫"), cả trên trang lẫn trong form.
- **Ảnh đúng món:** mỗi món nhận ảnh của chính nó, không lặp ảnh. Không có ảnh đúng thì để khung trống màu nền, không lấy ảnh món khác.
- **Không bịa phí giao hàng:** ghi "Báo khi xác nhận".
- **Bộ lọc "chữ kiểu AI":** câu theo công thức sáo rỗng hoặc chữ của ngành khác đều bị trả lại.

### Báo đúng khi AI hỏng
- Sau lỗi 402 hoặc 401 đầu tiên, hệ thống ngừng gọi AI 10 phút.
- Studio hiện dòng "AI đang tạm dừng" kèm lý do, nên không ai tưởng chữ mẫu là do AI viết.

### Sửa sau khi đóng vai khách
- **Ô email bị bóp còn vài pixel:** chân trang chia 4 cột mà chỉ có 3 khối. Đã sửa.
- **FAQ lệch lề 6px:** đã sửa.
- **Chân trang dồn mọi thứ vào một dòng:** giờ mỗi thứ một dòng.
- **Phần giới thiệu lặp lại ảnh của thẻ sản phẩm:** đã sửa.
- **Nút "Xem nhanh" viết thường tên món:** đã sửa.
- **Cửa sổ "Xem nhanh" sơ sài:** giờ có ảnh món, giá, mô tả, đóng bằng Esc.
- **Menu điện thoại dính vào nội dung bên dưới:** giờ có bóng đổ, đường kẻ giữa các mục và nút "Đặt bánh".

Chi tiết từng lỗi nằm trong [BAO_CAO_TEST_NGUOI_DUNG.md](BAO_CAO_TEST_NGUOI_DUNG.md).

---

## 2. Một lần chạy Creative: thời gian và token

### Cách đo
- **Đề bài:** "mình mở tiệm bánh tên Bếp Nhà Mây ở Đà Nẵng, bán bánh mì sourdough với bánh ngọt, muốn có web để khách đặt bánh online".
- **Các câu trả lời:**
  - phong cách ấm áp;
  - bố cục nhiều sản phẩm;
  - màu nâu;
  - khách là dân văn phòng và mẹ bỉm sữa;
  - form B4 điền 4 món có giá, liên hệ, Facebook, tài khoản Vietcombank (số giả để test), chính sách giao hàng.
- **Máy:** chạy B1 → B12 trên máy này. Trình duyệt chạy ẩn, không có hiệu ứng con trỏ.
- **Đếm token:** mọi lần hệ thống định gọi AI đều được ghi lại (vai nào, gửi bao nhiêu chữ, kèm mấy ảnh, giới hạn trả lời bao nhiêu). Không gì được gửi đi thật.
- **Đổi chữ ra token:**
  - phần hướng dẫn tiếng Anh: khoảng 3,5 ký tự = 1 token;
  - phần tiếng Việt: khoảng 2,5 ký tự = 1 token;
  - mỗi ảnh chụp khoảng 1.200 token;
  - phần AI trả lời: tính bằng nửa giới hạn.
- **Giá:** theo bảng giá công khai của OpenRouter ngày 30/11/2026:
  - `qwen/qwen3.8-flash`: 0,15 USD / 1 triệu token vào, 0,47 USD / 1 triệu token ra;
  - `qwen/qwen3-coder-next` hiện chưa được Creative dùng.

### Thời gian theo bước (đo thật, không có AI)

| Bước | Thời gian | Ghi chú |
|---|---|---|
| B1 – B7: hỏi đáp, kế hoạch | dưới 1 giây | Máy trả lời ngay. Thực tế là thời gian người dùng gõ. Có AI thì mỗi câu chờ thêm khoảng 2 – 6 giây. |
| B8 – B9: dựng 8 phần, mỗi phần chụp kiểm tra | 54 giây | |
| B10: ghép trang | 28 giây | |
| B11: Master QA lần 1 | 28 giây | Bộ chấm thiết kế yêu cầu dựng lại một lượt cho đẹp hơn |
| B8 – B11: lượt dựng thứ 2 và QA lần 2 | 105 giây | Qua QA |
| B12: bàn giao | — | |
| **Tổng** | **3 phút 35 giây** | Bật Studio có hiệu ứng con trỏ thì lâu hơn (chưa đo) |

### Token theo bước

| Việc | Số lần gọi AI | Ảnh | Token vào | Token ra |
|---|---|---|---|---|
| B1 hiểu đề bài | 1 | 0 | ~240 | ~750 |
| B2 đọc brief | 1 | 0 | ~1.190 | ~1.250 |
| B3 hiểu câu trả lời | 2 | 0 | ~510 | ~1.500 |
| B5 viết đoạn mô tả | 1 | 0 | ~390 | ~750 |
| B9 viết chữ cho trang (2 lượt dựng) | 2 | 0 | ~3.420 | ~3.000 |
| B9 tìm ảnh (bước đầu) | 1 | 0 | ~330 | ~200 |
| B9 "mắt" xem từng phần (8 phần × 2 lượt, ảnh máy tính và điện thoại) | 16 | 32 | ~50.800 | ~5.600 |
| **Đo được ở lần chạy này** | **24** | **32** | **~56.900** | **~13.050** |
| Thêm khi AI chạy trơn tru (ước tính) | ~10 | ~26 | ~34.700 | ~5.150 |
| **Tổng một lần, khi AI chạy đủ** | **~34** | **~58** | **~91.600** | **~18.200** |

"Thêm khi AI chạy đủ" gồm: AI đọc thêm 5 câu trả lời ở B3; bot ảnh xem ảnh ứng viên (2 lần, khoảng 12 ảnh mỗi lần); một lần tinh chỉnh ở B11.

**Chi phí:** khoảng **0,015 USD** (đo được) đến **0,022 USD** (khi AI chạy đủ) mỗi lần, tức **khoảng 400 – 600₫**. Phần tốn nhiều nhất là "mắt" xem ảnh chụp từng phần, chiếm khoảng 75% token. Có thể tắt phần này bằng `CHROMASWARM_SECTION_EYE=0` để giảm còn khoảng một phần tư.

> Lần chạy thật hôm nay tốn **0 token**, vì key OpenRouter đang báo lỗi 402 (hết tiền). Muốn có chữ do AI viết và ảnh được AI chọn, cần nạp tiền hoặc đổi key trong `backend/.env`. Nên đổi key luôn, vì key cũ đã nằm trong file này lâu rồi.

---

## 3. Sản phẩm của lần chạy

Ảnh chụp toàn trang: [1440px](docs/bao-cao-creative/trang-chu-1440.jpg) · [1024px](docs/bao-cao-creative/trang-chu-1024.jpg) · [375px (điện thoại)](docs/bao-cao-creative/trang-chu-375.jpg)

![Trang chủ ở 1440px](docs/bao-cao-creative/trang-chu-1440.jpg)

**Trang dựng ra:**
- **8 phần:** thanh menu, phần đầu trang, bộ sưu tập 4 món, dải thông tin nhanh, 3 điểm khác biệt, hỏi đáp, dải kêu gọi đặt bánh, chân trang.
- **App Next.js 45 file**, kèm DESIGN.md, PLAN.md và PRODUCT.md.
- **Thông tin trang:** tiêu đề tab "Bếp Nhà Mây"; mô tả "Bánh nướng mỗi sáng, đặt trước để giữ phần…"; không tràn ngang ở cả 3 khổ.

**Điểm tốt:**
- Tên, màu nâu, giá 85.000₫ … đều đúng như người dùng nhập.
- Sourdough có ảnh bánh mì, Croissant có ảnh croissant, Bánh kem có ảnh tủ bánh kem.
- Mọi nút đều làm việc thật: đặt bánh, xem nhanh, giỏ hàng, nhận tin, Zalo, gọi, chỉ đường.
- Trên điện thoại có nút Zalo / Gọi nổi, menu gọn và có nút "Đặt bánh".

**Chưa tốt:**
- **Chữ là chữ mẫu theo ngành,** không phải do AI viết riêng cho tiệm: tiêu đề "Bánh nướng mỗi sáng…" là câu mẫu chung cho mọi tiệm bánh.
- **Ảnh là ảnh stock Unsplash,** không phải ảnh của tiệm. "Bánh mì hoa cúc" hiện ảnh tủ bánh ngọt nói chung, vì bộ ảnh mẫu không có bánh hoa cúc.
- **Dải thông tin nhanh và hỏi đáp là mẫu:** "Mỗi sáng", "Đặt trước", "Nội thành giao trong ngày" do người dùng không điền phần số liệu và hỏi đáp ở B4.

---

## 4. Lỗi còn lại (chưa sửa)

Các lỗi dưới đây tìm được khi đóng vai chủ tiệm nail nói chuyện với Studio, ngày 21/11. Buổi đó mới đi tới B3:

1. **Hỏi lại bị hiểu thành trả lời:** gõ "Claymorphism là gì?" thì Studio chọn luôn Claymorphism rồi sang câu tiếp, không giải thích gì.
2. **Không hiểu lời thường:** "nhẹ nhàng nữ tính", "cho khách thấy bảng giá ngay", "hồng pastel, nền sáng" đều bị báo "Mình chưa hiểu rõ". Nhờ "chọn giúp mình" cũng không được.
3. **Câu "Mình chưa hiểu rõ" hiện hai lần,** và còn bám vào câu hỏi mới.
4. **Hỏi lại điều đã biết:** người dùng đã nói "hồng pastel" ngay câu đầu mà B3 vẫn hỏi màu.
5. **B2 đưa tên trang tiếng Anh** ("Interactive Booking Flow", "Login / My Bookings"), và gợi ý trang đăng nhập cho một tiệm nail.
6. **B3 dùng thuật ngữ thiết kế,** không có hình minh hoạ: "bo góc 2px", "Liquid Glass", "Z-pattern".

Còn lại từ trước:
- **Góp ý ở B12:** khi không có AI, chỉ đổi được 5 lựa chọn thiết kế; chưa sửa được chữ hay ảnh, chưa có nút hoàn tác.
- **Studio:**
  - chưa có danh sách dự án;
  - chưa có nút đổi khổ ở khung xem trước;
  - khi mở lại, chữ đang gõ có thể rơi vào phiên cũ.
- **Đăng nhập / tài khoản thật cho khách** chưa có.

## 5. Cách đo lại

1. Chạy từ thư mục `backend`:
   - `.venv/bin/python ../docs/bao-cao-creative/scripts/report_run.py <thư-mục-tạm>`: chạy trọn B1 → B12 với các câu trả lời ở mục 2, ghi lại từng lần gọi AI mà không gửi đi.
   - `.venv/bin/python ../docs/bao-cao-creative/scripts/shoot.py <thư-mục-ảnh> http://localhost:3001/`: chụp toàn trang ở 3 khổ.
2. Kết quả lần đo này (thời gian từng bước, 24 lần gọi AI) nằm ở [docs/bao-cao-creative/report.json](docs/bao-cao-creative/report.json).
3. Khi key còn tiền, chạy thật qua Studio. OpenRouter trả về số token thật trong `usage` của từng lần gọi, và trang Activity của OpenRouter cho biết chi phí thật, dùng để đối chiếu với ước tính ở đây.
