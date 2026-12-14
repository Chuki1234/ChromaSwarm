# Clone 3D benchmark — Ferrari 458 Italia

Ngày kiểm tra: 07/12/2026. Nhánh: `codex/master-reference-inspector`.
Phiên chạy thật: `s-clone-ferrari-3d-20261207`.

## Đề bài và tiêu chí

Trang mẫu: https://threejs.org/examples/webgl_materials_car.html — demo chính thức của Three.js,
xe Ferrari 458 Italia với ba bộ chọn màu Body / Details / Glass, OrbitControls và bánh xe chuyển động.
Đã mở nguồn trên browser và xác nhận xe thực sự render/tương tác trước khi chạy Clone.

Mục tiêu là clone 100% UI/UX phía trình duyệt: mô hình, vật liệu/ánh sáng, vị trí/kích thước, chữ,
control đổi màu, kéo xoay, zoom, animation và responsive. Backend, database và API nguồn không phải
điều kiện đạt và không bị trừ điểm trong đánh giá này.

## Phương pháp

- Chạy qua WebSocket thật của backend local, với model và các dịch vụ đang cấu hình. Đi qua Reader,
  Master reference inspection, Motion Inspector, capture scene, sketch, kế hoạch và dựng app Next.js.
  Phê duyệt bộ kế hoạch trong phiên kiểm thử, không sửa thủ công bản clone trước khi đo.
- Lưu trạng thái và notice theo từng bước trong `evaluation/progress.jsonl` và `last-state.json`.
- Kiểm tra độc lập bằng Chromium: viewport 1280×720, DPR 1; mobile 390×844. Hook Three.js trước
  navigation để kiểm tra renderer, scene, material và camera; các thao tác đổi màu kích hoạt input/change
  trên control thật, kéo chuột thật và wheel thật.
- Xác minh thêm bằng browser in-app: chọn cùng màu `#2255ff` trên nguồn và clone, chụp ảnh hai bên.
- Không lấy FPS của Chromium headless so trực tiếp với browser in-app vì môi trường GPU khác nhau.
  Không quy đổi mức phủ DOM hoặc điểm hình học thành phần trăm đạt toàn bộ UI/UX.

## Kết quả baseline — chưa đạt

Pipeline dừng ở **B10** với lỗi 404 tài nguyên; đã có preview `http://localhost:3001`.
Master đọc **11/11 component**, sketch báo coverage **100%**. Hai con số này chỉ nói về lượt đọc,
không chứng minh bản dựng giữ được tương tác.

| Tiêu chí | Trang gốc | Chroma Clone |
|---|---|---|
| Live 3D renderer và model | Có, scene/triangles được xác nhận | Không khởi tạo được scene |
| Body / Details / Glass | Material đổi đúng giá trị | Input đổi nhưng ảnh xe không đổi |
| Kéo xoay | Camera đổi vị trí | Vùng xe không đổi pixel |
| Wheel zoom | Khoảng cách camera đổi | Cuộn document 0→180 px, không zoom scene |
| Animation | Góc bánh xe đổi theo thời gian | Vùng xe đứng yên sau 1 giây |
| Responsive 390×844 | Canvas 390×844, không tràn | Canvas vẫn 1440×900; scrollWidth 1440 |
| Hình ảnh/chữ/control | Một bộ UI, xe sống | Có ảnh xe dự phòng; chữ/control bị bóng/lặp |

Nguồn đạt 8 kiểm tra tự động: live 3D, ba material, orbit, zoom, animation, responsive. Bản clone
không qua điều kiện live 3D; kiểm tra ảnh và thao tác độc lập xác nhận các thất bại UX bên trên.
Không đưa ra một điểm “độ giống tổng thể” tùy ý cho kết quả này.

## Nguyên nhân có bằng chứng

