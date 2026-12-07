# Resend: khôi phục nền và Rubik 3D — 2026-12-07

Baseline cũ được giữ riêng trong `RESEND_CLONE_BENCHMARK.md`. Lượt sửa này tập trung hero/3D,
không tự nâng kết quả baseline 8/11 thành chứng nhận clone toàn trang.

## Nguyên nhân

- Scene `static/cube.splinecode`, poster và video mobile **đã có trên đĩa**. Một tài nguyên mang query
  trong cùng thư mục khiến collector viết lại cả tiền tố `/static/` sang `/reference/assets/<host>/static/`.
  Runtime yêu cầu scene ở địa chỉ mới, trong khi nó được phục vụ tại `/static/cube.splinecode`.
- Nền sàn và tia sáng dùng Next Image. Runtime tự tạo URL `/_next/image?...`, nhưng bản lưu chỉ có
  từng response ảnh dưới tên file mang hash. Local thiếu bộ phân giải cho URL được tạo sau hydration.
- Bộ bắt scene chỉ nhận domain `spline.design`, bỏ sót scene tự host của Resend. Khi xuất scene qua
  Three.js, các render target hậu kỳ làm nó rơi về video, mất scene sống và logic gốc.

## Thay đổi

- Giữ nguyên địa chỉ thư mục public nếu các file trong đó vẫn được phục vụ tại địa chỉ gốc.
- Lưu cả preload `imagesrcset` và tài nguyên 3D được tải bằng fetch.
- Sinh route `/reference/assets/[...path]` chỉ tra manifest và đọc **file đã capture**, hỗ trợ ảnh tối ưu
  hóa với deployment ID/độ rộng khác. Route không gọi mạng hay proxy API website nguồn.
- Nhận `.splinecode` tự host; ưu tiên scene gốc nếu xác định duy nhất một scene/canvas hoặc có
  `spline-viewer` chỉ rõ URL. Lưu bytes scene cục bộ, giới hạn 30 MiB. Trường hợp nhiều canvas mơ hồ
  không tự gán cùng scene cho tất cả. Bộ dựng Spline dùng file local đã lưu.

Với source snapshot Resend, runtime và CSS gốc thực hiện render: vật liệu, ánh sáng, chuyển động Rubik,
fade/scale khi xuất hiện và IntersectionObserver dừng render ngoài viewport được giữ lại. Không xuất
thành một mesh Three.js được dựng bằng phỏng đoán. Đường dựng Three.js tổng quát vẫn có giới hạn với
hậu kỳ, shader theo thời gian và logic tương tác không nằm trong scene JSON.

## Kiểm chứng

Phiên riêng: `s-clone-resend-live-3d-20261207`. Preview: http://localhost:3003/.
Đã chạy lại collector trên URL nguồn rồi dựng snapshot mới, không gọi model hay sửa website nguồn.

- Bộ bắt scene thật trả `kind=spline`, file 516.349 bytes.
- SHA-256 scene nguồn và local: `48256252a5e4e35f96f6fe9098e2e2193fc0bebe237c3f7850bc15f13c944666`.
- Desktop 1440×900: canvas x=688, y=193, rộng 648, cao 550 CSS px; hai lớp nền tải thành công.
- Keyframe gốc `webgl-scale-in-fade`: opacity 0→1, scale 0,7→1, 1 giây, ease-in-out.
- Canvas có thay đổi pixel theo thời gian. Đếm draw call xác nhận dừng khi cuộn ra ngoài viewport và
  tiếp tục khi trở lại. Đây không phải chứng minh riêng cho tương tác chuột hay mọi trạng thái animation.
- Không tràn ngang tại 320/390/768/1024 px; desktop 1024 có canvas, dưới 1024 giữ nhánh media mobile.
- Mở mới ở 390×844: nguồn và clone đều có video 225×225 tại x=82,5/y=60, HTTP 206, thời gian video
  tăng. Khi chỉ resize từ desktop xuống mobile, cả nguồn lẫn clone giữ poster chưa phát video; ghi riêng
  hành vi này thay vì tính nhầm thành lỗi riêng của clone.
