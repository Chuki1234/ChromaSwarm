# Odama — kiểm chứng nguyên nhân Reader thất bại

Ngày 09/12/2026, Asia/Ho_Chi_Minh. HEAD `bf9b720956d71c95b4350e76e1dd2b42832875eb`.
Đọc tiếp sau [benchmark ban đầu](16_CLONE_ODAMA_BENCHMARK.md).

**Đã xác nhận chuỗi nguyên nhân bằng chạy lại production, CDP call stack, cookie lý do chuyển chế độ,
JavaScript nguồn và hai lượt đối chứng tuần tự.** Các cổng Chroma đã tắt mà lỗi vẫn tái hiện.
Đây là lỗi điều phối trạng thái browser của Reader; chưa phải lỗi generate Three.js hay verdict QA.

## Môi trường và phạm vi

- Trước lượt chạy: không tìm thấy TCP listener trên 3000–3009 và 8100, không có process backend hoặc
  benchmark Chroma cũ. Không khởi động lại các dịch vụ local và không dừng ứng dụng khác.
- Full workflow: process mới dùng production `Deps`, graph và model đã cấu hình; session
  `s-clone-odama-20261209`, source canonical `https://www.odama.io/`.
- Sau workflow, ba browser experiment chạy **tuần tự**, mỗi lượt context mới, Chromium mặc định,
  viewport 1440×900 DPR 1, cùng production `goto_ready`, `SETTLE_JS` và `READER_JS`.
- Diagnostic thêm event logger, CDP network initiator và đọc trạng thái; không sửa production hoặc
  response/JavaScript của nguồn. Bước chờ hồi phục và preference Full là đối chứng được ghi riêng,
  không được tính thành một bản Clone đã vượt workflow.
- Không thực hiện build, model 3D generation, mobile, offline asset test hoặc visual motion acceptance.

## Kết quả chạy lại

| Lượt | Thay đổi có chủ đích | Kết quả |
|---|---|---|
| Production graph | Không thay đổi | Reader lỗi `null.children`; về câu hỏi URL B1 sau 25,8 giây; preview/verdict null |
| Reader có event log | Giữ chuỗi đọc production | Tải lại trong settle, context bị hủy, body của document mới null; Reader lỗi |
| Hồi phục sau lỗi trên cùng trang | Chờ document mới có body và hết loading | Đọc được 13 DOM block, nhưng là Quick mode, canvas Three.js không còn |
| Không settle/cuộn dò | Chờ yên 5,5 giây thay cho settle | Vẫn tải lại do `slow-gpu`; Reader đọc được 12 block của Quick mode |
| Chọn rõ Full experience | Cookie preference của nguồn trong context tạm | Không tải lại; cùng Reader đọc được 11 block; Full vẫn selected, có canvas Three.js |

Các số block là output thô của `READER_JS`, không phải tỷ lệ clone hay tổng component đã nghiệm thu.
Thời gian là log của từng lượt, không phải benchmark FPS. Instrumentation và tải hệ thống vẫn có thể
ảnh hưởng thời điểm; kết luận dựa trên event/call stack/trạng thái và đối chứng, không dựa vào tốc độ.

## Chuỗi nguyên nhân đã ghi được

Trong lượt có event log, tính từ đầu script:

1. 18,830 giây: document cũ `complete`, có body, Full selected và canvas Three.js tồn tại.
2. 18,831 giây: CDP ghi một Document GET mới tới cùng URL, initiator là script nguồn.
3. 18,994 giây: `SETTLE_JS` ném lỗi execution context bị hủy vì navigation.
4. 19,670 giây: document có `performance.timeOrigin` mới, đang `loading`, body chưa tồn tại.
5. 19,683 giây: `READER_JS` đọc `root.children` và ném lỗi null.
6. 21,926 giây: sau khi chờ document hồi phục, cùng script đọc được; lúc này Quick selected.

Điểm quan trọng: **cuộn dò không phải điều kiện cần gây chuyển chế độ**. Lượt bỏ settle vẫn có lần
Document GET thứ hai lúc 18,640 giây. Init script trong document mới ghi cookie
`odama-mode=lite` và `odama-mode-notice=slow-gpu` trước khi app tiêu thụ/xóa notice.

## Tác nhân tải lại được xác định đến nhánh code nguồn

CDP initiator stack đi qua chunk công khai `2cepp7c4tvt1p.js`:

- frame caller tại line 0 / column 54144 là callback nhận kết quả `deviceBench`, nhánh `slow-gpu`;
- frame kế tiếp line 0 / column 53401 là cổng chuyển sang Lite;
- frame line 32 / column 184581 là `location.replace()` sau khi ghi preference và notice.

Các tọa độ trên là **zero-based theo CDP**, không phải số dòng editor. Chunk lưu bằng curl và chunk
thực tế browser nhận ở cả hai control có cùng SHA-256; không đối chiếu nhầm phiên bản source.

