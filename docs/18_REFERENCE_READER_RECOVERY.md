# Reader: phục hồi document và giữ đúng trải nghiệm nguồn

Triển khai 09–12/12/2026, sau [chẩn đoán Odama](17_CLONE_ODAMA_ROOT_CAUSE.md).

## Thay đổi

`clone/reference_page.py` chuẩn bị trang tham chiếu và kiểm tra kết quả đọc:

- Chờ body, trạng thái document, font và tín hiệu bận của giao diện. Kiểm tra một số mẫu liên tiếp,
  không dùng networkidle hoặc một sleep cố định làm bằng chứng scene đã render chính xác.
- Theo dõi document bằng timeOrigin và identity của documentElement, gồm cả trường hợp
  `document.open()` thay root mà không đổi URL/timeOrigin.
- Nếu document thay thế trong settle/extraction, bỏ kết quả cũ và thực hiện lại toàn bộ phép đo.
  Không ghép component/style của document cũ với nội dung hay bundle của document mới.
- Tối đa 3 lượt đo, tối đa 2 thao tác chọn trải nghiệm. Readiness probe bị browser bận tạm thời được
  thử lại có giới hạn; tổng deadline vẫn áp dụng. Reader có 180 giây khi chỉ đo, 300 giây khi lưu bundle.
- Nhận diện cặp điều khiển công khai có tên/ARIA rõ ràng Full experience/version/site và
  Quick/Lite/Light/Machine mode/experience/version. Khi có cặp này, ưu tiên Full; chọn qua chính
  button/select và hộp xác nhận gắn với cùng form. Không hardcode domain, endpoint hay cookie Odama.
- Trang không có selector được nhận diện giữ trải nghiệm thông thường. Đây chưa phải cơ chế suy luận
  mọi menu trên mọi website hoặc bằng chứng pixel/animation đã khớp.
- Ghi metadata `experience` vào CloneAnalysis, checkpoint, SOURCE_MANIFEST.json và REFERENCE_READ.json.
  Không xuất cookie, credential hoặc account storage của nguồn.

Reader đo và lưu bundle trong cùng lượt có kiểm tra trước/sau. Master inspector, Motion inspector,
sketch và scene capture dùng cùng bước chuẩn bị và nhận tên trải nghiệm đã chọn từ Reader.
Nếu một bước không xác nhận được document/trải nghiệm, checkpoint ghi `unverified`; verdict không
được báo success/close chỉ vì hình học DOM khớp. Báo cáo Master đã lưu cũng được đổi sang unverified
nếu phát hiện document thay thế sau khi thăm component.

Thông báo lỗi Reader giữ URL và nói rõ việc đọc chưa nhất quán, thay vì xóa URL rồi yêu cầu người dùng
kiểm tra link cho một lỗi xử lý nội bộ.

## Các chỗ chặn bundle được xử lý khi test

Lượt đầu đã qua phần chọn Full và đo DOM nhưng hết hạn ở bước lưu bundle. Hai nút thắt được xử lý:

- Tải tài nguyên theo nhóm tối đa 4, giữ thứ tự commit và ngân sách file/byte như trước. Response của
  APIRequestContext được dispose sau khi đọc. Resource không tải được vẫn nằm trong failures.
  Không lấy request `other` bất kỳ làm asset; asset có định dạng và response browser đã thu vẫn được giữ.
- Ảnh canvas chỉ là fallback tùy chọn. Đọc buffer 2D trực tiếp, chụp compositor cho GPU canvas trong
  viewport, không chờ animation đứng yên hay tự scroll từng locator. Toàn phần fallback có ngân sách
  12 giây, mỗi evaluate/screenshot tối đa 3 giây. Canvas ẩn/ngoài viewport/bị detach hoặc vượt budget
  được ghi lý do; runtime/asset nguồn vẫn được giữ.
- Canvas dùng ElementHandle giữ đúng identity. Marker tạm gắn ảnh với đúng phần tử khi canvas khác bị
  gỡ giữa chừng; marker được xóa khỏi HTML xuất. Không dùng nth-index đang thay đổi để lấy ảnh.

