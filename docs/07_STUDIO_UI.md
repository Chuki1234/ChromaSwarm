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
- Studio chỉ có giao diện sáng. `globals.css` gắn biến thể `dark:` của shadcn vào lớp
  `.dark` (không bao giờ bật), nên hệ điều hành ở chế độ tối không làm field, select,
  nút outline bị xám nữa.
- `Button` có sẵn `shrink-0` và `whitespace-nowrap`. Nút chứa nhãn cần rút gọn
  (`truncate`) phải thêm `shrink` (VD nút tiến trình trên header). Nút dạng cột chứa
  nhiều dòng chữ dùng `items-stretch`, không dùng `items-start`.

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

- `ChatComposer`: khung chung, dạng **một hàng** theo ảnh tham chiếu thứ hai của người
  dùng: dấu cộng, (pill tìm kiếm), ô nhập, nút gửi tròn. Cao 62px (nút 44px + padding
  8px), bo 32px. Khi chữ cần dòng thứ hai (tràn hoặc Shift+Enter), khung mở thành hai
  hàng: ô nhập ở trên, công cụ ở dưới (`data-expanded`). Khung giữ hai hàng đến khi xóa
  hết chữ để không giật ở điểm xuống dòng. Ô nhập tự giãn tối đa 200px. Thẻ file nằm
  trên cùng, trong cùng khung. Bố cục là grid 4 cột `auto auto 1fr auto`. Dùng ở màn
  hình đầu Creative, form URL Clone và chat đang diễn ra; không tách hai thiết kế theo
  mode. Placeholder dài bị cắt trên một dòng (Chrome không hiện "…" cho placeholder của
  textarea).
- `chat-attachments.tsx` › `ComposerMenu`: dấu cộng "Thêm file và công cụ" mở menu
  Radix/shadcn DropdownMenu giống ChatGPT: ba mục file (ảnh/logo, video, tài liệu),
  mỗi mục mở file chooser với bộ lọc riêng; một đường kẻ; rồi công cụ
  **Tìm kiếm trên mạng** (`DropdownMenuCheckboxItem`, dấu ✓ bên phải, thêm tùy chọn
  `indicator="end"` trong `ui/dropdown-menu.tsx`). Mỗi mục cao 44px, chỉ icon + nhãn;
  giới hạn file ghi ở cuối menu. Điều hướng bằng phím, Escape trả focus về dấu cộng,
  menu tự tránh mép viewport. Không thêm công cụ chưa có chức năng (tạo ảnh, ghi âm…).
- Tìm kiếm trên mạng chỉ có ở chat Creative (màn hình đầu và hội thoại); Clone không có
  vì nói chuyện qua form link và góp ý tinh chỉnh. Khi bật: pill "🌐 Tìm kiếm ×" cạnh dấu
  cộng (bấm để tắt), placeholder đổi thành "Tìm kiếm trên mạng…". Chế độ giữ nguyên đến
  khi người dùng tắt, giống ChatGPT. Tin nhắn gửi kèm `web: true`. Bong bóng của người
  dùng có nhãn "Tìm kiếm trên mạng"; câu trả lời có hàng nguồn (tên miền, tiêu đề khi
  hover, mở tab mới). Trong lúc chờ, khối hoạt động ghi "Đang tìm kiếm trên mạng…".
  Backend không hỗ trợ thì mục bị mờ, kèm lý do.
- Backend (`agents/web_search.py`): công cụ `openrouter:web_search` với
  `tool_choice: "required"`. Nếu để model tự quyết, model nhỏ trả lời theo trí nhớ và
  sai; plugin `web` cũ đã ngừng trả kết quả. Câu trả lời tối đa 180 từ, tóm tắt bằng lời
  của Chroma, tối đa 5 nguồn http(s). Không bao giờ resume graph: câu hỏi đang chờ,
  cổng duyệt B7 và kế hoạch giữ nguyên. Khoảng $0.007 mỗi lần tìm cộng token, chỉ chạy
  khi người dùng bật. `CHROMASWARM_WEB_SEARCH=0` để tắt; kiểm tra thật bằng
  `uv run python -m chromaswarm.agents.web_search "câu hỏi"`.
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
- `test_web_search.py` (offline) và `test_web_search_e2e.py` (Chromium, tìm kiếm giả):
  bật/tắt bằng phím và pill, Clone không có mục tìm kiếm, câu trả lời có nguồn, câu
  hỏi B1 vẫn chờ sau khi tìm kiếm, field không xám khi hệ điều hành ở chế độ tối,
  nút tiến trình không tràn ở 320/375/768px. Đã chạy thật một lần qua OpenRouter
  (qwen3.8-flash): 5 nguồn, nội dung đúng.
- Luồng mới còn kiểm tra menu bằng Enter/ArrowDown/Escape, focus trở về dấu cộng,
  mở native chooser cho ảnh/tài liệu/video, menu trên cảm ứng và ảnh chụp ở cả hai mode.

### Clone sketch review: separate section assets

`studio/src/components/sketch-card.tsx` replaces the old horizontally scrolling strip of combined
900px screens. It uses the existing shadcn Card, Button, Label and NativeSelect. A labelled native
section selector and keyboard-accessible previous/next buttons show two independent figures:
source screenshot and measured sketch. Each uses its measured width/height with `h-auto`; it is
never cropped to a thumbnail height. The figures stack on mobile, sit beside each other on desktop,
and open their individual full-resolution files. Image loading failures have a visible status.

B2 returns `section_previews` (`id`, `name`, `top`, `width`, `height`, `source`, `sketch`). The backend
writes `source-NN.jpg`, `outline-NN.jpg` and `manifest.json` under the session's sketch artifacts.
Saved legacy chats try that manifest before falling back to their original combined comparisons;
existing B10/last-stage comparisons continue to work. Regenerating local derived assets does not
change the saved graph checkpoint. Tests: `backend/tests/test_clone_sketch.py` (measuring, SVG,
section dimensions, API) and `test_clone_sketch_e2e.py` (isolated transport, real Studio, keyboard,
reload, 320/768/1024/1440px).

## Ảnh tìm trên mạng (photo-choices.tsx)

Tin nhắn gửi khi bật “Tìm kiếm trên mạng” mà hỏi về ảnh hiện các ảnh tìm được (bot ảnh đã xem qua) thành lưới 2 cột trên điện thoại, 4 cột từ 640px. Mỗi ảnh là một nút bật/tắt (`aria-pressed`, dấu tích), dưới ảnh là tác giả và giấy phép, bấm mở trang nguồn. Nút “Dùng N ảnh cho trang” chỉ bật khi lựa chọn khác với bản đã lưu; tải lại trang vẫn giữ lựa chọn.

## Master dò trang gốc

Mode Clone có card kết quả `reference-inspection.tsx` sau lượt Master đọc URL ở B2. Card dùng shadcn Card,
Button, Input, Label, NativeSelect: chọn section ở trên, danh sách component bên trái, số đo/crop/nhận diện
ở bên phải; màn hình hẹp xếp dọc. Nút component có `aria-pressed`, label gắn control, vùng chi tiết thông
báo thay đổi; có trạng thái tải, lỗi, thử lại, không khớp bộ lọc và ảnh lỗi. Các số đo theo CSS px; nhận diện
vision/mức tin cậy hiển thị riêng với metadata. Xem `11_MASTER_REFERENCE_INSPECTION.md` về phạm vi.
