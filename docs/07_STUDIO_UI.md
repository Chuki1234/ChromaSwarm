# Studio UI: chuyển dần sang shadcn/ui

## Cài đặt

Studio đã có Next.js 16, React 19 và Tailwind 4. Tích hợp vào project hiện có theo
[hướng dẫn Next.js](https://ui.shadcn.com/docs/installation/next), không scaffold app mới.

Mã nguồn được tải từ registry chính thức bằng CLI `shadcn@4.23.1`:

```sh
cd studio
npx shadcn@4.23.1 add button input textarea native-select progress card tabs checkbox label dropdown-menu --yes
```

- Cấu hình: `studio/components.json`, style `new-york`, Radix UI, icon Lucide.
- Component nằm trong `studio/src/components/ui/`, project sở hữu và chỉnh được mã nguồn.
- Dependencies runtime và phiên bản giải quyết cụ thể nằm trong `package-lock.json`.
- Dùng `cn` từ `@/lib/utils` (`clsx` + `tailwind-merge`) cho tất cả component.
  Kiểm tra import sau khi tải thêm component bằng CLI; không dùng package `cn` riêng.
- Giấy phép MIT của shadcn được giữ trong `studio/src/components/ui/LICENSE.md`.

## Đã chuyển trong đợt này

| Component | Vị trí sử dụng |
|---|---|
| Button | Đính kèm/xóa file, gửi chat, gợi ý, form Creative/Clone, duyệt/tinh chỉnh, lịch sử, tiến trình, mở chi tiết QA |
| Input, Textarea, Label | Chat composer và các form của workflow |
| NativeSelect, NativeSelectOption | Chọn vai trò ảnh trên trang / logo thương hiệu |
| Checkbox | Xác nhận trang Clone thuộc sở hữu và chọn section cần dựng |
| Tabs | DESIGN.md / PRODUCT.md / PLAN.md tại bước duyệt, có điều hướng bằng bàn phím và liên kết tabpanel |
| Progress | Tiến độ 12 bước và tiến độ kiểm tra section, cung cấp giá trị cho accessibility |
| Card | Bàn giao và báo cáo Master QA |
| DropdownMenu | Menu dấu cộng của chatbox: ảnh/logo, video, tài liệu |

Menu vai trò ảnh dùng [Native Select](https://ui.shadcn.com/docs/components/radix/native-select):
`appearance-none`, padding trái 12px, padding phải 40px; icon riêng 16px cách mép
phải 12px. Dùng cơ chế chọn native trên desktop/mobile, lưu vai trò nháp qua reload.

## Quy ước đồng bộ

- Dùng component từ `@/components/ui/*` khi thêm nút, field, menu, tab hoặc progress.
- Màu shadcn ánh xạ sang token Chroma trong `globals.css`: nền ấm, chữ trung tính,
  hành động xanh emerald. `bg-accent` của Chroma là màu thương hiệu; variant
  outline/ghost dùng `bg-accent-soft` cho nền hover.
- Button mặc định cao tối thiểu 44px, icon 44px, action lớn 48px. Variant `choice`
  dùng cho thẻ lựa chọn nhiều dòng; không ép nội dung thành một hàng.
- Các tùy chỉnh hình thức chung đặt trong `ui/` và token, tránh chép lại chuỗi CSS
  field/action trên từng form. `className` tại nơi dùng chỉ điều chỉnh bố cục/ngữ cảnh.
- Component nghiệp vụ tiếp tục ghép từ các primitive này; pipeline/API/luồng lưu file
  không phụ thuộc thư viện giao diện.

Chuyển dần phần còn lại khi sửa tương ứng: bộ chuyển Creative/Clone dạng segmented,
drawer lịch sử/tiến trình, các khối hội thoại và preview riêng của Chroma.
File input ẩn để mở bộ chọn file vẫn dùng native `<input type="file">`.
Scope hiện tại là giao diện Studio; template website do model tạo có design system riêng.

## Chatbox theo tham chiếu ChatGPT của người dùng

Quy ước lâu dài được lưu ở `studio/AGENTS.md`: phối hợp skill Frontend phù hợp
và shadcn khi tạo/thiết kế lại component, áp dụng đồng đều cho Creative và Clone.
Lượt này dùng `frontend-ui-engineering` cho UI sản phẩm và `awesome-design-md`
cho phương pháp tham chiếu. Hai screenshot ChatGPT do người dùng gửi là nguồn
chính cho cấu trúc chatbox; giữ màu sáng, xanh emerald và font của Chroma.

- `ChatComposer`: khung chung, thẻ file phía trên, textarea tự giãn, thanh công cụ
  dưới cùng với dấu cộng bên trái và nút gửi tròn bên phải. Dùng ở màn hình đầu
  Creative, form URL Clone và chat đang diễn ra; không tách hai thiết kế theo mode.
- `chat-attachments.tsx`: menu dùng Radix/shadcn DropdownMenu (điều hướng bằng phím,
  Escape và trả focus), ba nhóm mở file chooser với bộ lọc phù hợp. Menu tự tránh
  mép viewport; không thêm action chưa có chức năng như tạo ảnh/ghi âm.
- Thẻ file theo hàng cuộn ngang, có thumbnail, trạng thái nháp/đã gửi và vai trò
  ảnh/logo. Nút × ở góc phải hiện khi hover/focus, luôn hiện trên cảm ứng.
- Giữ kéo thả, paste file, gửi bằng Enter, xuống dòng bằng Shift+Enter và hỗ trợ IME.
  Clone vẫn cần URL để gửi, có keyboard URL trên mobile; giữ lựa chọn sở hữu và
  bản xem trước link. Không tạo nested form.
- Tách hook lưu file khỏi phần trình bày; IndexedDB, commit Supabase, retry và xóa
  vẫn dùng cơ chế cũ. Thông báo lỗi/thành công nằm sát chatbox.
- Nhịp spacing 4/8/12/16px; khung 28px, menu/thẻ 16px, icon button 44px; Lucide một
  họ icon. Menu tôn trọng reduced motion. Có kiểm tra ở 320/768/1024/1440px.

## Kiểm tra

- TypeScript, ESLint và production build.
- Hai E2E Chromium + Studio + FastAPI với kho test trong RAM: file nháp/reload/retry,
  gửi/xóa file ở cả hai mode, hover/focus/touch nút xóa, menu vai trò và padding icon,
  checkbox Clone, tab tài liệu bằng bàn phím và giá trị thanh tiến trình.
- Kiểm tra không tràn ngang ở 375px. Không gọi model hoặc ghi vào Supabase thật trong E2E.
- Luồng mới còn kiểm tra menu bằng Enter/ArrowDown/Escape, focus trở về dấu cộng,
  mở native chooser cho ảnh/tài liệu/video, menu trên cảm ứng và ảnh chụp ở cả hai mode.