Phân tích mã nguồn cho thấy automatic downgrade chỉ được cho phép khi route có Lite và người dùng
chưa chọn rõ Full bằng preference. Nhánh đã quan sát kích hoạt nếu kết quả benchmark render chuẩn hóa
vượt 40 ms trong lúc loader chưa hoàn tất. Scene đo chi phí render nhiều lần, đồng bộ bằng readPixels,
lấy median và điều chỉnh theo pixel ratio. Đây là chỉ số của môi trường browser đang chạy, **không phải
bằng chứng GPU vật lý của máy người dùng hỏng/yếu**, cũng không phải kiểm tra cổng localhost.

Nguồn còn có các nhánh low-FPS, slow-load và stalled, nhưng call stack/cookie của lượt đối chứng này
xác nhận **slow-gpu**, không gán chung mọi guard thành nguyên nhân đã đo.

## Các thiếu sót thuật toán phía Chroma

1. **Đợi tải ban đầu không bảo đảm document còn nguyên sau settle.** Reader đợi load/networkidle
   trước thao tác, nhưng không kiểm tra document generation sau thao tác hoặc trước extraction.
2. **Nuốt lỗi làm mất trạng thái điều phối.** `reader.py:335` suppress mọi exception của settle,
   gồm cả navigation/context destruction. Sau đó dòng 337 chạy extraction ngay trên document mới.
3. **Extractor giả định body luôn tồn tại.** `reader.js:33` lấy body, dòng 35 truy cập children mà
   không có readiness guard. Chỉ thêm null guard để trả rỗng cũng không đủ: có thể làm dữ liệu thiếu
   bị hiểu là thu thành công.
4. **Chưa xác nhận đúng phiên bản trải nghiệm.** Hồi phục DOM tránh exception nhưng có thể đọc
   Quick mode thay vì Full. Cookie Full trong control ngăn downgrade, cùng Reader qua được,
   screenshot còn thiết bị Three.js thật. Đây là lựa chọn preference trong context tạm, không patch
   source hay thay GPU benchmark. Chưa tích hợp lựa chọn đó vào production.
5. **Thông báo lỗi quy sai trách nhiệm cho URL.** Graph reset clone trước khi tạo notice, làm mất
   URL trong thông báo, rồi yêu cầu người dùng kiểm tra link dù nguồn trả được trang và Reader lỗi.

Vị trí code: `backend/chromaswarm/clone/reader.py:331`, `reader.py:335`, `reader.py:337`,
`backend/chromaswarm/clone/reader.js:33`, `reader.js:35`,
`backend/chromaswarm/state_machine/graph.py:415`.

## Hướng sửa được bằng chứng hỗ trợ

- Theo dõi navigation/document replacement; khi context bị hủy thì quay về bước readiness có giới
  hạn retry/thời gian, không tiếp tục extraction như thể settle đã thành công.
- Trước/sau extraction xác nhận body, document generation và trạng thái render của đúng trải nghiệm.
  Không chỉ dùng networkidle hoặc sleep cố định để quyết định scene đã sẵn sàng.
- Ghi mode/capability và thay đổi phiên bản của nguồn. Cho phép chọn trải nghiệm qua UI/preference
  nguồn khi có; nếu không giữ được Full thì báo rõ thay vì nghiệm thu bản nhẹ. Không hardcode một
  cookie Odama thành giải pháp cho mọi website.
- Giữ lỗi kỹ thuật gốc, URL và nguyên nhân recovery trong log/notice. Sau đó mới chạy lại workflow
  đầy đủ, thu assets và đối chiếu geometry/motion trên đúng bản Full.

**Lượt này chỉ chẩn đoán, chưa sửa thuật toán production.** Full preference control chứng minh nguyên
nhân Reader và có thể thấy scene nguồn trong browser test; không chứng minh Chroma đã generate scene
hoặc clone Odama thành công. Chưa có preview bản dựng để đo 100% UI/UX.

## Bằng chứng và tái hiện

Root: `workspaces/s-clone-odama-20261209/evaluation/`.

- `workflow.log`, `RESULT.json`, checkpoint, `run-config.json`, `run-workflow.py`;
- `diagnose.py`, `diagnose-production.log`, `diagnose-no-settle.log`, `diagnose-full-choice.log`;
- `production/`, `no-settle/`, `full-choice/`: `events.jsonl`, `result.json`, `end.png`;
- `no-settle/scripts/`, `full-choice/scripts/`: script browser thực nhận;
- `public-code/`, `static-causal-evidence.json`: source công khai và mapping call stack;
- `ROOT_CAUSE.json`: tổng hợp có cấu trúc, kết quả và phạm vi chưa kiểm tra.

Chạy từng control, không đồng thời, dùng tên output mới để giữ baseline khi cần:

```sh
PYTHONPATH=backend backend/.venv/bin/python -u \
  workspaces/s-clone-odama-20261209/evaluation/diagnose.py --variant production
```

Thay variant bằng `no-settle` hoặc `full-choice` cho hai đối chứng. Script hiện ghi vào thư mục variant
cùng tên; copy script/đổi root trước lượt tái hiện mới nếu cần giữ nguyên bằng chứng.
