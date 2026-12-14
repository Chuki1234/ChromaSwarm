# So sánh model: model nào clone trang đề bài tới 100% giao diện

Mục tiêu: có số liệu để chọn model cho bộ công cụ Clone, dựa trên việc model nào biến một trang đề bài thành
code Next.js **giống 100% giao diện** của trang đó. Mã nguồn ở `backend/chromaswarm/bench/`, test ở
`backend/tests/test_bench.py`.

```sh
cd backend
uv run python -m chromaswarm.bench --sites <tên trong clone/suite.json> --runs 2 --rounds 3 \
  --models sonnet,qwen-max,qwen-flash,fake --baseline --refresh-refs --max-cost 25
```

## Yêu cầu OUTPUT

Bản clone phải giống **100% giao diện** của trang đề bài. Dùng đúng định nghĩa phán quyết của Clone
(`clone/verdict.py`):

| Kết quả | Điều kiện |
|---|---|
| **ĐẠT (100%)** | Khớp **mọi mục** DESIGN.md của trang đề bài (section, chiều cao, đệm, từng component: vị trí, kích thước, kiểu chữ, màu, nền, bo góc; **hiệu ứng đo thật trên trang**) **và** qua Master QA (bản Clone) |
| **GẦN ĐẠT** | Qua Master QA và khớp ≥90% số mục |
| **CHƯA ĐẠT** | Còn lại; trang không chạy được cũng tính là chưa đạt, 0% |

Chữ và ảnh của trang người khác không tính, vì không được chép (CLAUDE.md quyết định 11). 100% là về giao diện.

**Xếp hạng model theo thứ tự:**
1. số lượt ĐẠT;
2. số lượt ĐẠT + GẦN ĐẠT;
3. % khớp DESIGN.md ở vòng tốt nhất (trung bình ± độ lệch);
4. chi phí và số vòng cần để đạt.

### Thay đổi cách xếp hạng (2026-11-30)

Bản 1 xếp hạng theo điểm tổng 50% khớp DESIGN.md + 30% giống ảnh + 10% chạy được + 10% qua QA, chốt trước
khi có kết quả. Ngày 2026-11-30, người dùng chốt yêu cầu OUTPUT là clone **100%** giao diện. Vì vậy cách xếp
hạng đổi sang theo ĐẠT như trên. Lý do là yêu cầu OUTPUT, **không phải** do đã xem kết quả đợt thử. Điểm tổng cũ
vẫn được báo trong phần tham khảo.

## Cách chạy một lượt

1. **Vòng 0:** model nhận ảnh chụp trang đề bài (khổ 1440, cắt ô) + danh sách section + DESIGN.md, viết
   `app/page.tsx` và `app/bench.css`. Nếu trang không chạy được, model được gửi lỗi để sửa **một lần**.
