# Odama — workflow và đối chiếu thực tế

Ngày kiểm thử: 12/12/2026. Trang nguồn: https://www.odama.io/, Full experience.
Phạm vi: frontend UI/UX, scene, animation, tương tác; không sao chép backend, tài khoản hoặc DB nguồn.

## Lượt đầu: dừng ở B10

Workspace: `workspaces/s-clone-odama-full-20261212/`.
Chạy production Deps/PipelineRunner trong process riêng, model cấu hình thật; không Reader giả, không
chèn kết quả QA hoặc sửa app đã generate. Dependencies dùng bản cài sẵn sao chép APFS.

- Reader xác minh Full experience; 11 section, 365 component đo được; 379 tài nguyên, 49.333.277 bytes.
  Các cảnh báo canvas là fallback tùy chọn, không phải 56 tài nguyên HTTP bị mất.
- Master lưu 532/547 lượt thăm. Kiểm tra cuối báo unverified do thời hạn chuẩn bị đã hết trong lượt
  kiểm kê dài, thay vì thực sự probe lại document. Không gán lại trạng thái complete cho lượt cũ;
  15 control chưa hover được vẫn là thiếu sót riêng.
- Motion: 20 bước, 16 hover, 22 item. Canvas chính có dấu hiệu gán nhầm section inline-metrics;
  số đo canvas không phải silhouette của model 3D.
- Qua B9, tạo preview http://localhost:3002/. Dừng tại B10 do React #412 và HTTP404.
  Chưa B11/B12, chưa verdict nghiệm thu. Thời gian 3218,2 giây.

Kiểm thử độc lập ở 1440×900, DPR1, không inject cookie:

| Hạng mục | Trang nguồn | Preview đầu |
|---|---|---|
| Font tiêu đề | Geist Pixel, 36px/36px | Geist Pixel, 36px/36px |
| Canvas scene chính | WebGL2 tiếp tục vẽ | Không có context đang vẽ; ảnh fallback |
| Thay đổi ảnh trong khoảng lấy mẫu | Có | 0 trong phép thử này |
| Phím ArrowRight/Left đổi project và trở về | Qua | Không phản hồi |
| Menu desktop/mobile | Qua | Không mở |
| Mobile 390×844 tràn ngang | Không trong phép thử | Không trong phép thử |

Phép thử button Next project trực tiếp bị canvas chặn ở cả nguồn và preview: đây chưa phải bằng
chứng clone làm hỏng nút 3D. Cần raycast/pointer hoặc phím đã được trang hỗ trợ. Các phép thử
showreel/dịch vụ chưa xác nhận được trên nguồn không được tính là lỗi riêng của clone.

React 412 tương ứng “Connection closed” trong mã lỗi React, không gọi chung là hydration mismatch.
Bundle đầu là rendered-snapshot: bootstrap stream đã bị xử lý và canvas đã được hydrate. Chạy lại
script trên DOM đó gây lỗi runtime; fallback vẫn trông như model thật trong ảnh tĩnh.
Request404 được xác định là `/cdn-cgi/rum?`, beacon Cloudflare, không phải GLB/video bị mất.

Bằng chứng: `evaluation/RESULT.json`, `workflow.log`, `first-preview-results.json`,
`source-results.json`, `source-controls-v2-results.json`, ảnh `*-scene-a.png`, `*-mobile.png`.
Các ảnh native-time không đồng bộ timeline và mask canvas gồm bóng đổ: không dùng để tuyên bố
mesh/camera hoặc animation khớp pixel 100%.

## Sửa chung sau khi giữ nguyên lượt đầu

- Giữ response HTML thực sự của main document mà browser nhận được; không phụ thuộc refetch có thể
  bị HTTP403 hoặc chọn experience khác. Không xuất cookie/header credential.
- Cho phép SSR đã chứa canvas placeholder: client thêm canvas vẫn cần bootstrap lại từ SSR,
  không dùng DOM đã hydrate. Vẫn kiểm tra headline và entry script đã thu.
