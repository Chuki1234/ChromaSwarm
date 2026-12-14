# Clone benchmark — Odama

Test thực hiện 08/12/2026, tổng hợp 09/12/2026 (Asia/Ho_Chi_Minh).
Nguồn: https://odama.io/, canonical https://www.odama.io/.
Code: `bf9b720956d71c95b4350e76e1dd2b42832875eb`.

Cập nhật 09/12: [lượt kiểm chứng nguyên nhân](17_CLONE_ODAMA_ROOT_CAUSE.md) đã xác nhận nhánh
`slow-gpu` bằng CDP/cookie và đối chứng không cuộn, bổ sung cho nhận định còn chưa chắc ở báo cáo này.

**Kết quả: workflow hiện tại chưa tạo được preview Odama. Reader lỗi khi đọc DOM trong lúc
trang điều hướng lại; chưa tới Master QA, Motion inspector, build hoặc nghiệm thu B11.**
Không có cơ sở chấm phần trăm giống, kích thước vật thể hay animation của bản clone.

## Phạm vi và cách chạy

- Process mới dùng production `Deps`, `PipelineRunner` và model thực đang cấu hình
  `qwen/qwen3.8-flash`. Không restart backend dùng chung.
- Session đầu `s-clone-odama-20261208`, URL người dùng gửi. Sau hai lần cùng lỗi Reader
  (59,7 và 105,5 giây), dừng riêng process benchmark để tránh lặp lại vô ích.
  Đây là dừng chủ động, không phải product timeout hay verdict B11.
- Session đối chứng `s-clone-odama-www-20261208`, dùng URL canonical để loại trừ riêng lỗi
  chuyển hướng không-www. Lượt này kết thúc sau 50,8 giây với cùng lỗi, quay về câu hỏi URL ở B1.
- Dependencies được copy bằng APFS copy-on-write, không sửa package hoặc app config.
- Giữ nguyên production code và kết quả đầu tiên. Không dựng preview bổ sung bằng cách bỏ qua
  Reader/Master. Không dùng Machine mode hoặc Quick mode làm kết quả clone Full experience.

## Trang gốc có gì và đã kiểm tra được gì

Chrome thực tế hiển thị thiết bị Odama 3D: vỏ máy, màn hình laptop/project, ba phím, cartridge,
keychain và bóng đổ. Native screenshot nằm ở `evaluation/browser-source-native.png`.
Kiểm tra bằng CUA: bấm Next project đổi live status từ Mimikry sang Karwa; bấm Previous project
khôi phục Mimikry. Không tính thao tác bàn phím là đạt vì focus lúc thử còn nằm ở address bar.

Probe DOM/network độc lập trên nguồn ghi nhận:

- canvas `data-engine="three.js r186"`, khung 1440×900 ở viewport 1440×900 DPR 1;
- `/device/inquiry-device-5.glb`, `/services/service-icons.glb`, `/draco/draco_decoder.wasm`;
- video project Mimikry, Karwa, Banter và Socialistic có `readyState=4`, kích thước media khác 0
  tại thời điểm probe. Điều này chưa chứng minh đã copy được các tài nguyên vào bản clone;
- nhiều canvas phụ dùng cho hiệu ứng giao diện. Số canvas thay đổi khi trang khởi tạo,
  không dùng tổng canvas để suy ra số mô hình 3D.

Khung canvas 1440×900 là số đo phần tử DOM, **không phải bounding box của thiết bị 3D bên trong**.
Chrome native và headless test có viewport/runtime khác nhau; ảnh của chúng chỉ minh họa hai trạng thái,
không phải cặp ảnh để tính pixel-diff hoặc sai số kích thước vật thể.

## Hai vấn đề độc lập được phát hiện

### 1. Reader đọc DOM giữa một lần điều hướng lại

`probe-reader.py` tái hiện đúng chuỗi production: `chromium.launch()` → `goto_ready` → chờ
networkidle có giới hạn → `SETTLE_JS` → `READER_JS`. Dữ liệu lưu trong `reader-diagnostic.json`:

| Mốc | document.readyState | document.body |
|---|---|---|
| Sau goto_ready | complete | tồn tại |
| Sau chờ networkidle | complete | tồn tại |
| Sau settle/cuộn dò | loading | null |

Navigation log ghi nhận nhiều lần điều hướng cùng URL. Reader tiếp tục chạy tại
`backend/chromaswarm/clone/reader.py:337`; `reader.js:33` lấy `document.body`, rồi dòng 35 truy cập
`root.children` mà chưa kiểm tra trạng thái document mới. Lỗi thực tế:

```text
Page.evaluate: TypeError: Cannot read properties of null (reading 'children')
```