2. **Vòng 1–3** (`--rounds`): nếu chưa ĐẠT, model nhận DESIGN.md + **các mục còn lệch** (ví dụ "Tiêu đề h1
   (96, 344): cỡ chữ 60→48px", "thiếu trên bản dựng") + **lỗi Master QA** + code hiện tại, rồi trả lại đủ hai
   file. Trang được chấm lại. Không gửi lại ảnh, vì mỗi mục lệch đã ghi số đích.
3. Dừng sớm khi ĐẠT. Nếu bản sửa không chạy được, giữ vòng tốt nhất trước đó và kết thúc lượt.
4. Mỗi lượt tính theo **vòng tốt nhất**. `results.json` giữ điểm của từng vòng.

Khối xám (`fake`) không có vòng sửa. Mọi model khác dùng chung thiết lập: temperature 0.2, reasoning tắt nếu
model cho phép, tối đa 32k token ra, timeout 600s.

## Đề bài

- `refs.py` đọc trang đề bài **một lần, không dùng model** và không dùng kho file đính kèm: chạy pipeline Clone
  theo luật tới B7 để lấy `design.json` và DESIGN.md, chụp toàn trang, cắt ô. Kết quả được cache ở
  `workspaces/_bench/refs/<site>/`; `--refresh-refs` để đọc lại. `BRIEF.md` là đề nguyên văn gửi cho model.
- `codegen.SYSTEM` nói rõ đích 100%, **dung sai chấm từng mục** (vị trí ±24px, rộng ±16px hoặc 15%, cỡ chữ
  ±1px, độ đậm đúng bậc, màu gần bằng, bo góc ±2px, chiều cao section ±10%, đệm ±16px), các hiệu ứng phải dựng,
  và yêu cầu QA (tương phản, không tràn ngang, vùng bấm ≥48px trên điện thoại, focus).
- Luật về chữ và ảnh: chữ mẫu cùng độ dài, ảnh `/placeholder.svg` đúng kích thước. Chỉ import `react`,
  `next/link`, `next/font/google`, `./bench.css`.
- Code do model viết chạy trên máy này (`next dev`), nên được kiểm tra trước khi chạy: chặn package lạ,
  `process`, `require`, `fetch`, `eval`, `import()`, và `url()` ra ngoài Google Fonts.

## Chấm (code của dự án, không model nào chấm)

| Chỉ số | Cách đo |
|---|---|
| Khớp DESIGN.md (%) | `clone/conformance.check` với **hiệu ứng đo thật** (`harness.built_effects`, cùng cách `runtime._built_motion` kiểm bản dựng của Clone). Bản 1 chưa đo hiệu ứng nên các mục hiệu ứng luôn được tính là khớp |
| Qua Master QA | `qa/master.run_master_qa(clone=True)`, tối đa 30 lỗi chi tiết được gửi cho vòng sửa |
| Phán quyết | `harness.verdict`, cùng ngưỡng với `clone/verdict.judge` |
| Tham khảo | Giống ảnh chụp (`sketch.compare_pixels`), độ giống toàn trang (`fidelity.score`), điểm tổng cũ |

## Thước đo độc lập (2026-12-14)

"Khớp DESIGN.md" và Master QA là thước đo của chính Chroma (bộ đọc của Chroma viết đề, luật của Chroma chấm), nên
không dùng để chứng minh Chroma hơn hệ khác. `bench/independent.py` đo thêm những chỉ số không phụ thuộc Chroma,
**một lần** trên trang cuối mỗi lượt, bản `next build` + `next start`, và không gửi lại cho model:

| Chỉ số | Cách đo |
|---|---|
| SSIM vùng có nội dung ↑ | SSIM (scikit-image) của ảnh toàn trang ở 1440 / 768 / 375, chỉ lấy các cửa sổ 7×7 mà trang gốc hoặc trang dựng có nội dung; nhân với tỉ lệ chiều dài chung (thiếu hoặc thừa đoạn tính 0) |
| SSIM ↑ | Như trên nhưng cả trang. Luôn đọc cùng **SSIM của trang trắng**: trên `paulgraham`, trang gần rỗng được 0,77, trang trắng 0,78 |
| axe-core ↓ | axe-core 4.14.1, luật WCAG A/AA ở 1440 và 375: số phần tử vi phạm, trong đó nghiêm trọng |
| Lighthouse ↑ | Lighthouse 12.8.2 (13.x cần Node 22.19+), preset desktop, trung vị 3 lần: hiệu năng, trợ năng, best practices |

axe-core và Lighthouse được cài một lần vào `workspaces/_bench/tools/`. Phép đo lỗi thì bỏ trống và ghi vào mục
"Không đo được", không tính 0. Lighthouse không chấm được trang không có chữ hay ảnh (khối xám `fake`). Trang
không chạy được thì SSIM = 0. Vòng tốt nhất vẫn do thước đo Chroma chọn (đó là điều kiện dừng của hệ).

## Tập test (`bench/testset.json`)

57 trang chưa dùng để phát triển, chia 7 nhóm và 3 mức độ khó (đơn giản / vừa / phức tạp, theo số phần tử, chiều
cao, canvas/video; chốt trước khi chạy hệ nào). `clone/suite.json` là tập **phát triển**: số đo trên đó không dùng
làm kết quả báo cáo.

```sh
uv run python -m chromaswarm.bench --testset --models sonnet --baseline --runs 3 --max-cost 60
uv run python -m chromaswarm.bench --testset --difficulty simple --models fake --no-lighthouse   # thử miễn phí
```

Quy tắc:
- Commit hết trước khi chạy; báo cáo ghi mã commit và cảnh báo nếu còn thay đổi chưa commit.
- Không sửa Chroma theo các trang này. Trang nào đã bị xem để sửa code thì chuyển sang `suite.json` và bỏ khỏi tập.
- Trang đã có trong lịch sử Clone, workspace cũ hay test bị chặn (`testset.DEVELOPMENT_HOSTS`).
- Trang thật thay đổi theo thời gian: đọc một lần rồi giữ `workspaces/_bench/refs/`; đừng `--refresh-refs` giữa chừng.

## Mốc so sánh

- `fake`: khối xám đúng chiều cao từng section, **mức sàn**.
- `chroma-clone` (`--baseline`): **pipeline Clone hiện tại** (luật, không model) dựng tiếp từ **đúng bản đọc**
  dùng làm đề, nên id section khớp nhau. Trang dựng xong được chấm bằng cùng hàm. Đã đối chiếu: điểm bài đo
  trùng với phán quyết của chính pipeline (`pipeline_pct` trong `baseline.json`).

## Kết quả

Mỗi đợt chạy ghi vào `workspaces/_bench/runs/<thời gian>/`:
- `report.md`: xếp hạng, tổng hợp, khớp theo vòng, theo trang, tham khảo, lượt hỏng;
- `results.json`: toàn bộ số liệu, kể cả từng vòng;
- mỗi lượt có `round-N/` với câu trả lời, hai file code và ảnh so sánh.

`uv run python -m chromaswarm.bench --rerender <thư mục đợt chạy>` tạo lại báo cáo từ `results.json`.

## Giới hạn

- Đề có DESIGN.md với số đo cụ thể: bài đo xem model biến đề thiết kế thành code đúng tới đâu.
- Khớp DESIGN.md và Master QA là code của dự án, chưa được kiểm chứng độc lập; kết luận dựa vào thước đo độc lập
  và người chấm, kèm ảnh so sánh.
- SSIM so theo vị trí điểm ảnh: nội dung lệch xuống vài chục px bị trừ nặng, và chữ / ảnh bị thay kéo điểm mọi hệ
  xuống. Dùng để so các hệ với nhau, không đọc như "giống bao nhiêu phần trăm".
- Trang đề bài là trang thật và có thể thay đổi giữa các lần đọc. Đề được cache để mọi model thấy cùng một bản.
- Mỗi vòng sửa gửi lại toàn bộ code, nên chi phí tăng theo số vòng.