- Chạy clone với mọi request HTTPS bên ngoài bị chặn: scene, hai lớp nền và video mobile vẫn hoạt động.
- Regression: `test_source_snapshot.py` 12 passed; `test_scene3d.py` 10 passed.

Artifact và script đối chiếu nằm ở `workspaces/s-clone-resend-live-3d-20261207/evaluation/`.
Ảnh browser: `browser-restored-hero.png`. Báo cáo scene: `scene-capture.json`; media mobile:
`mobile-fresh-verification.json`; số đo nguồn/clone: `reference-verification.json`, `restored-verification.json`.

## Đối chiếu vật thể/animation bổ sung

Lượt cuối dùng cơ chế tổng quát trong `14_CLONE_VISUAL_MOTION.md`, không có nhánh điều kiện riêng cho Resend.
Đã sửa thêm việc giữ camera/DPR, quaternion slerp, bootstrap SSR, đúng bytes ảnh WebP trình duyệt nhận,
và route asset đọc lại manifest khi repair để tránh phục vụ bytes cũ trong dev process.

Kết quả chốt ở `evaluation/visual-motion-first-draw/VISUAL_MOTION.json`:

- Rubik, viewport **1440×900, DPR 1**: **136/136 checkpoint khớp pixel vùng vật thể**, 30 FPS từ 0
  đến 4.500 ms; lượt nguồn lặp lại cũng khớp. Sai số bbox lớn nhất 0 px.
- Mốc 4.000 ms: nguồn và clone cùng bbox **x=789, y=229, rộng 448, cao 479 CSS px**;
  silhouette IoU=1, SSIM=1, changed fraction=0. Đây là kích thước vật thể thấy được, không phải canvas 648×550.
- Có kiểm tra toàn bộ quá trình scale/fade xuất hiện trong cửa sổ này. Mốc thời gian tính từ component-ready,
  không tính từ navigation; không coi tốc độ tải mạng local giống tốc độ tải mạng website nguồn.
- Lượt QA ban đầu bơm RAF(0) trong lúc chờ font/ảnh làm nguồn và clone lệch số lần render hậu kỳ.
  Đã giữ first-draw khi chờ readiness và thêm regression cho trang render ngay trong bootstrap so với
  khởi tạo qua RAF, với ảnh tải nhanh/chậm khác nhau. Các báo cáo trước khi sửa clock vẫn được giữ,
  không ghi đè chúng thành pass.
- Đợt viewport thưa trước đó: 1920×1080 DPR 2 khớp tại 4 checkpoint; 1280×720 đạt dung sai nhưng vẫn
  còn pixel khác (kể cả sau rescore), nên **chưa đạt strict**. Chưa có dense acceptance cho mobile.
- Scene Three.js độc lập được export rồi dựng lại với camera aspect cố ý khác canvas: bbox lệch 0,
  IoU=1, SSIM=0,9988 ở 3 checkpoint; con trỏ hoạt động. Có sai khác vật liệu/raster nhỏ nên verdict
  strict vẫn `unverified`, không tính như clone chính xác tuyệt đối.
- Regression cuối: **70 passed**; E2E Three.js **1 passed** (xác nhận cả chất lượng dựng lại lẫn việc
  từ chối chứng nhận exact khi còn pixel khác). `git diff --check` qua.

Ảnh so sánh: `evaluation/visual-motion-first-draw/comparison-4000ms.png`.
Ảnh browser hiện tại: `evaluation/browser-visual-review.png`.
Preview vẫn chạy tại http://localhost:3003/. Code B11 mới được nạp ở lần khởi động backend tiếp theo;
backend 8100 hiện có không bật auto-reload và không bị dừng trong lượt sửa này.

## Phạm vi còn mở

Clone vẫn ghi React hydration mismatch #418: DOM snapshot và client có thể tạo lại một số phần, ảnh hưởng
khung hình tải ban đầu ngoài vùng scene đã kiểm chứng. Kết quả 136 checkpoint chỉ chứng minh vùng Rubik
trong viewport/cửa sổ/kịch bản đã đo, chưa chứng minh toàn vòng chuyển động hoặc toàn trang 100%.
Các route khác như `/signup` và lỗi ngoài hero trong baseline chưa được sửa hay chấm lại ở lượt này.