## Kiểm chứng

Các regression gồm document mới được stream trước khi có body, navigation giữa extraction,
reload liên tục, document.open, tự hạ Lite rồi chọn Full qua form/popup, Full không chọn được,
trang không có selector, lỗi experience trong Motion chặn verdict, browser bận tạm thời,
canvas ẩn/chuyển động/detach và tổng byte khi tải tài nguyên song song.

Lượt regression cuối: **97 ca qua**, 94,24 giây; có cả ca canvas detach và browser-busy. Log tại
`workspaces/s-clone-odama-reader-verified-20261212/evaluation/regression.log`.
Các lượt trước (95 ca và nhóm mục tiêu 38 ca) cũng được giữ trong
`workspaces/s-clone-odama-reader-fix2-20261212/evaluation/`.

Odama thực tế, Chromium mặc định 1440×900 DPR 1, context mới không inject cookie:

- Reader phát hiện Full → document thay thế → Quick, chọn lại Full bằng UI nguồn.
- Lượt xác minh cuối: **11 section, 323 component đo được, 379 tài nguyên, 49.333.277 bytes**,
  experience verified/Full experience; 175,9 giây cho chuẩn bị, đo và lưu bundle. Có một probe browser
  bận được retry thành công. Manifest và kết quả analyse giữ cùng metadata experience/document.
- Không có lỗi tải tài nguyên trong manifest lượt cuối; đã giữ hai GLB, Draco WASM và các video project/
  showreel. 60 cảnh báo thuộc canvas fallback: 44 vượt ngân sách tùy chọn, 14 ẩn/rỗng, 1 GPU canvas ngoài
  viewport và 1 lần chụp không có message chi tiết. Message timeout rỗng đã được bổ sung cho lượt sau.
  Không gọi những cảnh báo này là tài nguyên HTTP bị mất.
- Artifact cuối: `workspaces/s-clone-odama-reader-verified-20261212/artifacts/source/` và
  `evaluation/reader-result.json`. `canvas-9.png` ghi vùng nguồn Full experience với thiết bị 3D.
- Lượt thành công trước đó ở `s-clone-odama-reader-fix2-20261212` đo 365 component, lưu cùng 379 tài
  nguyên/byte, mất 267,8 giây. Số component khác nhau giữa hai lượt **chưa được giải thích/chuẩn hóa**;
  không suy ra đã đọc đủ mọi component từ số này. Thay đổi này không đồng bộ/freeze mọi trạng thái
  animation của nguồn. Các lượt timeout và lượt xác minh đều được giữ riêng, không thay kết quả lỗi
  bằng một kết quả đạt.

## Giới hạn nghiệm thu

Kết quả trên xác nhận hai lỗi ở Reader và cơ chế tránh chấp nhận trải nghiệm khác. Chưa chạy lại toàn bộ
Master/Motion/build/QA B1–B12 cho Odama sau thay đổi; chưa có chứng nhận clone 100% UI/UX, kích thước vật
thể hay chuỗi animation. Canvas fallback không thay thế renderer/scene và không được dùng làm chứng
nhận 3D khớp. Luồng intro/timeline, responsive và hành vi bản dựng vẫn cần kiểm tra trên preview.

Các dịch vụ Chroma local không được tự khởi động lại trong lượt sửa này. Code, test và báo cáo chưa
commit/push.

## Chạy kiểm tra

```sh
PYTHONPATH=backend backend/.venv/bin/python -m pytest \
  backend/tests/test_reference_page.py backend/tests/test_clone.py \
  backend/tests/test_clone_verdict.py backend/tests/test_source_snapshot.py \
  backend/tests/test_reference_inspector.py backend/tests/test_motion_inspection.py \
  backend/tests/test_scene3d.py backend/tests/test_clone_sketch.py -q
```

Các script thử Odama dùng thư mục workspace riêng. Đổi SID/thư mục trước lượt chạy mới để giữ log và
bundle baseline; không dùng lại nhánh chẩn đoán bỏ qua Reader/Master để gán verdict cho workflow đầy đủ.
