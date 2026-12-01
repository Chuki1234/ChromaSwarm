# So sánh model: model tự viết code clone trang mẫu

Mục tiêu: có số liệu để chọn model cho bộ công cụ, dựa trên việc model nào biến một trang mẫu thành
code Next.js giống trang đó nhất. Mã nguồn ở `backend/chromaswarm/bench/`, test ở
`backend/tests/test_bench.py`.

```sh
cd backend
uv run python -m chromaswarm.bench --sites linear,kyoto-demo,paulgraham --runs 2 \
  --models sonnet,qwen-max,qwen-flash,fake --max-cost 8
```

## Vì sao đo "model tự viết code"

Trong pipeline Clone, bố cục, màu, chữ và khoảng cách do code đo rồi dựng lại. Model chỉ gọi tên vùng
đọc thiếu (`clone/sketch.py`) và viết chữ mẫu, nên đổi model trong pipeline gần như không đổi bản clone.
Bài đo này cho mỗi model tự viết trang để đo đúng năng lực của model.

## Đề bài (giống hệt cho mọi model)

- `refs.py` đọc trang mẫu **một lần, không dùng model**: chạy pipeline Clone theo luật tới B7 để lấy
  `design.json` và DESIGN.md, rồi chụp toàn trang ở khổ 1440, cắt ô cao 1600px (tối đa 10 ô). Kết quả
  được cache ở `workspaces/_bench/refs/<site>/`; `--refresh-refs` để đọc lại.
- Model nhận: các ô ảnh chụp, danh sách section theo thứ tự (id, tên, kiểu, y, chiều cao) và DESIGN.md.
- Yêu cầu (`codegen.SYSTEM`):
  - trả hai khối code `app/page.tsx` và `app/bench.css`;
  - mỗi section bọc trong `data-swarm-section="<id>"`;
  - ảnh dùng `/placeholder.svg`, chữ mẫu cùng độ dài (không chép chữ hay ảnh, CLAUDE.md quyết định 11);
  - chỉ import `react`, `next/link`, `next/font/google` và `./bench.css`.
- Thiết lập chung: temperature 0.2, reasoning tắt nếu model cho phép, tối đa 32k token ra (hoặc thấp hơn
  nếu model giới hạn), timeout 600s.
- Trang không chạy được (lỗi biên dịch, lỗi render, vi phạm luật code): gửi lỗi lại để sửa **đúng một lần**.
- Code do model viết chạy trên máy này (`next dev`), nên được kiểm tra trước khi chạy: chặn package lạ,
  `process`, `require`, `fetch`, `eval`, `import()`, và `url()` ra ngoài Google Fonts.

## Chấm điểm (code có sẵn, không model nào chấm)

| Chỉ số | Cách đo | Ghi chú |
|---|---|---|
| Khớp DESIGN.md (%) | `clone/conformance.check`: section, chiều cao, đệm, từng component (vị trí, rộng, cao, cỡ / độ đậm chữ, màu chữ, nền, bo góc), hiệu ứng | **Chỉ số chính** |
| Giống ảnh chụp (%) | `clone/sketch.compare_pixels`: ô có nội dung trên hai ảnh chụp, từng section | Chỉ số chính thứ hai |
| Độ giống toàn trang (/100) | `clone/fidelity.score`: cấu trúc, tỉ lệ chiều cao, độ dài, bề rộng, màu và cỡ chữ gốc | Dễ đạt điểm cao: khối xám đúng chiều cao đã đạt 87 trên `paulgraham` |
| Đủ section, đúng thứ tự | id `data-swarm-section` | |
| Qua Master QA (Clone) | `qa/master.run_master_qa(clone=True)` | Đo lỗi (tương phản, vùng bấm, tràn khung), không đo độ giống; trang trống cũng qua |
| Chạy được, cần sửa | trạng thái HTTP, lỗi trên trình duyệt | |
| Chi phí, token, thời gian | `usage` của OpenRouter | |

### Điểm tổng

Trọng số chốt ngày 2026-11-30, **trước khi** có kết quả của model nào (`report.WEIGHTS`):

| Thành phần | Trọng số |
|---|---:|
| Khớp DESIGN.md (%) | 50% |
| Giống ảnh chụp (%) | 30% |
| Chạy được (100 hoặc 0) | 10% |
| Qua Master QA (100 hoặc 0) | 10% |

Điểm tổng tính cho từng lượt, rồi lấy trung bình ± độ lệch theo model. Độ giống toàn trang không nằm
trong điểm tổng, vì khối xám đúng chiều cao đã đạt điểm cao, nên chỉ để tham khảo. Muốn đổi trọng số thì
ghi rõ ngày đổi và lý do, và không đổi sau khi đã xem kết quả của đợt đang so.

Trang không chạy được tính 0 ở các chỉ số giống. `fake` là model giả, không gọi API: mỗi section là một
khối xám đúng chiều cao đo được. Nó cho chạy khô miễn phí và là **mức sàn**: model nào không vượt xa
`fake` thì chưa thật sự clone được.

## Kết quả

Mỗi đợt chạy ghi vào `workspaces/_bench/runs/<thời gian>/`:
- `report.md`: tổng hợp từng model (trung bình ± độ lệch), theo từng trang, các lượt hỏng;
- `results.json`: toàn bộ số liệu;
- mỗi lượt có câu trả lời của model, hai file code, `original.png`, `clone.png` và `compare.jpg`.

`uv run python -m chromaswarm.bench --rerender <thư mục đợt chạy>` tạo lại `report.md` từ `results.json`,
không gọi model và không đo lại.

`BRIEF.md` trong `workspaces/_bench/refs/<site>/` là đề nguyên văn (phần hệ thống và phần chữ) gửi cho model.

## Giới hạn

- Đề có DESIGN.md với số đo cụ thể: bài đo xem model biến đề thiết kế thành code đúng tới đâu, không chỉ
  nhìn ảnh rồi đoán.
- Bộ chấm là code của chính dự án và chưa được kiểm chứng độc lập. Luôn xem kèm `compare.jpg`.
- 3 trang × 2 lượt chỉ là đợt thử. Muốn kết luận cần chạy đủ 10 trang của `clone/suite.json` × 3 lượt.
- Trang mẫu là trang thật, có thể thay đổi giữa lúc đọc thiết kế và lúc chụp ảnh. Đề được cache để mọi
  model thấy cùng một bản.
