# File đính kèm: bản nháp trình duyệt → Gửi → Supabase

Áp dụng chung cho Creative và Clone trên nhánh `Test`.

## Luồng hiện tại

1. Chọn/kéo file vào chatbox (Creative còn nhận paste ảnh): lưu **Blob trong IndexedDB**
   của trình duyệt, theo mã phiên. Chưa có POST/upload lên backend hoặc Supabase.
   Preview dùng Blob URL; trạng thái là **bản nháp trên máy**.
2. Nội dung đang soạn trong composer cũng lưu ở IndexedDB. Reload khôi phục file,
   vai trò ảnh/logo và nội dung. Nút **×** ở góc trên bên phải từng thẻ file/ảnh hiện
   khi hover hoặc focus bằng bàn phím; trên màn hình cảm ứng luôn hiện nút.
   Nút xóa trên từng file bản nháp chỉ sửa IndexedDB,
   vẫn dùng được khi model đang xử lý hoặc phiên đã kết thúc. Xóa xong reload không khôi phục file.
3. Khi bấm **Gửi**, gửi form Clone hoặc trả lời bằng form: tạo mã lần gửi cố định,
   upload file vào bucket Supabase riêng tư, rồi commit tin nhắn và liên kết file.
   Khi chưa tải đủ file, batch chưa xuất hiện trong assets của pipeline.
4. Chỉ sau khi server xác nhận commit mới bỏ các Blob đã gửi khỏi bản nháp.
   Nội dung composer chỉ được xóa nếu chính nội dung đó đã được gửi; gửi một form
   riêng không làm mất nội dung đang soạn trong composer.
5. Upload/commit lỗi: giữ bản nháp. Gửi lại dùng cùng mã lần gửi và mã file, nên
   không nhân đôi file hoặc tin nhắn, kể cả mất phản hồi sau khi server đã commit.
   Nếu sửa bản nháp sau một lần gửi dở, batch dở được hủy trước khi tạo batch mới.
6. Trình duyệt giữ mã outbox đến khi nhận receipt WebSocket. Nếu reload sau commit,
   outbox được gửi lại để backend nhận xử lý; DB claim giúp một lần gửi không chạy
   hai lần. Receipt xác nhận tin nhắn đã được nhận, không đồng nghĩa job AI/build đã xong.

File **đã gửi** được đọc từ Supabase khi reload. Đổi vai trò hoặc bỏ file đã gửi
thao tác với bản cloud; thay đổi tài nguyên ở B7 vẫn yêu cầu duyệt lại kế hoạch.
Không chỉnh file trong lúc pipeline đang chạy hoặc B8–B11 đang dựng/QA.
Riêng file nháp vẫn xóa được trong lúc này. File đã gửi có thể xóa cả sau khi kết thúc
phiên: xóa metadata trong DB và object trong Storage. Nút hiển thị lý do nếu file
đã gửi đang được workflow sử dụng; đợi bước đó xong để xóa. Bản sao trong output
app/ZIP đã dựng trước đó không bị sửa bởi thao tác dọn file đính kèm.

## Nơi lưu dữ liệu

- Trình duyệt: database IndexedDB `chromaswarm-chat-drafts`, object store `drafts`.
  File dạng Blob, nội dung nháp và outbox được gắn với `session`.
- Supabase Storage: bucket **`chat-attachments`**, private, object key
  `<session>/<submission>/<file-uuid>.<ext>`.
- PostgreSQL: **`chat_submissions`** lưu payload lần gửi và trạng thái;
  **`chat_attachments`** lưu metadata, checksum và đường dẫn object, có foreign key
  đến lần gửi. Cả hai mode dùng cùng các bảng này, không phụ thuộc `clone_sessions`.
- Chỉ backend dùng service-role key. Studio không nhận key hoặc URL bucket public.
  RLS bật, không cấp quyền anon/authenticated, giống cơ chế backend-only của lịch sử Clone.
- Không tạo `uploads/attachments/` hoặc `attachments.json` local nữa. Khi dựng,
  runtime tải bytes từ cloud vào **bản sao của app** tại `app/public/media/` để
  preview và ZIP chạy độc lập. Đây là output của build; nguồn file chính thức là Supabase.
  Các artifact DESIGN/PLAN và mã nguồn app vẫn dùng workspace hiện có.

File tạm thuộc trình duyệt và origin hiện tại: đổi browser, xóa dữ liệu website
hoặc bị trình duyệt thu hồi storage có thể mất bản nháp chưa gửi. Chỉ báo đã lưu
nháp sau khi transaction IndexedDB hoàn tất; hết quota/IndexedDB bị chặn có lỗi rõ.
Batch upload dở giữ trên cloud để retry; sửa batch sẽ dọn phần đã upload. Chưa có
job tự xóa các batch dở bị bỏ hẳn cùng phiên. Không tự xóa file đã gửi theo thời gian.
Project hiện chưa có đăng nhập người dùng; liên kết theo phiên, chưa gán `auth.uid()`.