Vì vậy lỗi không chứng minh URL hỏng hay trang không tồn tại: HTTP canonical trả 200, Chrome native
mở được, và DOM trước đó đã có body. Reader thiếu bước đợi/đọc lại có giới hạn khi document bị thay
thế sau settle. Đồng thời thông báo ở `state_machine/graph.py:419` gợi ý kiểm tra link dù đây là lỗi
đọc nội bộ; URL bị reset trước khi tạo thông báo nên phần URL trong notice còn trống.

### 2. Nguồn tự hạ Full experience xuống Quick mode trong môi trường test

Probe Chromium dùng SwiftShader ghi nhận loader, sau đó tự điều hướng lại và hiển thị thông báo:
“You're in Quick mode” vì Full experience chạy chậm. Screenshot
`source-ready-30.png` và `source-ready-90.png` giữ bằng chứng; nhãn 30/90 là vòng chờ trong script,
không phải đồng hồ chính xác từ navigation, vì thao tác evaluate/render cũng mất thời gian.

Sau khi hạ chế độ, canvas Three.js không còn trong DOM; giao diện hiển thị thiết bị nhẹ hơn và kiểu
chữ/trình bày khác với Full experience native. Do đó chỉ đợi body xuất hiện rồi đọc tiếp có thể tránh
exception nhưng vẫn thu nhầm phiên bản nhẹ. Cần xác nhận chế độ và render-ready của đúng scene.

Default Reader probe có cảnh báo GPU stall/ReadPixels và điều hướng lại đúng khoảng đọc DOM.
Các quan sát phù hợp với cơ chế hạ chế độ, nhưng chưa instrument code nguồn để chứng minh mỗi lần
navigation của workflow chính đều do cùng cơ chế đó. Không coi tốc độ trong các probe chạy song song
là benchmark FPS hoặc hiệu năng production tuyệt đối.

## Trạng thái nghiệm thu

| Hạng mục | Kết quả |
|---|---|
| Nguồn mở và hiển thị Full experience trong Chrome native | Quan sát được |
| Next/Previous project trên nguồn | Đạt hai thao tác đã thử |
| Reader qua được B2 | Không đạt ở hai URL |
| Master/Motion/build | Chưa chạy tới |
| Preview clone | Chưa có |
| Copy asset đầy đủ, chạy không phụ thuộc nguồn | Chưa đo được |
| Vị trí/kích thước vật thể, silhouette, pixel, animation đồng bộ | Chưa đo được |
| Mobile và toàn bộ UX | Chưa kiểm tra |

Bài test này cho thấy khả năng clone Resend chưa khái quát sang Odama ở đầu pipeline. Chưa cần tới
bước generate Three.js thì quá trình đọc đã thất bại. Việc tái dùng runtime/GLB hoặc tái tạo scene chỉ
có thể đánh giá sau khi thu đúng Full experience và tạo được bản dựng.

## Thứ tự sửa cần thiết trước lượt benchmark kế tiếp

1. Reader chịu được navigation/document replacement trong và sau settle, kiểm tra body và trạng thái
   document, retry có giới hạn và giữ log nguyên nhân.
2. Ghi nhận/kiểm tra chế độ trải nghiệm thực tế; nếu nguồn hạ sang Quick mode thì báo chưa thu đúng
   Full experience thay vì âm thầm dựng từ bản nhẹ. Kiểm tra môi trường GPU và scene render-ready.
3. Sau khi Reader qua: đo camera, viewport/DPR và silhouette vật thể; thu đủ GLB, decoder, texture,
   video rồi chạy lại workflow đầy đủ. Đối chiếu ảnh và chuyển động đồng bộ, thêm mobile và tương tác.

Các mục trên là kết quả triage, **chưa triển khai sửa trong lượt benchmark này**.

## Artifact

Trong `workspaces/s-clone-odama-20261208/evaluation/`:

- `TEST_PLAN.md`, `run-config.json`, `run-workflow.py`, `workflow.log`, `progress.jsonl`, checkpoint;
- `WORKFLOW_STOPPED.json`, `SUMMARY.json`;
- `probe-reader.py`, `reader-diagnostic.json`;
- `probe.py`, `source-probe.json`, `source-probe.png` (còn loader, không phải scene hoàn tất);
- `source-ready.py`, `source-ready.json`, `source-ready-30.png`, `source-ready-90.png`;
- `native-ui-checks.json`, `browser-source-native.png`;
- `http-headers.txt`, `http-response.html`.

Session canonical có `evaluation/RESULT.json`, log và checkpoint riêng trong
`workspaces/s-clone-odama-www-20261208/`. Dữ liệu workspace được gitignore; báo cáo này chưa commit/push.