- Bỏ script có `data-cf-beacon` khỏi frontend xuất để không gọi backend analytics của nguồn.
- Probe xác minh sau Master/scene có timeout riêng; deadline chuẩn bị vẫn áp dụng cho Reader.
  Probe vẫn phát hiện document/experience thay đổi, không bỏ qua kiểm tra.
- Crop 2px bị provider từ chối HTTP400, xác nhận bằng model thật: lỗi min dimension >10px.
  Chỉ resize payload nhận diện lên tối thiểu12px; crop gốc và số đo CSS được giữ nguyên,
  metadata ghi rõ thao tác này không bổ sung chi tiết ảnh.
- Style DNA dùng cùng cơ chế phục hồi document để tránh getComputedStyle trên body chưa có.

Regression: 101 ca qua trong99,81 giây. Log lưu ở lượt repair bên dưới.
Reader chẩn đoán riêng: `s-clone-odama-bootstrap-check-20261212`, 154,1 giây,
Full verified, 379 tài nguyên, `entry_mode=ssr-bootstrap`. Đây không phải kết quả B1–B12.

## Lượt workflow mới sau sửa

Workspace: `workspaces/s-clone-odama-full-repair-20261212/`.
Bắt đầu lại B1 bằng production graph, không dùng checkpoint/Reader của lượt trước.
`evaluation/code-version.json` ghi hash code và khác biệt so với lượt đầu.

Lượt repair này đã được dừng có chủ đích ở B2: preflight SSR vẫn có React412. Không gọi đó là lượt B12. Log và ABORTED.json được giữ.

Chẩn đoán tiếp theo xác định Flight có text row `2:Tbf8` khai báo3064bytes. Relocate đường dẫn trong inline boot code làm text tăng30bytes nhưng header không đổi; phần đầu row kế tiếp bị đọc thành text. Bộ đóng gói đã được sửa để parse các JSON push literal, ghép các chunk, relocate và tính lại byte length UTF-8, không eval JavaScript. Payload Odama công khai được dùng để xác nhận header sau sửa là `2:Tc16` (3094bytes), và row `0:` kế tiếp nằm đúng ranh giới. Thử nghiệm parser đầu còn bỏ sót row hint không có ID (`:HL`); đã bổ sung và có regression. Lượt Reader tiếp theo hết hạn trong settle khi nhiều browser chạy cùng lúc; không dùng làm kết quả đạt. Đã đóng các tab/process chẩn đoán dư và đang thử tuần tự trước lượt toàn workflow tiếp theo.


## Các thiếu sót lộ ra khi runtime bắt đầu chạy

Preflight `bootstrap-check4`: Reader qua153,7s, SSR/Flight đúng. Preview không còn React412,
nhưng vào error boundary vì `/draco/draco_wasm_wrapper.js` không được thu (WASM đã có).
Bộ thu trước đó bỏ sót script tải bằng fetch/XHR. Đã thêm js/mjs vào loại frontend asset;
regression xác nhận giữ worker code và vẫn loại response `/api/data`.

Các ảnh client7/8 được capture nhưng runtime gọi `/_next/image` vì đường dẫn nằm trong template
literal. Relocate trước đây chỉ xử lý nháy đơn/đôi; đã thêm backtick, gồm cả text row Flight có
byte length. `bootstrap-check5`: Reader qua144,9s,380assets, có thêm Draco wrapper.
Các preflight này không thay thế B1–B12 hoặc kết quả của lượt đầu.

### Ghi chú shared runtime cho chủ sở hữu Creative

Network classification mới chỉ bật với `source_snapshot`. Chỉ GET backend được Reader quan sát
(lưu path, không lưu payload) và request có header prefetch rõ ràng được ghi cảnh báo không chặn;
lỗi file frontend, request khác, POST, console error và pageerror vẫn chặn như trước.
Lưu cả warnings/blocking_errors trong `NETWORK_DEPENDENCIES.json`. Không dùng phân loại network
làm chứng nhận UI hoạt động: Master/visual audit và phép thử tương tác vẫn phải qua.
Creative giữ phân loại lỗi cũ. Regression chung đang được chạy; kết quả sẽ cập nhật sau.