## Định dạng và giới hạn

| Loại | Cách dùng |
|---|---|
| PNG, JPG/JPEG, WebP, GIF, AVIF, SVG | Preview; chọn ảnh trên trang hoặc logo thương hiệu |
| Logo | Logo đầu tiên dùng ở header/footer |
| Ảnh | Ưu tiên hơn ảnh stock hoặc ảnh mẫu trong cả hai mode |
| MP4, WebM, MOV | Phần video có controls, không autoplay; codec cần được browser hỗ trợ |
| TXT, MD, CSV, JSON UTF-8 | Nội dung tham khảo, tối đa 16.000 ký tự/file và tổng 24.000 ký tự/phiên |
| PDF | Lưu kèm/tải xuống, chưa tự đọc nội dung |

Giữ giới hạn **25 MB/file**, **24 file/phiên**, **100 MB/phiên**; SVG tối đa **2 MB**.
Quota cloud được kiểm tra khi commit dưới transaction lock theo phiên. File chưa
commit không đi vào model hoặc bản dựng. Các ảnh/video không được phân tích vision;
model nhận metadata và trích đoạn tài liệu văn bản khi workflow chạy.

## API và migration

- `POST /sessions/{sid}/submissions`: `{id, payload, file_ids}`; idempotent.
- `POST /sessions/{sid}/attachments?name=...&id=...&submission_id=...&kind=...`:
  bytes `application/octet-stream`, chỉ chấp nhận file thuộc batch.
- `POST /sessions/{sid}/submissions/{id}/commit`: xác minh đủ file và quota, lưu queued.
- `GET /sessions/{sid}/submissions/{id}`: trạng thái/payload đã lưu.
- `DELETE /sessions/{sid}/submissions/{id}`: hủy batch chưa commit, dọn file upload dở.
- `WS {type:'submission',id}`: nhận batch đã commit để xử lý, trả `submission_ack`.
- GET danh sách/file, PATCH vai trò, DELETE file đã gửi ở `/sessions/{sid}/attachments`.
  GET file hỗ trợ Range cho video, nosniff và CSP cho SVG.

Cần `SUPABASE_URL` và `SUPABASE_SERVICE_ROLE_KEY`. Không có cấu hình hoặc cloud lỗi
thì trả lỗi, không âm thầm dùng ổ đĩa làm kho upload. Hai migration mới trong
`supabase/migrations/202611300*.sql` đã được áp dụng lên project hiện tại.
Form ảnh Clone cũ cũng được chuyển sang cloud importer; form Studio mới dùng chung
nút đính kèm, không downscale/gửi ảnh base64 qua WebSocket.

## Kiểm chứng 30/11/2026

- Backend: **362 passed, 4 skipped** trong lượt offline mặc định.
- Hai E2E Studio + Chromium + IndexedDB + FastAPI qua: upload dở rồi reload/gửi lại;
  mất phản hồi commit rồi reload/gửi lại. Cả hai giữ bản nháp, tạo một batch và hai
  file đúng số lượng, xóa nháp sau thành công, không overflow ở 375px.
- E2E app Next thật qua: logo/ảnh/video dùng được, video WebM phát được, Range 206,
  ZIP có đúng bytes. Kho test được inject trong RAM, không ghi bản gốc/manifest local.
- Supabase thật: upload SVG mẫu, commit/download/Range và gửi lặp qua; database chỉ
  có một file trong batch. Chrome thực: trước Gửi là bản nháp, reload còn nguyên,
  DB có 0 file/tin nhắn; sau Gửi DB có 1 file và batch đã xử lý.
- Không gọi model trong các phép thử storage/UI mẫu này. Hai file cloud mẫu đã
  được xóa sau kiểm tra; bản local được để ở phiên trống cho người dùng test.
- Studio typegen, TypeScript, ESLint và `git diff --check` qua.
- Bổ sung kiểm thử xóa: **28 test backend qua, 1 E2E app được skip** trong lượt test attachment;
  **2 E2E Studio qua** với xóa nháp ở Creative/Clone, xóa nháp khi model chạy,
  xóa file đã gửi sau khi kết thúc phiên, reload không hiện lại và lỗi xóa giữ file để thử lại.
  Kiểm tra thêm hover ảnh/thẻ file, focus bằng bàn phím, vị trí nút ở góc phải và
  thao tác tap trên trình duyệt giả lập cảm ứng đều qua.

Tham khảo thiết kế lưu trữ: [IndexedDB](https://developer.mozilla.org/en-US/docs/Web/API/IndexedDB_API/Using_IndexedDB),
[bucket riêng tư của Supabase](https://supabase.com/docs/guides/storage/buckets/fundamentals).