1. **Base URL/import map sai khi đổi đường dẫn trang.** Trang nguồn nằm dưới `/examples/`, bản clone
   phục vụ ở `/`. Import map còn `"three/addons/": "./jsm/"`, nên browser yêu cầu `/jsm/...`, trong
   khi file đã lưu ở `/examples/jsm/...`. Có 5 response 404: Stats, OrbitControls, GLTFLoader,
   DRACOLoader và HDRLoader. Module không khởi tạo được; control không có logic cập nhật scene.
2. **Thu tài nguyên thiếu asset tải qua JavaScript.** `clone/source.py` lấy resource entries với bộ lọc
   initiatorType không gồm fetch/xmlhttprequest. Manifest 11 tệp không có `ferrari.glb`, HDR environment
   và bộ decoder cần thiết. Đây là tài nguyên frontend, nằm trong phạm vi phải clone.
3. **Fallback ảnh canvas chứa cả UI đè lên canvas.** Locator screenshot chụp cả phần giao nhau của UI
   DOM trong khung canvas. Ảnh đó được đặt làm background cho canvas đã render, khiến chữ/control
   lặp lên bộ UI DOM còn lại. Kích thước inline 1440×900 được giữ khi resize, gây tràn mobile.
4. **Nhánh xuất scene riêng rơi về video.** Scene JSON khoảng 62,9 MB vượt `MAX_SCENE_BYTES=30 MiB`;
   metadata ghi `kind=video`. Video không thay thế được đổi vật liệu/orbit/zoom. Nhánh source snapshot
   vẫn là đường dựng chính trong phiên này; không khẳng định video là nguyên nhân của lỗi module 404.
5. **URL trong mã ví dụ bị thu nhầm.** Manifest còn hai lỗi DNS `my-cnd-server.com`, xuất phát từ
   chuỗi ví dụ trong thư viện, không phải tài nguyên thật trang đang tải. Hai canvas FPS ẩn cũng làm
   bước screenshot chờ timeout gần 30 giây mỗi canvas.

## Thứ tự xử lý tiếp theo

1. Chuẩn hóa mọi URL tương đối/import map theo base của trang nguồn trước khi phục vụ local.
2. Thu đúng asset frontend từ response/URL thực tế, gồm GLB/HDR/decoder; phân loại API data riêng.
3. Tách DOM canvas do runtime sinh ra khỏi fallback; fallback không được coi là live scene.
4. Thêm gate UX 3D: phải có scene render, control đổi material, camera orbit/zoom và resize đúng.
5. Bỏ canvas ẩn khỏi bước chụp, tránh regex thu URL ví dụ như tài nguyên đã dùng.

Chưa thay đổi production để làm đẹp kết quả của benchmark. Bản preview và artifact baseline được giữ
để đối chiếu sau các bản sửa.

## Artifact và chạy lại

Tất cả bằng chứng ở `workspaces/s-clone-ferrari-3d-20261207/` (workspace local được gitignore):

- `evaluation/browser-comparison-blue.png`: nguồn đã xanh, clone vẫn đỏ dù cùng chọn xanh.
- `evaluation/source-results.json`, `ux-results.json`, `clone-visual-diagnostic.json`: kết quả đo.
- `evaluation/source-mobile.png`, `clone-mobile.png`: so responsive.
- `artifacts/source/SOURCE_MANIFEST.json`: tệp đã lưu và lỗi thu tài nguyên.
- `artifacts/inspection/inspection.json`: component và số đo Master.
- `evaluation/run-workflow.py`, `evaluate-ui-ux.py`, `diagnose-clone.py`: kịch bản chạy lại.

Khi backend và preview của phiên đang chạy, từ thư mục project:

```sh
PYTHONPATH=backend backend/.venv/bin/python workspaces/s-clone-ferrari-3d-20261207/evaluation/evaluate-ui-ux.py
PYTHONPATH=backend backend/.venv/bin/python workspaces/s-clone-ferrari-3d-20261207/evaluation/diagnose-clone.py
```

Muốn chạy workflow mới, đổi `SID` trong `run-workflow.py` sang session mới trước khi chạy; giữ nguyên
session baseline để không ghi đè bằng chứng. Preview có thể đổi cổng sau khi backend khởi động lại.
