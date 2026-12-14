# Master dò trang gốc theo section

Mode Clone: sau Reader và trước kiểm tra hiệu ứng/sketch, B2 chạy `qa/reference_inspector.py`.
Master đi theo thứ tự section từ trên xuống. Các cursor con Khung, Màu, Chữ/Hình cùng tiếp cận từng
component đang render; panel trên trang hiển thị tên, tọa độ trang, kích thước CSS px, màu, font và padding.
Không bấm nút hoặc gửi form ở lượt này. Kiểm tra trạng thái/tương tác vẫn thuộc lượt motion và B11.

## Độ mượt và mục tiêu Motion Inspector

- Chỉ cuộn `nearest` khi phần tử chưa có vùng hiển thị đủ để đọc; không kéo mọi component vào giữa màn
  hình, không cuộn lại cho từng worker. Ba worker di chuyển song song trong một lần gọi overlay.
- Crop media được chụp khi Master đang ở component đó. Nhận diện theo batch sau lượt section, tránh
  một lượt cuộn riêng qua mọi ảnh trước khi đo chữ/nút.
- Cursor đi theo đường ngắn, có thời gian hữu hạn. Khi cuộn, khung annotation giữ DOM node và đổi
  transform nếu kích thước không đổi; panel thông tin cố định không bị dựng lại mỗi frame.
- Motion Inspector gắn vào DOM owner bằng `data-cs-motion`, cập nhật vị trí mỗi frame khi tab đang
  hiển thị và chỉ vào phần còn thấy được sau viewport/overflow clipping. Phần tử biến mất được đánh dấu
  unavailable/occluded thay vì đặt mũi tên ở mép màn hình. Worker đo hình học không chạy RAF thường trực.
- Mục tiêu gồm intro/loop, reveal, parallax, marquee, CSS preserve-3d, SVG SMIL, model-viewer/Spline frame,
  và canvas (kể cả open shadow DOM). Báo cáo motion giữ selector, section, loại effect và trạng thái lượt
  quan sát ở `targets`; selector chỉ có ý nghĩa trong document đã đọc, không dùng làm ID vĩnh viễn.
- Canvas được đo bằng vùng hiển thị hiện tại và ẩn overlay trong ảnh so sánh pixel. Hook context chạy
  trước navigation; không thử tạo WebGL context lên canvas chưa khởi tạo. WebGL chưa chứng minh scene 3D.

Lượt đo chuyển động vẫn lấy mẫu: tối đa 40 bước cuộn, 16 mẫu hover effect, 40 control, 24 canvas lớn
(quan sát chuyển động/chuột ở 6 canvas đầu), 24 intro và 24 loop. Canvas phải từ 150×150 CSS px. Các giới
hạn này thuộc motion pass, không phải cap danh sách component của Master. Source snapshot hiện có ngân
sách 1.000 tài nguyên, 50 MiB/tệp, 250 MiB tổng và tối đa 8 URL liên kết. Tài nguyên lỗi/thiếu vẫn cần
đọc manifest; chưa thể hứa clone 100% mọi website hay mọi trạng thái tương tác.

## Dữ liệu

- `qa/reference_probe.js`: heading, text trực tiếp, nút/link/input, card, container, img/ảnh nền, SVG/icon,
  video, iframe, canvas và open shadow DOM. Có quan hệ cha, vị trí trong section và trên trang, computed
  style. Không dùng ngưỡng 260 component để cắt danh sách.
- Ảnh: khung hiển thị, kích thước file tự nhiên, object-fit/object-position, nền/transform và crop thực tế.
  Khung hiển thị không đồng nghĩa với ranh giới vật thể nằm bên trong pixel ảnh.
- Hook `getContext` trước khi tải trang ghi nhận context 2D/WebGL/WebGPU mà chính trang yêu cầu; không
  tạo một context khác để đoán và không chuyển canvas 2D thành WebGL.
- Animation CSS được tạm dừng để marquee không làm kiểm tra chờ phần tử đứng yên. Thành phần nằm hoàn
  toàn ngoài vùng overflow/clipping được ghi riêng, không tính là đang hiển thị. `visit_mode=hover` có
  hover thực; `measurement` là đo và chỉ khung cho các phần tử trang trí không nhận chuột. Nút/link/input
  phải nhận hover thật mới được tính đã chạm. Motion được đọc trên trang riêng, không bị đóng băng.
- Vision dùng role `CHROMASWARM_LLM_MODEL_VISION`, theo nhóm tối đa 6 crop/lần. Nhận diện vật thể cụ thể,
  ngữ cảnh card, mô tả hình dạng và màu nhìn thấy. Màu vật thể là ước lượng thị giác, không phải CSS.
  Nhận diện giữ `source`, `status`, `confidence`; dưới 0.75 là chưa chắc chắn. Không có model hoặc lỗi
  provider: giữ alt/context dưới nhãn metadata, không giả là đã nhận diện.
- Cùng crop + context được cache trong lượt. Tất cả media còn lại đều được đưa qua các batch, không
  âm thầm bỏ media sau một số lượng cố định.
- Khi chạy lại trên cùng URL, nhận diện được tái dùng chỉ khi hash crop và context khớp dữ liệu cũ.

