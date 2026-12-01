# Creative knowledge và kiểm tra assets — nhánh Test

## Thay đổi dùng chung cần lưu ý khi tích hợp
Creative thêm `creative_direction` vào PipelineState (dict tương thích checkpoint cũ),
thêm dịch vụ B5, dùng quyết định đã kiểm tra hợp lệ trong planner/renderer B9,
copywriter và context đánh giá B11. B6 chạy async để chuẩn bị hướng thiết kế cho
trang tiếp theo đi trực tiếp từ B12. Clone bỏ qua toàn bộ hướng Creative.
Đây là ghi chú tích hợp cho các chủ phần Creative/Clone; chưa merge hoặc push.

## Cách knowledge được dùng
`knowledge-base/CREATIVE_DESIGN_WORKFLOW.md` ghi nguyên tắc về sản phẩm, thương hiệu,
luồng đọc, phân cấp, typography/màu/ảnh, tương tác, mobile và kiểm chứng.
`agents/knowledge.py` chọn trích đoạn có giới hạn từ tài liệu mới và ba tài liệu
cũ theo vai trò chat, đọc brief, Creative director, philosophy, copywriter, critic.
Các đoạn được đưa thực sự vào system prompt; không chỉ ghi đường dẫn tài liệu.

CreativeDirector ở B5 đề xuất luồng nội dung và hướng thiết kế dựa trên brief,
năm trụ cột, tài nguyên được mô tả và feedback. Mỗi section có purpose/reason.
Model chỉ được dùng catalogue renderer hỗ trợ, giữ đủ các section, giữ các điểm
mở đầu/kết thúc, và giữ thứ tự khi brief đã chỉ định. Biến thể hero phải tương
thích layout/material đã chọn. Dải nền nội dung và việc bỏ hiệu ứng thừa cũng
được áp dụng vào section thực tế. Không sinh CSS, font hoặc token tùy ý.

`DESIGN.md` và `PLAN.md` hiển thị đề xuất trước B7. `CREATIVE_DIRECTION.md` và
`creative-direction.json` lưu nguồn model/rules, input key và SHA-256 tài liệu.
Feedback hoặc knowledge thay đổi làm mất hiệu lực cache. Model lỗi/đầu ra không
hợp lệ dùng fallback có nhãn rõ. Đây là runtime conditioning, không fine-tuning.
Bộ sinh component vẫn là template/rule-based; không phải model codegen tự do.
Rubric thẩm mỹ được nạp knowledge và so với hướng đã duyệt; điểm vẫn không chặn
bàn giao theo cơ chế hiện có.

## Kết quả kiểm tra assets trước khi bổ sung upload

Bảng dưới ghi lại tình trạng lúc audit ban đầu. Chức năng đính kèm chung cho
Creative và Clone đã được bổ sung sau đó; xem [hướng dẫn hiện tại](06_ATTACHMENTS.md).

| Khả năng | Creative | Clone |
|---|---|---|
| Chat chữ | Có | Chủ yếu form; góp ý sau bàn giao |
| Nút đính kèm trong composer | Chưa có | Chưa có |
| Kéo/thả file hoặc paste ảnh trong composer | Chưa có | Chưa có |
| Upload ảnh thực sự | Chưa có; B4 chỉ nhập mô tả/tên file/link | Có ở form B4 `clone_content` khi được hỏi |
| Logo upload và dùng làm logo | Chưa có | Chưa có slot logo riêng trong form upload |
| Video upload và render | Chưa có | Chưa có |

`pipeline-console.tsx:Composer` chỉ có textarea và nút gửi. `Assets` trong
`question-card.tsx` gửi chuỗi `path_or_text` và `screenshot_path`; nhập logo.svg
hay reference.png không tải bytes lên server. `main.py` nhận WS answer/chat,
chưa có endpoint upload assets Creative. Ảnh Creative hiện đến từ stock picker;
logo mặc định là chữ. Vì vậy chưa thể dùng chatbox để cung cấp ảnh/logo/video
thật cho bản Creative. Cần xây upload, metadata vai trò asset, lưu file, nối
public assets vào renderer và preview trước khi tuyên bố hỗ trợ chức năng đó.

Clone `clone_content` nhận ảnh ở các slot, downscale phía Studio, gửi data URL,
kiểm tra và lưu trong uploads rồi copy vào app/public/images. Luồng này tách
riêng với Creative và không nhận video.

## Kiểm chứng đã thực hiện
- Bộ hồi quy backend: 335 test qua; 1 test E2E được chạy riêng.
- Test E2E dựng Next.js thật, headless Chromium, MCP, QA và chuyển sang trang kế: qua.
- Sau bổ sung context hướng thiết kế cho chat: 25 test chat/direction/WebSocket qua
  (có phần trùng với bộ hồi quy, không cộng hai số này).
- Phép thử OpenRouter được người dùng cho phép: `qwen/qwen3.8-flash` nhận brief
  mẫu nến thơm và trích đoạn bốn nguồn knowledge; kết quả `source=model`, tám
  section hợp lệ, dừng B7 và chưa duyệt/build. Có một lượt sửa đầu ra trong lần
  thử cuối. Không xem đây là bằng chứng giao diện đã đẹp hơn; cần user test.
- Artifact mẫu local: `workspaces/_creative-knowledge-check/knowledge-live-model/artifacts/`.
- Studio local được tải lại và kiểm tra kết nối backend. Chưa commit/push.
