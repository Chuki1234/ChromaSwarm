# Unicorn Studio — thử Clone trên website mới

Ngày bắt đầu: 08/12/2026. Commit kiểm tra: `bf9b720`.
Nguồn: https://www.unicorn.studio/. Đây là trang mới ngoài các case đã dùng sửa Clone trước đó.

## Kết luận hiện có

Bộ dựng nguồn có thể chạy các scene WebGL2 và nhiều thao tác của trang này khi còn truy cập Internet.
**Chưa đủ để kết luận mode Clone dựng đúng 100% website có đồ họa phức tạp.** Phát hiện tài nguyên
frontend thiếu, phụ thuộc scene nguồn và lỗi bộ đo trên CSS ScrollTimeline. Lượt workflow đầy đủ được
dừng chủ động sau khoảng 23 phút tại B2, trước khi có bản dựng được nghiệm thu.

## Hai phép thử có phạm vi khác nhau

1. **Workflow đầy đủ** `s-clone-unicorn-20261208`: production Deps/graph/services và model thật đang
   cấu hình `qwen/qwen3.8-flash`; Reader → Master → Motion → sketch → kế hoạch → build → QA.
   Chạy trong process mới để nạp code vừa push, không restart backend đang dùng. Nguồn/domain và
   duyệt kế hoạch là đầu vào benchmark. Không sửa tay app để làm đẹp kết quả.
2. **Chẩn đoán bộ dựng** `s-clone-unicorn-replay-20261208`: thêm trong lúc Master chậm, dùng đúng
   bundle Reader đã thu và production `use_source_snapshot`/`start_app`. Preview http://localhost:3004/.
   Không sửa source/app. Scaffold không áp style lên raw HTML route.
   **Preview này chưa đi qua Master/Motion/kế hoạch/nghiệm thu đầy đủ**, nên kết quả thao tác của nó
   không thay thế kết quả B1–B12.

Dependencies có cùng phiên bản được copy bằng APFS copy-on-write để tránh cài thêm khoảng 400 MB.
Không chỉnh behavior của package hoặc cấu hình app. Artifact workspace được gitignore.

## Reader và workflow

- Reader: 12 section, 286 tài nguyên, 55.259.167 bytes, `rendered-snapshot`.
- Manifest không báo lỗi ở các tài nguyên nó đã thu. Tuy vậy, tương tác sau này phát sinh tài nguyên
  chưa có trong manifest; số 286 và `failures=[]` không chứng minh đã thu đủ.
- Master chưa hoàn tất sau khoảng 23 phút. Báo cáo tạm đã lưu 7 section: 497/501 component, chưa phải
  tổng cuối của toàn trang hoặc trạng thái hoàn tất. Có control chưa hover được và vision provider
  trả HTTP 400 cho một số crop.
- Đo riêng gallery thấy 211 component, selector vẫn tồn tại sau 2,5 giây; chưa chứng minh đây là nguyên
  nhân chính xác của toàn bộ thời gian chờ. Source tiếp tục hoạt động bình thường trong test đối chứng.
- Thời gian chạy có tác vụ kiểm tra độc lập song song, không dùng làm benchmark FPS hay so tốc độ
  tuyệt đối với Resend. Log thời gian và trạng thái được giữ đầy đủ.

Người chạy benchmark dừng process riêng sau khi đã xác nhận ba lỗi độc lập: thiếu media frontend,
phụ thuộc embed nguồn và exception của cổng CV ngay trên nguồn. Đây là **dừng chủ động**, không phải
product tự timeout ở phút 23, cũng không phải verdict B11. Không sửa hoặc bỏ qua Master để gán kết quả
đạt cho workflow. Checkpoint/log/báo cáo dở dang được giữ trong `evaluation/WORKFLOW_STOPPED.json`.

## UI/UX độc lập — nguồn và preview bộ dựng

Chromium 1440×900 DPR 1; mobile 390×844 DPR 1. Cùng một script, context mới cho mỗi bên.
Không đăng nhập, gửi form, tạo tài khoản, mua hàng hoặc triển khai công khai.

| Phép thử | Nguồn | Preview bộ dựng |
|---|---|---|
| Canvas chữ: WebGL2, nonblank, draw count tăng | Đạt | Đạt |
| Hero Section: WebGL2 hoạt động | Đạt | Đạt |
| 3D Core: WebGL2 hoạt động | Đạt | Đạt |
| Kéo khung 3D Core +60/+30 px | Đạt | Đạt |
| Dark → light → dark đổi trạng thái | Đạt | Đạt |
| Monthly/yearly đổi giá Legend | Đạt | Đạt |
| Watch the film mở hộp thoại, Escape đóng | Đạt | Đạt |
| Mobile không tràn ngang | Đạt | Đạt |
| Mobile menu mở/đóng | Đạt | Đạt |
| Video film thực sự decode/phát | Đạt | **Không đạt** |

Chín phép thử đầu kiểm tra thao tác/canvas sống, không phải phần trăm giống toàn website. Phép thử
decode được thêm khi log cho thấy video 404: nguồn readyState=4, 1920×1080, currentTime tăng;
preview readyState=0, videoWidth=0, lỗi media code 4, currentTime=0. Mở được hộp thoại không chứng minh
phát được phim. Các luồng popup/giao diện editor khác chưa được kiểm tra hết.

