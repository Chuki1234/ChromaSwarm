# Resend — kiểm thử Clone UI/UX

Phiên: `s-clone-resend-20261207`. URL nguồn: https://resend.com/.
Nhánh chạy baseline: `codex/master-reference-inspector`.

Mục tiêu: clone UI/UX trang chủ trên desktop/mobile, gồm kiểu chữ, bố cục, logo, ảnh, Rubik, animation,
menu, tabs, switches và liên kết. Không lấy việc thiếu backend/database/API nguồn làm điều kiện thất bại.
Lỗi tài nguyên frontend hoặc điều hướng làm mất trạng thái giao diện vẫn thuộc phạm vi kiểm tra.

## Cách chạy

- Phiên thật qua WebSocket/backend đang cấu hình model `qwen/qwen3.8-flash`; không dùng fake reader/build.
- Đọc URL, Master inspection, Motion, capture scene, sketch, kế hoạch và dựng source snapshot trong Next.js.
  Giữ nguyên lần dựng đầu, không vá source clone để làm đẹp kết quả.
- Đối chiếu Chromium 1440×900, DPR 1 và mobile 390×844; dùng cùng kịch bản cho nguồn/clone.
- Kiểm tra thêm browser in-app 1280×720 và lưu screenshot nguồn/clone.
- Không gửi email, đăng nhập, điền/gửi biểu mẫu hoặc tạo tài khoản. Chỉ mở trang đích CTA đăng ký.
- Sau khi backend cũ dừng, mở lại **app đã lưu** qua `/sessions/<id>/page`; không chạy lại model/pipeline.

## Workflow baseline

- Reader: **15 section**, 170 tài nguyên ban đầu; tổng 175 sau lượt thu tài nguyên từ link phụ.
- Master: báo cáo tạm ghi **922/974 component**, sau đó lỗi tổng hợp `KeyError: 'semantic'`.
  Checkpoint ghi `inspection.status=error`, không coi lượt này là hoàn tất.
- Có 48 component timeout `Locator.evaluate` ở mốc 30 giây, cùng 4 control chưa hover được.
  Hai input ẩn 1×1 px do Base UI tạo được tính nhầm vào control cần hover. Tình trạng này làm lượt đọc
  chậm và không đồng nghĩa hai switch hiển thị bị hỏng; các switch thật được test riêng bên dưới.
- Motion: 22 bước cuộn, 40 phần tử hover, 11 hiệu ứng; scene hero rơi về `kind=video` vì post-processing.
- Sketch: coverage 97,4%; chỉ là mức phủ lượt đọc, không chứng minh UX clone đúng.
- Dựng đủ 15 section. **Dừng B10** tại `wait_for_load_state('networkidle')`, timeout 30 giây.
- Tổng lượt workflow khoảng **38 phút 38 giây** theo log; riêng Master khoảng 28 phút 41 giây.
  Đây là thời gian của cấu hình/phiên cụ thể, không phải benchmark tốc độ ổn định cho mọi website.

## Kết quả kiểm thử độc lập

Nguồn **11/11**, clone **8/11** trong tập kiểm tra bên dưới. Đây là số phép thử được chọn,
**không phải phần trăm giống toàn website** hay chứng nhận clone 100%.

| Kiểm tra | Nguồn | Clone |
|---|---|---|
| Hero có canvas/animation Rubik | Đạt | Không có canvas/Rubik |
| Menu Features mở, có link Email API | Đạt | Đạt |
| SDK Python: selected đổi và code có `import resend` | Đạt | Đạt |
| Bàn phím ArrowRight từ Python đưa focus sang PHP | Đạt | Đạt |
| Tab reset-password.tsx thay nội dung code | Đạt | Đạt |
| Switch view/appearance đổi trạng thái | Đạt | Đạt; có screenshot kết quả |
| Dashboard Full visibility đổi tab và tải ảnh mới | Đạt | Tab đổi, ảnh lỗi |
| CTA giữ đường dẫn `/signup` | Đạt | Đạt về href |
| Mobile không tràn ngang 390 px | Đạt | Đạt |
| Menu mobile mở và hiển thị Pricing | Đạt | Đạt |
| Click Get started mở trang signup | HTTP 200, form đăng ký | HTTP 404, màn hình không tìm thấy |

Phép thử switch đo trạng thái cùng screenshot; chưa chứng minh mọi chi tiết editor giống hoàn toàn.
Phép thử animation so thay đổi pixel theo thời gian; không dùng chênh lệch pixel khi rê chuột làm bằng
chứng riêng về phản ứng pointer vì animation vẫn tiếp diễn.

### Bố cục và kiểu chữ

