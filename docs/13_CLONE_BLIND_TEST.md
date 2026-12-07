# Chấm mù Clone: quy trình cho người tổ chức

**Người chấm không được đọc file này.** Phiếu phát cho người chấm:
[`clone-blind-test/phieu_cham_mu_clone.docx`](clone-blind-test/phieu_cham_mu_clone.docx) (mỗi trang gốc một bản).

## 1. Câu hỏi cần trả lời

> Với cùng một trang gốc, Chroma Clone có cho bản dựng giống giao diện hơn Claude Design và ChatGPT không?

> Chroma Clone có làm được nhiều hơn việc bấm Ctrl+S lưu trang không?

Đây là so sánh **ba công cụ và một bản đối chứng** (trang lưu bằng Ctrl+S), không phải so sánh model. Bài này không chứng minh được "model đang dùng cho Chroma
là tốt nhất". Kết quả có thể là Chroma thắng, thua hoặc chưa rõ; cả ba đều phải báo cáo.

## 2. Điều phải công bố cùng kết quả

- **Đầu vào khác nhau.** Chroma đọc trang thật và lưu lại DOM, CSS, script, ảnh của trang đó
  (`clone/source.py`, từ commit `78acde0`). Claude Design và ChatGPT viết code từ ảnh chụp và link. Chroma thắng về độ
  giống thì phần lớn là nhờ cách làm này, không nhờ model. Bản đối chứng Ctrl+S cho biết riêng việc lưu trang đã đạt
  tới đâu.
- **Số liệu đo model đã có** (đợt `20261201-115505`, trước khi có chép nguồn; 8 lượt mà cả ba model đều chạy,
  4 trang; mức khớp DESIGN.md): Qwen Max 82,0% · Sonnet 5.5 64,8% · Qwen Flash 53,3%. Chưa lượt nào đạt 100%.
  Qwen Flash là model đang cấu hình trong `backend/.env`.
- **Bản quyền.** Chép nguyên chữ, ảnh, logo của trang người khác trái với quyết định 11 trong `CLAUDE.md`. Chỉ dùng
  trang của nhóm hoặc trang được phép chép, và không đăng bản dựng công khai.

## 3. Đề thi: 12 trang, chốt trước khi chạy

Nhờ một người không làm Chroma chọn. Không dùng trang trong `clone/suite.json` hay trang đã từng dùng để sửa Clone.

| Loại trang | Trang 1 | Trang 2 |
|---|---|---|
| Trang chữ đơn giản | | |
| Landing giới thiệu sản phẩm | | |
| Nền tối, nhiều hiệu ứng | | |
| Cửa hàng, lưới sản phẩm | | |
| Có tab, mục xổ, băng chuyền | | |
| Có 3D hoặc canvas | | |

## 4. Cách chạy

- Mỗi công cụ, và cả bản đối chứng, chạy **một lần** mỗi trang và lấy kết quả đầu tiên. Không chọn lại, không sửa tay. Hỏng thì tính 0.
- **Chroma Clone:** dán link, duyệt ở B7, không gửi góp ý.
- **Claude Design và ChatGPT:** đính kèm ảnh chụp toàn trang (1440px và 390px), gửi đúng câu sau:

  > Dựng lại giao diện trang web tại <link> (ảnh chụp bản máy tính và điện thoại đính kèm) thành một trang web chạy
  > được, giống bản gốc nhất có thể về bố cục, màu sắc, phông chữ, khoảng cách, tương tác và chuyển động. Trả về mã
  > đầy đủ.

  Sau đó được gửi thêm tối đa hai lần, đúng câu: "So lại với ảnh gốc và sửa những chỗ còn khác."
- **Đối chứng Ctrl+S:** mở trang gốc trong Chrome, cửa sổ rộng 1440px, đợi tải xong, cuộn tới cuối rồi lên đầu để
  ảnh tải đủ. Bấm Cmd+S hoặc Ctrl+S, chọn kiểu "Webpage, Complete". Không đổi tên, không sửa file. Phục vụ thư mục đó
  bằng script dưới đây (server tĩnh thông thường làm bản lưu mất phông chữ):

  ```bash
  python3 docs/clone-blind-test/serve_ctrl_s.py <thư-mục-đã-lưu> 8801
  ```

- **Ảnh chụp làm đề** phải chụp khi trang đã về hẳn đầu trang. Trang cuộn mượt dễ làm thanh menu lọt vào giữa ảnh,
  xem lại ảnh trước khi gửi.
- **Thế nào là hỏng:** không mở được hoặc trắng trang. Công cụ báo lỗi nhưng trang vẫn mở được thì chấm đúng như nó
  đang có.
- Ghi lại ngày chạy, tên model và phiên bản mà từng công cụ hiển thị.

## 5. Che mù

- Gán A, B, C, D ngẫu nhiên **riêng cho từng trang**. Lệnh tạo bảng khóa (giữ riêng, chỉ mở sau khi thu đủ phiếu):

  ```bash
  python3 -c "import random; [print(n, random.sample(['chroma','claude-design','chatgpt','ctrl-s'], 4)) for n in range(1, 13)]"
  ```

