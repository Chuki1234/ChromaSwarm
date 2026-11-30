# Clone: canvas và 3D

Clone đo mọi canvas lớn (≥150×150px) ở B2 rồi vẽ lại **đúng vị trí và kích thước đo được**, theo hai cách
tùy quyền sở hữu trang.

| Trang | Bản dựng vẽ gì | Mã nguồn |
|---|---|---|
| Của người khác | Khung có nhãn: viền nét đứt, nền nhạt theo màu chủ đạo đo được, nhãn "3D · 640×480", biểu tượng "Tự chuyển động" / "Theo chuột". Không dùng gì của hình gốc ngoài số đo | `developer/scene3d.py` |
| Của bạn (đã xác nhận ở B3) | Scene bắt được dựng lại như cũ: Three.js, Spline, hoặc video lặp | `clone/scene3d.py` + `developer/scene3d.py` |

## Đo (cả hai trường hợp)

- `clone/motion_check.probe_models` ghi mỗi canvas thành một `Model3D`:
  - `id` ổn định `<section>-3d-<n>`;
  - `x`, `y` tính theo section, `w`, `h`;
  - `behind`: dưới chữ hoặc phủ ≥80% section, tức là nền;
  - `fixed`, `decorative` (`aria-hidden`), `webgl`;
  - màu chủ đạo.
- 6 canvas đầu được quan sát chuyển động và phản ứng chuột; tối đa 24 canvas được đóng khung. Canvas trang trí
  (`aria-hidden`) cũng có khung: trước đây chúng bị bỏ khỏi danh sách component nên bản dựng để trống.
- CloneSpec có một mục `model` cho mỗi canvas: `replace` = khung có nhãn, `copy` = dựng lại scene (chỉ trang
  của bạn và đã bắt được). `graph.apply_spec` đưa chúng vào `Section.models`.
- Từ chối quyền sở hữu ở B3 thì xóa `CloneSource.scenes` **và dựng lại CloneSpec**. Trước đây spec giữ lựa chọn
  "chép" từ B2 cho cả ảnh.

## Vẽ (mọi loại section)

- `nextjs.render_section` gọi `scene3d.inject`, chèn các lớp vào thẻ gốc `data-swarm-section` của component đã
  dựng. Nhờ vậy section đo đạc và section template đều có, không template nào phải biết về 3D.
- Desktop (≥1200px): `left` / `width` theo % của 1440, `top` / `height` theo px. Lớp nền nằm sau nội dung
  (`z-index: -1`, `aria-hidden`); lớp thường nằm đúng chỗ (`role="img"` + mô tả).
- Màn hình nhỏ hơn: lớp nền phủ section, mờ 50%; lớp thường đi theo nội dung với tỉ lệ khung của nó.
- Bộ dựng đo đạc: canvas đã có lớp 3D chỉ giữ chỗ trong bố cục (`measured.SLOT`), không vẽ khung xám thứ hai.
  Khung xám của ảnh / video giờ ghi kích thước ("Ảnh · 640×480").

## Bắt scene trên trang của bạn (`clone/scene3d.py`)

Chạy trong lượt kiểm tra hiệu ứng B2 khi trang được đánh dấu là của bạn (`Deps.scene_capture` thay được trong
test). Chromium chạy với SwiftShader để có WebGL khi không có màn hình.

- **Three.js:**
  - Init script định nghĩa `window.__THREE_DEVTOOLS__`. Three.js tự báo mỗi `WebGLRenderer`, kể cả bản đã
    đóng gói; `render(scene, camera)` được bọc lại để biết scene / camera nào vẽ lên canvas nào.
  - Lưu `scene.json` (`scene.toJSON()`: đối tượng, hình học, vật liệu kể cả shader, texture dạng data URL,
    ánh sáng), `camera.json` và `renderer.json` (tone mapping, exposure, color space, màu nền tuyến tính, bóng).
  - Lưu `motion.json`: vị trí / xoay / tỉ lệ của mọi đối tượng có thay đổi, lấy mẫu mỗi 100ms trong 4 giây,
    cùng hệ số chuột khớp tuyến tính từ 5 vị trí chuột.
- **Spline:** URL `.splinecode` (chỉ `https://…spline.design`), dựng lại bằng `@splinetool/react-spline`.
- **Video:** mọi loại còn lại, quay bằng `captureStream` + `MediaRecorder` 6 giây ra `loop.webm`.
  Gồm WebGL tự viết, canvas 2D, scene vẽ vào render target mỗi khung hình (hậu kỳ như bloom; vẽ một lần lúc
  tải như environment map thì không tính), scene JSON quá 30MB, và lỗi khi xuất.

`build/runtime._scenes` chép file vào `public/3d/<id>/`, ghi `components/ThreeScene.tsx` / `SplineScene.tsx`,
và chỉ khi cần mới thêm `three` + `@types/three` (0.180.0) hoặc Spline (react-spline 4.2.0, runtime 2.0.184)
vào `package.json`, rồi `npm install`. `ThreeScene` nạp scene bằng `ObjectLoader`, phát lại keyframe thành vòng
lặp, áp hệ số chuột (có làm mượt), dừng ở khung đầu khi `prefers-reduced-motion`, và dọn tài nguyên khi tháo.

## Đã kiểm tra

- `tests/test_scene3d.py` (offline):
  - khung đúng vị trí, kích thước, lớp nền nằm sau;
  - chèn vào thẻ gốc;
  - chỉ cài thư viện khi cần;
  - khớp hệ số chuột;
  - trang người khác không bị bắt scene; trang của bạn dựng lại scene; từ chối ở B3 thì về khung;
  - canvas WebGL tự viết quay ra WebM thật trong Chromium.
- `tests/test_scene3d_e2e.py` (`CHROMASWARM_E2E=1`, cần mạng): trang Three.js tự viết → bắt → dựng lại trong
  Next.js. Ảnh chụp canvas lệch <3% điểm ảnh so với trang gốc, và cube trong bản dựng nghiêng theo chuột.
- Ví dụ chính thức của Three.js (MIT), chạy ngày 2026-11-30:
  - `webgl_geometry_cube` → scene Three.js (texture 200KB, 1 track xoay);
  - `webgl_postprocessing_unreal_bloom` → video (có hậu kỳ);
  - `webgl_animation_keyframes` → video (scene JSON 68.6MB, vượt trần 30MB).

## Giới hạn và việc tiếp theo

- Không mang sang được: hậu kỳ, logic chạy mỗi khung hình (vật lý, uniform shader theo thời gian), chuyển động
  theo cuộn trang, scene sinh ngẫu nhiên. Keyframe phát lại đúng 4 giây đã quan sát, nên chuyển động quay liên
  tục bị "nhảy" ở điểm nối vòng lặp.
- Scene dựng từ file glTF bị phình khi chuyển sang JSON. Hướng tiếp theo: dùng lại chính file `.glb` / `.gltf`
  gốc (bắt từ network) và `AnimationClip` gốc thay vì lấy mẫu.
- CLONE_RESULT chưa ghi riêng từng 3D. CLONE_BRIEF có (mục 8, nhóm "3D / canvas" của CloneSpec).