- H1 ở cả hai: Domaine, 96 px / line-height 96 px, weight 400, màu rgb(240,240,240), khung
  x=168, y=295, rộng 480, cao 204 CSS px tại viewport 1440×900.
- 14/16 heading so được có cùng các thuộc tính font/màu/vị trí/kích thước được kiểm tra.
- Chiều cao toàn trang: nguồn 13.385 px, clone 13.384 px. Chiều cao gần bằng không chứng minh đủ ảnh/UX.
- Mobile nguồn/clone đều không tràn ngang; clone vẫn mất Rubik nên hero có khoảng trống lớn.
- Nguồn có 73 ảnh, không có ảnh hỏng trong snapshot đo; clone có 72 ảnh, **12 ảnh hỏng** ở trạng thái
  mặc định sau khi load các section. Mất nền hero, ảnh editor/audience/analytics, logo và icon footer.

## Lỗi có bằng chứng

1. **Asset runtime chưa được phục vụ đúng.** `cube.splinecode`, ảnh fallback, video mp4 của các section
   và một số SVG/ảnh động trả 404. Manifest không đủ tài nguyên được runtime yêu cầu sau hydration,
   đổi tab và lazy-load. Hero hiện tại không có canvas, dù nguồn có Rubik sống.
2. **Đường dẫn ảnh tối ưu hóa bị viết lại sai.** Runtime sinh URL dạng
   `/reference/assets/<host>/_next/image?url=/reference/assets/<host>/static/...` trong khi app local
   không có endpoint tương ứng. Đổi tab dashboard cập nhật `aria-selected` nhưng ảnh mới không tải.
3. **Liên kết cùng origin sang các trang chưa dựng.** `/signup` mở 404; log cũng có 404 cho prefetch
   các route khác. Trong 83 response HTTP lỗi của lượt kiểm tra có cả prefetch, nên không coi tất cả
   là 83 tài nguyên nhìn thấy bị mất. Không giả định dữ liệu API/account nguồn phải được sao chép.
4. **Hydration mismatch.** Clone ghi minified React error #418; DOM/client state có thể bị tạo lại.
5. **Master tổng hợp media không chịu được component mất trước khi capture.** Nếu locator lỗi trước
   `capture_media`, trường `media.semantic` chưa được khởi tạo nhưng đoạn tổng hợp vẫn đọc bắt buộc.
   Baseline không được sửa và không tự nâng trạng thái report lên complete.
6. **Gate tích hợp phụ thuộc networkidle.** B10 dừng trước B11 dù nhiều tương tác UI hoạt động.
   Trang cần readiness theo DOM/asset/scene cụ thể cùng danh sách lỗi, không thể dùng networkidle
   như bằng chứng duy nhất rằng giao diện đã sẵn sàng.

Chưa có kết luận B11 hoặc điểm giống 100%. Ưu tiên tiếp theo: giải quyết asset/runtime và route trước,
rồi sửa độ bền báo cáo Master/readiness và chạy lại cùng tập kiểm tra để đo phần tiến bộ.

## Preview và artifact

Link ổn định: http://localhost:8100/sessions/s-clone-resend-20261207/page
(cần backend local chạy; viewer tự mở app đã lưu, cổng dev có thể thay đổi).

Thư mục local `workspaces/s-clone-resend-20261207/evaluation/`:

- `ux-results.json`: tổng hợp 11 kiểm tra nguồn/clone.
- `source-results.json`, `clone-results.json`: 10 kiểm tra ban đầu, geometry, font, image và lỗi HTTP.
- `navigation-results.json`: CTA nguồn 200 / clone 404, không điền/gửi form.
- `geometry-comparison.json`: đối chiếu từng heading.
- `progress.jsonl`, `last-state.json`: timeline/checkpoint baseline.
- `browser-comparison-hero.png`, `comparison-mobile.png`: ảnh đối chiếu trực tiếp.
- `source-*.png`, `clone-*.png`: ảnh menu, tabs, switches, signup và toàn trang.
- `run-workflow.py`, `evaluate-ui-ux.py`, `check-navigation.py`: các kịch bản kiểm thử.

Chạy lại riêng UI (không chạy lại model/pipeline), từ thư mục project sau khi mở preview:

```sh
PYTHONPATH=backend backend/.venv/bin/python workspaces/s-clone-resend-20261207/evaluation/evaluate-ui-ux.py --clone-only
PYTHONPATH=backend backend/.venv/bin/python workspaces/s-clone-resend-20261207/evaluation/check-navigation.py
```

`evaluate-ui-ux.py` dùng preview_url đã lưu trong `last-state.json`; cập nhật URL test nếu viewer đổi
cổng sau khi backend restart. Các artifact workspace được gitignore, báo cáo này là ghi chú trong repo.
