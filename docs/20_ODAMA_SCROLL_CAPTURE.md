# Odama: đối chiếu animation cuộn bằng Playwright

Ngày 14/12/2026. Workspace: `workspaces/s-odama-scroll-audit-20261214/evaluation/`.

## Cách đo

Chromium headed riêng, viewport 1440×900, DPR 1, reduced-motion=no-preference. Chọn/kiểm tra
Full experience qua UI nguồn, không inject cookie, không pause RAF/CSS/Three.js, không fast-forward
screenshot. Dùng `mouse.wheel` theo bước nhỏ, giảm tốc qua hero; chụp với animation được giữ nguyên.

Lượt đầu phát hiện Odama nhân đôi wheel delta. Giữ lượt đó tại `source-raw/` (34 ảnh) rồi hiệu chuẩn
phép chụp theo scrollY thực. Các lượt cuối dùng cùng nhịp và25 mốc, gồm cả các section phía dưới,
từ đầu trang tới khoảng 11304px. Có thêm video toàn lượt và ảnh/cuộn ngược cho mỗi bản.

| Bản | URL | Ảnh mốc | Wheel gain | Chênh scrollY lớn nhất so với nguồn |
|---|---|---:|---:|---:|
| Nguồn | https://www.odama.io/ |25|2|—|
| Preview đang mở | http://localhost:3002/ |25|1|3,5px|
| Runtime chẩn đoán mới | http://localhost:3003/ |25|2|2px|

Metadata trước/sau xác nhận cùng document và Full experience trong từng lượt. Điều này không có
nghĩa canvas đã đúng hình học/timeline. Caption và `comparison.json` giữ tọa độ thực, không thay
bằng giá trị wheel yêu cầu. Cuộn ngược có ảnh riêng nhưng không được coi là cùng tọa độ để chấm pixel.

## Quan sát từ ảnh

- Khoảng720px: thiết bị xoay nghiêng.
- Khoảng1080px: thấy mặt sau.
- Khoảng1440–1800px: trở lại mặt trước và bắt đầu phóng vào màn hình.
- Khoảng2160px: màn hình thiết bị chiếm phần lớn viewport.
- Khoảng2520–2880px: chuyển sang nội dung showreel và đưa section About vào.

Đây là mốc quan sát từ ảnh, không phải các biên timeline chính xác suy ra bằng nội suy tùy ý.

Bản 3002 giữ nguyên tư thế thiết bị tại các mốc. Cả ba canvas mang nhãn Three.js đều không có
context đang vẽ; console có React412. Ở3240px canvas chính vẫn ở y=0. Đây là bản rendered-snapshot
đã giữ trạng thái pin/style từ DOM sống nhưng runtime không khởi động đầy đủ: ảnh fallback không
thể tự tạo các chuyển cảnh xoay/zoom.

Bản 3003 có WebGL2 draw call tăng và thể hiện được chuỗi xoay/mặt sau/zoom/thoát hero. Canvas chính
rời viewport ở khoảng3240px tương tự nguồn. Bản này dùng SSR bootstrap, public GLB/decoder và
runtime/scroll controller nguồn đã đóng gói, không phải mô hình Three.js mới suy đoán từ ảnh.

## Giới hạn của kết quả

- Ảnh theo scrollY và video thời gian thực chưa đồng bộ clock video, frame count, shader seed hoặc
  các phần ngẫu nhiên. Nội dung đang phát trên màn hình/sticker có thể khác; không chấm đó thành
  một con số “clone 100%”. Đếm draw call chỉ xác nhận renderer hoạt động.
- Nguồn không có pageerror; 3002 có React 412; 3003 không có pageerror trong lượt này.3003 vẫn có
  32 response 404, gồm backend GET/prefetch và file âm thanh chưa được bundle. Scene chạy không có
 nghĩa tất cả tương tác/âm thanh đã qua nghiệm thu.
- 3003 là preflight/runtime diagnostic từ lượt sửa 12/12, chưa phải một lượt production B1–B12 mới
  hoàn tất. Lượt đầu vẫn dừng B10; không sửa lịch sử/verdict thành đạt.

## Tái tạo bằng Three.js

Ưu tiên giữ scene/GLB, texture, shader và controller nguồn khi có. Nếu dựng lại, cần đo/khôi phục
camera, mesh transform, vật liệu, postprocessing và các mốc chuyển cảnh; nối tiến độ cuộn với chúng
bằng timeline (chẳng hạn GSAP ScrollTrigger pin/scrub và bộ cuộn Lenis). Với GLB có animation clip,
AnimationMixer.setTime có thể đặt đúng thời gian clip theo tiến độ. VideoTexture cần đồng bộ riêng.
CSS reveal/typography vẫn cần controller2D phù hợp, không tự xuất hiện chỉ vì có một model Three.js.

Nguồn kỹ thuật: [GSAP ScrollTrigger](https://gsap.com/docs/v3/Plugins/ScrollTrigger/),
[Three.js AnimationMixer](https://threejs.org/docs/pages/AnimationMixer.html).

## Xem và tái chạy

- Gallery: http://127.0.0.1:8767/ (slider25 mốc, ảnh gốc mở được ở độ phân giải đầy đủ, video từng bản).
- Ảnh: `scroll-keyframes.png`, `hero-comparison.png`, `sections-comparison.png`.
- Dữ liệu: `comparison.json`; từng bản có `report.json`, ảnh JPEG và video WebM.
- Công cụ: `capture_scroll.py` và `make_review.py`. Chạy từng bản tuần tự; các phép chụp bắt đầu sau
  readiness, video còn ghi cả phần tải/intro. Không dùng lượt này làm chứng nhận intro frame-perfect.

```sh
PYTHONPATH=backend backend/.venv/bin/python -u workspaces/s-odama-scroll-audit-20261214/evaluation/capture_scroll.py --only source
PYTHONPATH=backend backend/.venv/bin/python -u workspaces/s-odama-scroll-audit-20261214/evaluation/capture_scroll.py --only previews
backend/.venv/bin/python workspaces/s-odama-scroll-audit-20261214/evaluation/make_review.py
```