## 3D và thông tin bàn giao

Nhận diện “Rubik” và quan sát runtime WebGL là hai bằng chứng riêng. Một ảnh Rubik hoặc canvas 2D không
được coi là scene 3D. Canvas có runtime 3D + vision thấy 3D được đánh dấu là ứng viên Three.js, nhưng
`geometry_verified=false`: không suy ra chính xác mesh, camera hay mặt khuất. Ưu tiên scene/runtime nguồn
và đường capture Three.js/Spline/video hiện có (`clone/scene3d.py`); chưa sinh mô hình 3D tự động từ crop.

`MASTER_INSPECTION.md` và mục media trong `CLONE_BRIEF.md` cung cấp tên vật thể, mức tin cậy, khung và cách
tái sử dụng cho đội dựng. Luồng source snapshot vẫn giữ tài nguyên nguồn.

## Studio và lưu trữ

- Card **Master dò trang gốc** xuất hiện trong chat. Chọn section, tìm component/vật thể, xem crop và các
  thông số của component. Dùng shadcn Card, Button, Input, Label và NativeSelect.
- Trình xem riêng `/inspect/<session>` mở cùng báo cáo, có link từ card trong chat và không cần chạy lại
  toàn bộ workflow. Dữ liệu chi tiết chỉ tải một lần ở trình xem này.
- Kết quả đầy đủ: `workspaces/<session>/artifacts/inspection/inspection.json`, crop `media-m*.jpg`, ảnh cuối
  mỗi lượt section `section-*.jpg`. Markdown ở thư mục đó và `artifacts/MASTER_INSPECTION.md`.
- `GET /sessions/<session>/inspection/inspection.json` và các ảnh có tên được whitelist. Studio tải chi
  tiết theo yêu cầu; checkpoint chỉ giữ summary và mô tả media, không nhét toàn bộ DOM vào hội thoại.
- Clone verdict không được kết luận thành công/gần đạt nếu lượt Master đã chạy nhưng còn component chưa
  chạm hoặc bị lỗi. Phiên cũ chưa có lượt dò vẫn tương thích.

## Phạm vi

Tiêu chí người dùng: Clone tái hiện 100% UI/UX và giao diện cùng hành vi phía trình duyệt. Không lấy
backend, database hoặc API nguồn làm điều kiện phải có để đạt. Nếu thiếu dữ liệu/dịch vụ làm hỏng
một trạng thái giao diện, báo rõ trạng thái UX chưa tái hiện; không đánh đồng việc thiếu mã server với
việc clone UI thất bại.

“Đã chạm đủ” chỉ nói đến danh sách component đang render trong lượt, không chứng minh đã kiểm tra mọi
trạng thái menu/tab/dialog. Control ẩn được đếm riêng. Closed shadow DOM, nội dung iframe khác origin,
phần tử sinh thêm sau tương tác, và trang cuộn vô hạn cần lượt dò bổ sung. Wrapper DOM không có ý nghĩa
trình bày và path bên trong SVG không được gọi là component độc lập. Tên component là nhãn suy từ DOM và
vision; không khẳng định lấy được tên component React nguồn.

## Kiểm thử

`backend/tests/test_reference_inspector.py`: DOM thật trong Chromium, ảnh CV trong card, natural/rendered
size, typography, shadow DOM, nút ẩn, hơn 260 nút, cursor con, xác thực JSON vision, phân biệt canvas 2D
và 3D, tích hợp graph và chặn kết luận thành công khi lượt dò thiếu.

`test_swarm.py` và `test_motion_inspection.py`: bám phần tử chuyển động, overflow clipping, giữ node
annotation khi scroll, selector effect ổn định, nhiều canvas ở các vị trí cuộn khác nhau, loại context,
loại overlay khỏi ảnh đo, CSS 3D/SVG và canvas trong shadow DOM. Kiểm tra Master đo 20 nút trong cùng
viewport với 0 lần gọi scrollIntoView, vẫn kiểm kê/hover đủ.

## Kiểm tra FormCV ngày 07/12/2026

Lượt Chromium 1512×900, animation cursor bật (`speed=2`), không gọi model trả phí: Master đo/hover
337/337 component trong 62,6 giây; 6 lần yêu cầu scrollIntoView ngoài các bước điều hướng section.
Lượt trang mới giữ animation: 7 DOM effect owner được Motion Inspector tiếp cận, gồm marquee ở hero,
bento và testimonials. Đây là kiểm tra một URL/trạng thái/viewport, không phải cam kết FPS hoặc
clone đúng mọi trạng thái. Số component có thể thay đổi giữa các lượt do DOM/animation/trạng thái trang.
Kết quả local: `workspaces/s-master-smooth-review/verification.json`; ảnh `motion-target.png`.

Bộ kiểm thử liên quan mở rộng: 87 đạt, 2 thất bại do test_scene3d vẫn yêu cầu chặn sao chép theo
quyền sở hữu. Chạy lại riêng test_scene3d trên bản HEAD gốc cũng trả đúng 2 thất bại này (6 đạt);
không khôi phục cơ chế chặn cũ chỉ để đáp ứng test không còn phù hợp với luồng copy mặc định.
