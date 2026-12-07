# Clone: đo vật thể và kiểm chứng chuyển động

Mục tiêu là UI/UX phía trình duyệt. Không thu thập backend, database hay dữ liệu API của website nguồn.
Khung DOM/canvas bằng nhau không chứng minh vật thể bên trong có đúng kích thước hoặc chuyển động.

## Luồng đã tích hợp

1. Reader gắn bộ bắt response **trước khi mở URL**, giữ đúng bytes ảnh/font/script/media/scene mà
   trình duyệt thực sự nhận. Ảnh được thương lượng bằng `Accept` có thể khác bytes khi tải lại bằng HTTP.
   glTF, Three JSON và Lottie có thể được giữ như asset; JSON API tùy ý không được đưa vào snapshot.
2. Khi an toàn với trang SSR có scene hydrate, lưu HTML bootstrap thay vì canvas đã chạy xong rồi
   khởi động JS lần hai. Chỉ chọn bootstrap nếu tiêu đề chính và các script đã capture phù hợp;
   không áp dụng máy móc cho SPA có HTML rỗng.
3. Giữ scene Spline gốc khi xác định được quan hệ scene/canvas. Đường dựng Three.js giữ camera
   frustum/aspect/zoom, DPR renderer và nội suy quaternion bằng slerp chuẩn hóa. Không đổi camera để
   tự lấp đầy wrapper vì thao tác đó làm vật thể phóng to/thu nhỏ.
4. B11 gọi `LocalBuildRuntime.visual_motion` trước verdict. Motion Inspector cung cấp selector,
   section và các control có thay đổi khi hover; audit cũng tìm canvas, video, SVG, player, iframe,
   GIF và phần tử có Web Animations. Target mất/mơ hồ hoặc vượt budget được ghi chưa kiểm chứng.
5. Chạy nguồn, clone và một lượt nguồn lặp lại trong context ẩn danh riêng. Không chèn đồng hồ đo,
   đóng băng animation hay ẩn component trên preview của người dùng.
   Phần tính CV chạy ở worker thread, không chặn event loop phục vụ Studio/WebSocket.

## Phương pháp Computer Vision

- Cùng viewport, DPR, scroll và tọa độ con trỏ lấy từ **nguồn**; không tự căn lại con trỏ vào bản clone.
- Mặc định 136 checkpoint trong 4,5 giây, 30 FPS; desktop 1440×900 và mobile 390×844.
- Đồng bộ RAF/performance, timer JS, CSS/Web Animations và video theo mốc component-ready.
  Thời gian chờ mạng được ghi riêng; đây không phải phép đo hiệu năng tải trang thực tế.
  Khi canvas đã vẽ frame đầu, giữ frame đó trong lúc chờ font/ảnh/layout; không bơm RAF thừa vì
  thời gian tải nhanh/chậm có thể làm hậu kỳ theo số frame lệch pha giữa hai bên.
- Tại mỗi checkpoint chụp composite và nền khi chỉ target bị ẩn; trừ nền để lấy silhouette thực.
  Với canvas có clear-color đục, loại màu nền đồng nhất nối với biên để tránh đo nhầm cả canvas.
- Đo bounding box theo tọa độ màn hình, IoU silhouette, SSIM vùng vật thể và pixel hiển thị.
  Không dịch ảnh, co giãn hay căn chỉnh ảnh trước khi chấm.
- Sai số ≤1 CSS px, IoU ≥0,99, SSIM ≥0,995 là mức dung sai. **Chưa phải chính xác tuyệt đối.**
  `passed` chỉ khi pixel trong vùng vật thể và mép vùng đó khớp ở mọi checkpoint đã đo, đồng thời
  lượt nguồn lặp lại cũng khớp. Reference không lặp lại được → `unverified`.
- Mất target, chuỗi toàn ảnh trống, thiếu frame và khác độ phân giải không được tính thành công.

## Báo cáo và nghiệm thu

`artifacts/visual-motion/VISUAL_MOTION.json` lưu số đo mỗi frame, metadata DOM/buffer, lỗi browser,
repeatability và những target chưa kiểm chứng. `VISUAL_MOTION.md` tóm tắt kết quả. Các thư mục
`reference`, `built`, `reference-repeat` giữ keyframe/nền và `capture.json`; ảnh diff tô vùng hình học lệch.
Giữ tối đa một số frame lỗi đại diện cùng keyframe để tránh xuất hàng trăm ảnh lớn khi thất bại;
chỉ số của tất cả frame vẫn nằm trong JSON.

Master QA chặn verdict thành công nếu visual audit thất bại, chưa kiểm chứng, chỉ nằm trong dung sai
hoặc thiếu bằng chứng pixel chính xác. Điểm DESIGN.md hay khung canvas đúng không thể bỏ qua cổng này.
Audit trả bằng chứng để sửa rồi chạy lại; chưa có bộ tối ưu tự động dựng đúng mọi shader/scene bất kỳ.

## Chạy lại độc lập

Từ thư mục project, với preview đang chạy:

```sh
PYTHONPATH=backend backend/.venv/bin/python -m chromaswarm.clone.visual_audit \
  --reference https://resend.com/ --built http://localhost:3003/ \
  --selector canvas --viewport 1440x900 --fps 30 --duration-ms 4500 \
  --out workspaces/s-clone-resend-live-3d-20261207/evaluation/recheck
```

Bỏ `--selector` để tự tìm target, thêm `--viewport` để đo nhiều kích thước, `--hover` cho kịch bản hover.
Luôn chạy lại nguồn để kiểm tra repeatability. Lệnh không gọi model trả phí.

## Giới hạn được báo rõ

Mặc định tối đa 24 target mỗi viewport; phần vượt budget không bị bỏ qua khi kết luận. Video/GIF,
worker, shader dùng đồng hồ riêng, random hoặc tương tác đặc biệt có thể không điều khiển được và
phải báo chưa kiểm chứng. Một scene quan sát trong 4,5 giây không chứng minh toàn bộ vòng chuyển động,
mọi thao tác hay mọi breakpoint. Responsive Three.js cần số đo camera riêng nếu nguồn đổi framing.
Tài nguyên vẫn có giới hạn 50 MiB/file, 250 MiB tổng, 1.000 file; scene Spline 30 MiB.
Không cam kết clone 100% một website bất kỳ chỉ từ một URL và một ảnh chụp.