Các khung canvas đo trong cùng kịch bản có vị trí/kích thước bằng nhau: chữ 640×155,546875;
Hero 395,484375×247,171875; Core 163×163 CSS px, sai số khung 0. H1 cùng Unicorn Flare Geometric
64px/64px. Đây là **khung canvas/DOM**, chưa phải silhouette của vật thể hoặc chứng nhận animation khớp.
Tên “3D Core” và WebGL2 không tự chứng minh có scene Three.js/mesh tái dựng được; phép thử này xác nhận
runtime nguồn hoạt động, chưa xác nhận AI đã generate lại một mô hình Three.js độc lập.

Ảnh native-time trong cùng kịch bản còn ghi card demo ở nguồn là “Strata Core / $48”, preview là
“Pro / $29”. Do chưa đồng bộ được đồng hồ cho trang này, chưa kết luận đây là lệch cố định ở mọi
thời điểm; kết quả hiện có chưa xác nhận state/biến khởi tạo và thời điểm xuất hiện của scene khớp.
Ảnh được trình bày để quan sát, không dùng như cặp ảnh pixel-diff đã đồng bộ.

## Tài nguyên còn thiếu và phụ thuộc nguồn

Preview trả 404 cho ít nhất:

- `/ai_gen_loader_scene.json`;
- `/videos/home_timeline_light.jpg`;
- `/videos/home_text_light.webp`;
- `/videos/home_timeline_light.mp4`;
- `/videos/unicorn_studio_relaunch_film.mp4`.

Khi chặn mọi request ngoài localhost trong context test riêng, cả ba canvas được kiểm tra đều mất
điều kiện live rendering. Ghi nhận 17 URL ngoài bị chặn, gồm các project ở
`https://assets.unicorn.studio/embeds/<project-id>`. Do đó scene vẫn dựa vào asset/frontend embed
của nguồn, chưa tự chứa đầy đủ. Đây là dữ liệu để render frontend, không phải backend/API tài khoản
mà yêu cầu clone được phép bỏ qua. Collector hiện thiên về phần mở rộng và một số định dạng JSON
đã nhận biết; embed JSON theo địa chỉ không có phần mở rộng cần được phân loại/thu đúng.

Không cộng các request analytics bị chặn thành lỗi UI; kết luận dựa vào việc renderer chính mất hoạt động
và URL frontend bị thiếu. Chưa dùng phép thử offline để thay thế đánh giá online.

## Hiệu chuẩn CV thất bại trên chính trang nguồn

So nguồn với chính nguồn trong các context mới, vùng Core, checkpoint 0/250/500/1000/2000/4500 ms:
`unverified` trước khi đo. Lỗi:

```text
Failed to set the 'currentTime' property on 'Animation': Invalid currentTime.
Setting currentTime using absolute time values is not supported for progress based animations.
```

Đọc Web Animations trên nguồn xác nhận header có animation
`public-site-header-chrome-cdbed782`, timeline `ScrollTimeline`, currentTime là đối tượng `0%`.
`visual_clock.py` hiện gán mili-giây cho mọi animation nên làm cả lượt audit lỗi. Không đổ lỗi này cho
3D Core hoặc coi đây là chênh lệch hình ảnh clone. Cần hỗ trợ/điều khiển scroll timeline trước khi
đối chiếu silhouette, pixel và chuyển động đồng bộ. Chưa có chứng nhận 136 frame như case Resend.

## Artifact và chạy lại

Thư mục `workspaces/s-clone-unicorn-20261208/evaluation/`:

- `TEST_PLAN.md`, `run-config.json`, `run-workflow.py`, `workflow.log`, `progress.jsonl`, `checkpoints.sqlite`;
- `WORKFLOW_STOPPED.json`: lý do dừng, thời gian quan sát và trạng thái kiểm kê tạm;
- `source-results.json`, `replay-results.json`, `replay-offline-results.json`, `evaluate-ui.py`;
- `source-film-decode.json`, `replay-film-decode.json`;
- `source-calibration/VISUAL_MOTION.json`, `progress-animation-diagnostic.json`;
- `replay-geometry-comparison.json`, `REPLAY_DIAGNOSTIC.json`, `replay-diagnostic.py`;
- ảnh `source-*`, `replay-*`, `replay-offline-*`, `browser-source-scenes.png`.
- `comparison-online.png`, `comparison-offline.png`: nguồn và preview ở thời gian tự nhiên, không phải
  phép đối chiếu frame đã đồng bộ. Ảnh thu nhỏ chỉ để trình bày; số đo dùng ảnh/DOM gốc.

Chạy lại kiểm tra preview bộ dựng đang mở:

```sh
PYTHONPATH=backend backend/.venv/bin/python \
  workspaces/s-clone-unicorn-20261208/evaluation/evaluate-ui.py \
  --url http://localhost:3004/ --label replay-recheck
```

Thêm `--offline` để chặn request ngoài localhost. Muốn chạy workflow mới, đổi SID trước để giữ baseline.
Không sửa production code hoặc source bundle trong lượt benchmark này.