- Chạy cả bốn bản trên cùng một máy, cổng đặt theo chữ: A = 8801, B = 8802, C = 8803, D = 8804 (đổi số cổng
  trong lệnh ở mục 4 cho khớp). Bỏ mọi dấu hiệu nhận ra công cụ: huy hiệu dev của Next.js,
  lớp con trỏ của Chroma, nhãn "made with…", tên thư mục.
- **5 người chấm** không tham gia làm Chroma, cùng 5 người chấm đủ 12 trang (60 phiếu). Số lẻ nên trang nào cũng có
  bên được đa số chọn. Người làm Chroma nhận ra bản của mình, nên phiếu của họ nếu có thì báo riêng.
- Giới hạn còn lại: bản giữ nguyên chữ và ảnh gốc có thể bị người chấm nhận ra.

## 6. Điểm chi tiết của 21 câu (để giải thích, không phải kết luận chính)

Các câu hỏi và trọng số do nhóm tự đặt, **chưa được kiểm định**. Dùng chúng để chỉ ra hơn hay kém ở đâu, không giới
thiệu như một thang đo chuẩn.

- Điểm một nhóm = tổng điểm / (2 × số câu không ghi N) × trọng số của nhóm.
- Trọng số: bố cục 30, kiểu dáng 30, ảnh 10, thao tác 15, điện thoại 10, lỗi 5. Nhóm nào toàn N thì bỏ nhóm đó và
  quy tổng còn lại về thang 100.
- Điểm một bản ở một trang = trung bình các người chấm.

## 7. Luật kết luận (chốt trước, không đổi sau khi xem kết quả)

### Kết luận chính: xếp hạng, với Claude Design và ChatGPT

Dùng câu xếp hạng ở **đầu phiếu**, người chấm làm trước khi thấy 21 câu chi tiết.

- Mỗi trang, so Chroma với công cụ X: ai được **ít nhất 3/5 người** xếp trên thì thắng trang đó.
- Bản hỏng xếp cuối. Cả hai cùng hỏng thì trang đó không bên nào thắng.
- Chỉ được nói "Chroma giống bản gốc hơn X" khi thắng X ở **ít nhất 10/12 trang** (nếu hai bên ngang nhau thì xác suất
  tình cờ lệch cỡ này khoảng 4%). Muốn nói "hơn cả hai" thì phải đạt ngưỡng này với từng công cụ.

### Kết luận riêng: với bản đối chứng Ctrl+S

Về hình, áp dụng luật xếp hạng ở trên (bản lưu có thể thiếu ảnh nền do CSS gọi tới). Về hành vi, xét **ba nhóm thao
tác, điện thoại, lỗi** (30 điểm) ở mục 6. Chỉ được nói "Chroma làm được hơn việc lưu trang" khi đủ cả ba:

1. điểm trung bình ba nhóm này cao hơn;
2. thắng ở ít nhất 10/12 trang trên ba nhóm này (hòa điểm không tính là thắng);
3. điểm tổng trung bình không thấp hơn.

Kết luận này dựa trên thang chưa kiểm định nên **yếu hơn** kết luận chính, phải ghi rõ khi công bố.

### Báo cáo

Không đủ ngưỡng thì ghi "chưa đủ bằng chứng". Luôn báo thêm: số người chọn ở từng trang, điểm chi tiết theo từng loại
trang (kể cả loại Chroma thua), và chỗ điểm chi tiết trái ngược với xếp hạng nếu có.

Trước đợt chính, chấm thử 2 trang ngoài đề để sửa câu mơ hồ trong phiếu. Sau đó khóa phiếu.

## 8. Số đo phụ (người tổ chức ghi, không cộng vào điểm)

| Chỉ số | Chroma | Claude Design | ChatGPT | Ctrl+S |
|---|---|---|---|---|
| Thời gian mỗi trang | | | | |
| Chi phí mỗi trang | | | | |
| Số lần người dùng phải thao tác | | | | |
| Build production được (`npm run build` hoặc tương đương) | | | | |
| Đổi tiêu đề chính phải sửa mấy chỗ | | | | |
| Mã chia thành thành phần, hay một khối HTML | | | | |

## 9. Cơ sở phương pháp

- **So sánh mù do người chấm là kết luận chính.** [Design2Code](https://arxiv.org/pdf/2403.03163) (NAACL 2025) hỏi
  người chấm trong hai bản, bản nào giống trang gốc hơn, 5 người mỗi cặp, lấy đa số. [UI-Bench](https://arxiv.org/pdf/2508.20410)
  (bản thảo, đang chờ bình duyệt) so các công cụ bằng lựa chọn từng cặp, ẩn tên, trộn vị trí, bắt xem hết trang.
- **Chỗ mình làm khác:** người chấm xếp hạng bốn bản một lượt thay vì chọn từng cặp; 12 trang là cỡ mẫu nhỏ; ngưỡng
  10/12 là do nhóm chọn.
- **Có thể thêm điểm máy** theo Design2Code (khớp khối, vị trí, màu, độ giống ảnh CLIP). Chưa cài trong dự án. Các
  điểm này chỉ đo trang tĩnh, không đo thao tác hay chuyển động.
