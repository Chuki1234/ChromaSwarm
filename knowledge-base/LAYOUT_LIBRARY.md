# Kho 41 kiểu bố cục (Creative)

> File này được tạo từ `backend/chromaswarm/agents/layout_library.py` (một nguồn duy nhất). Sửa ở đó rồi chạy
> `cd backend && uv run python -m chromaswarm.agents.layout_library > ../knowledge-base/LAYOUT_LIBRARY.md`.
> Mỗi kiểu là quy luật bố cục chung, dựng bằng token và thành phần của ChromaSwarm; không sao chép giao diện
> của sản phẩm nào (tên như Linear, Notion, Apple chỉ để gọi phong cách).

Cách dùng: người dùng gọi tên kiểu (lời đầu tiên, câu hỏi bố cục ở B3, góp ý ở B7/B12) hoặc chọn từ gợi ý.
Không gọi tên thì không áp dụng kiểu nào; hệ thống không tự chọn thay.

## Gợi ý theo loại trang

- **ecommerce**: E-commerce, Bento Grid, Editorial, Full-screen Hero, Masonry
- **saas**: Linear-style, Bento Grid, AI Workspace, Dashboard Minimalism, Developer Console
- **booking**: Full-screen Hero, Split Screen, Organic / Fluid, Storytelling Scroll, Card-based
- **edtech**: Card-based, Notion-style, Bento Grid, Material Design, Split Screen
- **portfolio**: Portfolio Showcase, Studio Minimal, Swiss Grid, Typography First, Grid Magazine

## 1. SaaS Dashboard (`saas-dashboard`)

Thanh bên trái, dải chỉ số, các khung dữ liệu.

- **Hợp với:** Phần mềm quản lý, công cụ nội bộ, fintech.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự proof-strip → collection → feature-story → faq.
- Điều hướng nằm cố định bên trái, nội dung bên phải.
- Chỉ số quan trọng thành một hàng khung ngay đầu phần nội dung.
- Mỗi nhóm dữ liệu một khung viền mảnh, không đổ bóng.
- **Tránh:** Không dùng cho cửa hàng hoặc trang cần ảnh lớn kể chuyện.
- **Điện thoại:** Thanh bên thành thanh trên có nút menu; chỉ số hai cột.

## 2. Bento Grid (`bento-grid`)

Các ô lớn nhỏ ghép khít như hộp cơm.

- **Hợp với:** Giới thiệu sản phẩm, tính năng phần mềm, portfolio.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự collection → feature-story → proof-strip → faq.
- Một ô lớn dẫn đầu, các ô còn lại nhỏ hơn; mỗi ô nói đúng một ý.
- Khe giữa các ô bằng nhau, cùng một độ bo góc.
- Số liệu và lý do chọn cũng nằm trong ô, không chỉ sản phẩm.
- **Tránh:** Không chia mọi ô bằng nhau; khi đó chỉ là lưới thẻ.
- **Điện thoại:** Mỗi ô một hàng, ô dẫn đầu lên trên cùng.

## 3. Split Screen (`split-screen`)

Màn hình chia đôi: một nửa chữ, một nửa ảnh.

- **Hợp với:** Dịch vụ, thương hiệu có ảnh mạnh, đăng ký.
- **Nền tảng:** `visual-first`; mở đầu `split-7-5`.
- Hai nửa bằng nhau, ảnh chạy sát mép màn hình.
- Mỗi lần cuộn đổi bên ảnh để mắt có nhịp.
- Chữ canh giữa theo chiều dọc của ảnh.
- **Tránh:** Không để cả hai nửa đều nhiều chữ.
- **Điện thoại:** Ảnh trên, chữ dưới, vẫn đúng thứ tự đọc.

## 4. Card-based (`card-based`)

Mỗi nội dung là một thẻ riêng.

- **Hợp với:** Khóa học, dịch vụ, danh sách có ảnh.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự collection → proof-strip → feature-story → faq.
- Mọi thẻ dùng chung một kiểu viền, bo góc và lề trong.
- Cả thẻ cùng hàng cao bằng nhau, nút nằm cùng một đường.
- Một thẻ chỉ có một hành động.
- **Tránh:** Không lồng thẻ trong thẻ.
- **Điện thoại:** Một cột, thẻ rộng hết lề.

## 5. Floating Panels (`floating-panels`)

Các khung nổi tách rời trên nền.

- **Hợp với:** Ứng dụng, sản phẩm công nghệ, trang giới thiệu hiện đại.
- **Nền tảng:** `narrative`; mở đầu `hero-centered`.
- Mỗi phần là một khung bo góc tách khỏi mép trang.
- Nền trang tối hơn khung một bậc để khung nổi lên.
- Thanh menu cũng là một khung nổi.
- **Tránh:** Không đặt khung nổi trong khung nổi.
- **Điện thoại:** Khung sát lề 16px, khe giữa các khung nhỏ lại.

## 6. Swiss Grid (`swiss-grid`)

Lưới 12 cột rõ ràng, chữ căn trái, đường kẻ mảnh.

- **Hợp với:** Portfolio, tư vấn, kiến trúc, văn hóa.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`.
- Tiêu đề ở cột hẹp bên trái, nội dung ở cột rộng bên phải.
- Mọi phần mở bằng một đường kẻ đậm.
- Căn trái tuyệt đối, không căn giữa.
- **Tránh:** Không trang trí, không bo góc lớn.
- **Điện thoại:** Tiêu đề lên trên nội dung, đường kẻ giữ nguyên.

## 7. Editorial (`editorial`)

Như trang tạp chí: tiêu đề rất lớn, cột chữ hẹp.

- **Hợp với:** Thương hiệu thủ công, thời trang, ẩm thực, blog.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`; thứ tự feature-story → proof-strip → collection → faq.
- Tiêu đề chạy ngang trang, đoạn dẫn nằm cột hẹp.
- Ảnh khổ rộng xen giữa các đoạn chữ.
- Nhiều khoảng trắng, ít khung.
- **Tránh:** Không chia quá nhiều cột chữ nhỏ.
- **Điện thoại:** Một cột, tiêu đề vẫn lớn hơn hẳn phần chữ.

## 8. Asymmetric (`asymmetric`)

Lệch có chủ ý, khối lớn khối nhỏ so le.

- **Hợp với:** Thời trang, studio sáng tạo, portfolio.
- **Nền tảng:** `visual-first`; mở đầu `split-7-5`.
- Mỗi hàng có một khối rộng hơn hẳn khối kia.
- Các ô so le theo chiều dọc.
- Một trục căn trái chung giữ trang không rối.
- **Tránh:** Không lệch ở phần giá và biểu mẫu.
- **Điện thoại:** Bỏ so le, xếp một cột theo thứ tự đọc.

## 9. Monochrome (`monochrome`)

Chỉ đen, trắng và xám; ảnh đen trắng.

- **Hợp với:** Nhiếp ảnh, kiến trúc, thời trang cao cấp.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`.
- Mọi nút và liên kết dùng màu chữ, không dùng màu nhấn.
- Ảnh chuyển đen trắng, rê chuột hiện màu.
- Phân cấp bằng cỡ và độ đậm của chữ.
- **Tránh:** Không dùng khi màu sản phẩm quyết định việc mua.
- **Điện thoại:** Ảnh giữ đen trắng, không phụ thuộc rê chuột.

## 10. Typography First (`typography-first`)

Chữ là hình ảnh chính, rất ít ảnh.

- **Hợp với:** Agency, tư vấn, sự kiện, viết lách.
- **Nền tảng:** `narrative`; mở đầu `hero-text`; thứ tự feature-story → proof-strip → collection → faq.
- Một câu cỡ rất lớn chiếm màn hình đầu.
- Phần kể chuyện là danh sách tiêu đề lớn, không kèm ảnh.
- Đường kẻ mảnh tách các ý.
- **Tránh:** Không dùng khi khách cần nhìn sản phẩm trước khi mua.
- **Điện thoại:** Cỡ chữ co theo màn hình, không tách dòng giữa từ.

## 11. Parallax (`parallax`)

Ảnh trôi chậm hơn chữ khi cuộn.

- **Hợp với:** Du lịch, khách sạn, thương hiệu kể chuyện.
- **Nền tảng:** `visual-first`; mở đầu `hero-overlay`; thứ tự feature-story → proof-strip → collection → faq.
- Ảnh khổ cao, chạy hết chiều ngang khung.
- Biên độ trôi nhỏ để chữ luôn dễ đọc.
- Tắt hẳn khi người xem chọn giảm chuyển động.
- **Tránh:** Không trôi chữ và nút.
- **Điện thoại:** Giảm còn hiện dần; ảnh giữ đúng tỷ lệ.

## 12. Glassmorphism (`glassmorphism`)

Khung kính mờ trên ảnh và ánh sáng nhẹ.

- **Hợp với:** Ứng dụng, âm nhạc, công nghệ tiêu dùng.
- **Nền tảng:** `visual-first`; mở đầu `hero-overlay`; chất liệu `liquid-glass`.
- Phía sau kính phải có ảnh hoặc ánh sáng để kính có ý nghĩa.
- Chữ luôn nằm trên lớp kính đủ đục.
- Viền sáng mảnh thay cho đường kẻ.
- **Tránh:** Không chồng kính lên kính.
- **Điện thoại:** Giảm độ mờ; có bản đặc cho máy không hỗ trợ.

## 13. Neumorphism (`neumorphism`)

Khối mềm như nổi lên từ nền.

- **Hợp với:** Ứng dụng sức khỏe, đồng hồ, điều khiển thông minh.
- **Nền tảng:** `narrative`; mở đầu `hero-centered`.
- Khối cùng màu nền, nổi bằng hai bóng mềm ngược chiều.
- Nút và ô nhập vẫn có viền đủ tương phản (chuẩn WCAG 1.4.11).
- Chỉ dùng cho khung chứa, không dùng cho chữ.
- **Tránh:** Không để nút chỉ phân biệt bằng bóng.
- **Điện thoại:** Bóng nhỏ lại, lề trong giữ nguyên.

## 14. Horizontal Scroll (`horizontal-scroll`)

Trượt ngang qua từng khung.

- **Hợp với:** Portfolio, bộ sưu tập, dòng thời gian.
- **Nền tảng:** `visual-first`; mở đầu `hero-editorial`; thứ tự collection → feature-story → proof-strip → faq.
- Luôn lộ một phần khung kế tiếp để biết còn nội dung.
- Dừng đúng mép từng khung.
- Trang vẫn cuộn dọc bình thường; chỉ dải nội dung trượt ngang.
- **Tránh:** Không giấu giá, điều khoản hoặc nút mua trong dải trượt.
- **Điện thoại:** Vuốt ngang bằng tay, khung chiếm khoảng 4/5 màn hình.

## 15. 3D Immersive (`immersive-3d`)

Không gian 3D sau tiêu đề, khung nghiêng có chiều sâu.

- **Hợp với:** Công nghệ, game, sản phẩm điện tử.
- **Nền tảng:** `narrative`; mở đầu `hero-centered`.
- Cảnh 3D nằm sau tiêu đề, không che chữ.
- Khung ảnh nghiêng nhẹ theo phối cảnh, thẳng lại khi rê chuột.
- Không có WebGL thì trang vẫn đủ nội dung.
- **Tránh:** Không bắt khách chờ 3D tải xong mới đọc được.
- **Điện thoại:** Bỏ phối cảnh, cảnh 3D nhẹ hơn.

## 16. Notion-style (`notion-style`)

Như một trang tài liệu: một cột, gọn, có thanh bên.

- **Hợp với:** Tài liệu, ghi chú, sản phẩm năng suất, blog.
- **Nền tảng:** `narrative`; mở đầu `hero-text`; thứ tự feature-story → proof-strip → collection → faq.
- Một cột chữ hẹp, dòng ngắn dễ đọc.
- Thanh bên nhạt màu chứa mục lục.
- Khối nội dung phân bằng khoảng trắng và đường kẻ mảnh.
- **Tránh:** Không chèn dải màu lớn.
- **Điện thoại:** Thanh bên thành menu, một cột giữ nguyên.

## 17. Linear-style (`linear-style`)

Chuẩn xác, khung nối liền bằng đường kẻ 1px, ánh sáng nhẹ.

- **Hợp với:** SaaS, công cụ lập trình, sản phẩm kỹ thuật.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`.
- Tiêu đề lớn, chữ chặt, đoạn dẫn và nút nằm một hàng.
- Các ô dính nhau, ngăn bằng đường kẻ 1px.
- Một quầng sáng rất nhẹ theo màu thương hiệu ở đầu trang.
- **Tránh:** Không dùng bóng đổ nặng hay nhiều màu.
- **Điện thoại:** Các ô xếp dọc, vẫn ngăn bằng đường kẻ.

## 18. Developer Console (`developer-console`)

Như cửa sổ dòng lệnh: khung, dấu nhắc, số dòng.

- **Hợp với:** API, công cụ lập trình, hạ tầng, an ninh mạng.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`.
- Khung có thanh tiêu đề như cửa sổ ứng dụng.
- Tiêu đề phần mở bằng dấu nhắc lệnh.
- Danh sách đánh số dòng.
- **Tránh:** Không bắt người không biết kỹ thuật đọc lệnh.
- **Điện thoại:** Khung hết lề, số dòng giữ nguyên.

## 19. E-commerce (`e-commerce`)

Sản phẩm hiện ngay, giá và nút mua rõ.

- **Hợp với:** Cửa hàng trực tuyến.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự collection → proof-strip → feature-story → faq; collection dựng như products.
- Phần mở đầu thấp để sản phẩm lọt vào màn hình đầu.
- Lưới bốn cột, ảnh cùng tỷ lệ, giá nằm cùng một đường.
- Lý do yên tâm mua nằm ngay dưới sản phẩm.
- **Tránh:** Không để khách cuộn quá hai màn hình mới thấy giá.
- **Điện thoại:** Hai cột sản phẩm, nút đủ lớn để bấm.

## 20. AI Workspace (`ai-workspace`)

Thanh bên, một khung trung tâm như ô trò chuyện.

- **Hợp với:** Sản phẩm AI, trợ lý, công cụ sáng tạo.
- **Nền tảng:** `narrative`; mở đầu `hero-centered`; thứ tự proof-strip → collection → feature-story → faq.
- Khung chính ở giữa, rộng vừa phải, là nơi mắt dừng đầu tiên.
- Gợi ý xếp thành hàng khung nhỏ ngay dưới.
- Thanh bên trái yên tĩnh, không tranh chú ý.
- **Tránh:** Không dùng hiệu ứng lấp lánh để nói “đây là AI”.
- **Điện thoại:** Thanh bên thành menu; khung chính hết lề.

## 21. Dashboard Minimalism (`dashboard-minimalism`)

Ít khung, số lớn, nhiều khoảng trắng.

- **Hợp với:** Tài chính cá nhân, sức khỏe, báo cáo gọn.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`; thứ tự proof-strip → collection → feature-story → faq.
- Số là nhân vật chính, nhãn nhỏ và nhạt.
- Không viền khung; ngăn bằng khoảng trắng và một đường kẻ.
- Mỗi màn hình tối đa bốn số.
- **Tránh:** Không dùng khi người xem cần nhiều dữ liệu cùng lúc.
- **Điện thoại:** Hai số mỗi hàng.

## 22. Brutalist Web (`brutalist`)

Thô, thẳng, viền dày, không trang trí.

- **Hợp với:** Nghệ thuật, sự kiện, studio, thương hiệu gai góc.
- **Nền tảng:** `catalog`; mở đầu `hero-editorial`; thứ tự collection → feature-story → proof-strip → faq.
- Lưới lộ rõ bằng viền dày, không bo góc, không bóng.
- Chữ in hoa rất lớn.
- Ảnh đặt nguyên khối, không hiệu ứng mềm.
- **Tránh:** Không dùng cho y tế, tài chính hoặc khách lớn tuổi.
- **Điện thoại:** Ô xếp dọc, viền dày giữ nguyên.

## 23. Neo-brutalism (`neo-brutalism`)

Viền đậm, bóng cứng, mảng màu vui.

- **Hợp với:** Sản phẩm cho người trẻ, giáo dục, công cụ sáng tạo.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự collection → feature-story → proof-strip → faq; chất liệu `brutal`.
- Viền 2px và bóng lệch cứng cho mọi khối bấm được.
- Một mảng màu nhấn lớn duy nhất.
- Bố cục vẫn theo lưới để dễ đọc.
- **Tránh:** Không rải nhiều màu mạnh cùng lúc.
- **Điện thoại:** Bóng lệch nhỏ lại để không tràn lề.

## 24. Material Design (`material-design`)

Bề mặt phân tầng, khung sắc độ nhạt theo màu thương hiệu.

- **Hợp với:** Ứng dụng, dịch vụ công, giáo dục.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`.
- Khung tô sắc độ rất nhạt của màu thương hiệu.
- Độ nổi thể hiện thứ bậc: càng quan trọng càng nổi.
- Nút bo tròn, vùng bấm ít nhất 48px.
- **Tránh:** Không dùng nhiều độ nổi trên cùng một hàng.
- **Điện thoại:** Một cột, thanh trên cố định.

## 25. Apple-style Minimalism (`apple-minimalism`)

Một sản phẩm, tiêu đề giữa, ô ảnh lớn bo tròn.

- **Hợp với:** Sản phẩm đơn lẻ, thiết bị, mỹ phẩm cao cấp.
- **Nền tảng:** `visual-first`; mở đầu `hero-centered`; thứ tự feature-story → proof-strip → collection → faq.
- Mỗi màn hình một ý, một ảnh lớn.
- Ô ảnh nền nhạt ghép đôi.
- Chữ ngắn, rất ít màu.
- **Tránh:** Không căn giữa đoạn dài hơn hai dòng.
- **Điện thoại:** Ô ảnh xếp dọc, tiêu đề căn trái.

## 26. Grid Magazine (`grid-magazine`)

Một bài lớn dẫn đầu, các bài nhỏ xếp cột bên.

- **Hợp với:** Tin tức, blog, ẩm thực, văn hóa.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`; thứ tự collection → feature-story → proof-strip → faq.
- Một nội dung chính lớn gấp đôi phần còn lại.
- Cột phụ là ảnh nhỏ kèm chữ.
- Đường kẻ dọc ngăn các cột.
- **Tránh:** Không để nhiều nội dung cùng cỡ cạnh tranh nhau.
- **Điện thoại:** Bài chính trước, các bài nhỏ dạng hàng.

## 27. Masonry (`masonry`)

Ảnh cao thấp khác nhau xếp so le như tường gạch.

- **Hợp với:** Ảnh, cảm hứng, thời trang, tranh.
- **Nền tảng:** `visual-first`; mở đầu `hero-editorial`; thứ tự collection → feature-story → proof-strip → faq.
- Giữ tỷ lệ riêng của từng ảnh.
- Khe dọc và ngang bằng nhau.
- Chú thích ngắn nằm ngay dưới ảnh.
- **Tránh:** Không dùng khi cần so sánh giá giữa các món.
- **Điện thoại:** Một cột, ảnh giữ tỷ lệ.

## 28. Full-screen Hero (`fullscreen-hero`)

Ảnh tràn màn hình đầu, chữ nằm trên ảnh.

- **Hợp với:** Nhà hàng, khách sạn, du lịch, thời trang.
- **Nền tảng:** `visual-first`; mở đầu `hero-overlay`.
- Ảnh đầu cao bằng màn hình, có lớp tối để chữ đọc được.
- Một tiêu đề, một nút chính.
- Phần sau bắt đầu ngay khi cuộn.
- **Tránh:** Không dùng ảnh mờ hoặc có chữ sẵn.
- **Điện thoại:** Cao theo màn hình thật, chữ ở nửa dưới.

## 29. Sidebar Navigation (`sidebar-navigation`)

Menu cố định bên trái suốt trang.

- **Hợp với:** Portfolio, tài liệu, thương hiệu nhỏ nhiều mục.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`.
- Menu luôn thấy, đứng yên khi cuộn.
- Logo trên cùng, liên kết bên dưới.
- Nội dung dùng hết phần còn lại.
- **Tránh:** Không dùng khi menu có quá nhiều tầng.
- **Điện thoại:** Thành thanh trên có nút menu.

## 30. Command Center (`command-center`)

Phòng điều hành: nhiều khung dữ liệu khít nhau.

- **Hợp với:** Vận hành, logistics, an ninh, giám sát.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự proof-strip → collection → feature-story → faq.
- Số liệu lên ngay dưới phần mở đầu.
- Khung khít nhau, ngăn bằng đường kẻ, ít khoảng trống.
- Số căn thẳng cột, cùng độ rộng chữ số.
- **Tránh:** Không dùng cho khách lần đầu cần được dẫn dắt.
- **Điện thoại:** Khung xếp dọc, số liệu hai cột.

## 31. Multi-column Workspace (`multi-column`)

Nhiều cột làm việc song song.

- **Hợp với:** Công cụ làm việc, email, quản lý dự án.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`.
- Các cột cùng chiều cao, ngăn bằng đường kẻ dọc.
- Mỗi cột một việc, đọc từ trái sang phải.
- Câu hỏi thường gặp cũng chia cột.
- **Tránh:** Không quá bốn cột.
- **Điện thoại:** Xếp dọc theo thứ tự trái sang phải.

## 32. Asymmetric Split Grid (`asymmetric-split`)

Chia lệch 8/4 rồi đảo bên.

- **Hợp với:** Kiến trúc, nội thất, thương hiệu cao cấp.
- **Nền tảng:** `visual-first`; mở đầu `split-7-5`.
- Mỗi hàng chia hai phần lệch, hàng sau đảo lại.
- Các phần nối liền bằng đường kẻ.
- Phần rộng luôn chứa ảnh hoặc ý chính.
- **Tránh:** Không chia lệch khi hai bên quan trọng như nhau.
- **Điện thoại:** Phần rộng trước, phần hẹp sau.

## 33. Layered UI (`layered-ui`)

Các lớp chồng nhẹ lên nhau tạo chiều sâu.

- **Hợp với:** Ứng dụng, sản phẩm công nghệ, thương hiệu trẻ.
- **Nền tảng:** `visual-first`; mở đầu `split-7-5`.
- Khung chữ chồng nhẹ lên mép ảnh.
- Phần sau trượt đè lên phần trước bằng góc bo.
- Lớp trên luôn đặc để chữ dễ đọc.
- **Tránh:** Không chồng chữ lên chữ.
- **Điện thoại:** Bỏ chồng ảnh, giữ góc bo giữa các phần.

## 34. Glass Panel Dashboard (`glass-dashboard`)

Bảng điều khiển bằng khung kính mờ.

- **Hợp với:** Nhà thông minh, tài chính, phân tích.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự proof-strip → collection → feature-story → faq; chất liệu `liquid-glass`.
- Thanh bên và chỉ số là khung kính.
- Ánh sáng nền rất nhẹ theo màu thương hiệu.
- Số liệu luôn trên nền đủ đục.
- **Tránh:** Không đặt bảng nhiều hàng trên kính trong.
- **Điện thoại:** Khung kính xếp dọc, thanh bên thành thanh trên.

## 35. Data-dense Dashboard (`data-dense`)

Nhiều dữ liệu, hàng sát nhau, gần như bảng.

- **Hợp với:** Giao dịch, phân tích, kho vận.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự proof-strip → collection → feature-story → faq.
- Mục xếp thành hàng: ảnh nhỏ, tên, số.
- Khoảng cách theo bậc nhỏ nhất của thang nhưng vùng bấm vẫn 48px.
- Hai cột danh sách trên màn hình rộng.
- **Tránh:** Không dùng cho trang bán cảm xúc.
- **Điện thoại:** Một cột hàng, giá nằm bên phải.

## 36. Marketplace (`marketplace`)

Chợ: lọc nhanh, nhiều món, mua ngay.

- **Hợp với:** Sàn nhiều người bán, đặt món, thuê đồ.
- **Nền tảng:** `catalog`; mở đầu `split-7-5`; thứ tự collection → proof-strip → feature-story → faq; collection dựng như products.
- Mở đầu thấp như một dải, sản phẩm chiếm phần lớn trang.
- Thẻ có khung để phân biệt nhiều người bán.
- Bộ lọc nằm ngay trên lưới.
- **Tránh:** Không bỏ trống lưới khi ít món.
- **Điện thoại:** Một cột, bộ lọc kéo ngang.

## 37. Portfolio Showcase (`portfolio-showcase`)

Tác phẩm lớn lên đầu, chữ rất ít.

- **Hợp với:** Nhà thiết kế, nhiếp ảnh, kiến trúc, studio.
- **Nền tảng:** `visual-first`; mở đầu `hero-editorial`; thứ tự collection → feature-story → proof-strip → faq.
- Tác phẩm xuất hiện ngay sau câu giới thiệu.
- Hai cột ảnh lớn so le.
- Tên và năm nhỏ, nằm dưới ảnh.
- **Tránh:** Không giấu tác phẩm sau phần giới thiệu dài.
- **Điện thoại:** Một ảnh mỗi hàng, hết lề.

## 38. Storytelling Scroll (`storytelling-scroll`)

Cuộn tới đâu kể tới đó, mỗi chương một màn hình.

- **Hợp với:** Thương hiệu có câu chuyện, chiến dịch, phi lợi nhuận.
- **Nền tảng:** `narrative`; mở đầu `hero-overlay`; thứ tự feature-story → proof-strip → collection → faq.
- Mỗi chương cao gần một màn hình, đánh số.
- Ảnh đứng yên trong lúc chữ trôi qua.
- Kết bằng đúng một lời mời.
- **Tránh:** Không dùng khi khách chỉ cần giá và nút mua.
- **Điện thoại:** Chương xếp dọc, ảnh trước chữ.

## 39. Dark Luxury (`dark-luxury`)

Tối, sang, đường chỉ mảnh màu thương hiệu.

- **Hợp với:** Trang sức, rượu, nước hoa, khách sạn cao cấp.
- **Nền tảng:** `visual-first`; mở đầu `hero-overlay`; thứ tự feature-story → proof-strip → collection → faq.
- Hợp nhất với tông nền tối.
- Đường chỉ mảnh màu thương hiệu thay cho khung.
- Khoảng trắng rộng, ảnh lớn, chữ thưa.
- **Tránh:** Không dùng nhiều màu nhấn.
- **Điện thoại:** Giữ khoảng trắng, ảnh hết lề.

## 40. Organic / Fluid (`organic-fluid`)

Đường cong mềm, ảnh bo tự nhiên.

- **Hợp với:** Spa, thực phẩm sạch, trẻ em, sức khỏe.
- **Nền tảng:** `narrative`; mở đầu `split-7-5`.
- Ảnh bo cong không đều như viên sỏi.
- Các phần nối nhau bằng mép cong.
- Không dùng góc vuông sắc.
- **Tránh:** Không uốn cong khung chữ dài.
- **Điện thoại:** Giữ ảnh cong, mép phần cong nhẹ hơn.

## 41. Studio Minimal (`studio-minimal`)

Tối giản kiểu studio thiết kế: nhãn nhỏ bên trái, nội dung bên phải, một màu nhấn.

- **Hợp với:** Agency, studio thiết kế, portfolio, tư vấn, phần mềm.
- **Nền tảng:** `narrative`; mở đầu `hero-editorial`; thứ tự collection → feature-story → proof-strip → faq; collection dựng như work, bestsellers dựng như work.
- Một kiểu chữ cho cả trang; tiêu đề lớn, chữ khít, không đậm quá.
- Mỗi phần mở bằng một nhãn nhỏ màu xám ở cột trái, nội dung bắt đầu từ giữa trang.
- Nền một màu, khoảng trắng rộng thay cho dải nền xen kẽ.
- Màu nhấn chỉ đặt ở chỗ muốn khách bấm: khối lời mời cuối trang và nút chính.
- Câu giới thiệu hai tông: ý chính đậm, phần giải thích xám.
- Tác phẩm / sản phẩm là một danh sách tên lớn; rê chuột hay chạm vào tên nào thì ảnh lớn bên cạnh đổi theo.
- Giao diện sản phẩm đặt trong khung thiết bị viền tối.
- Chân trang kết bằng tên thương hiệu rất lớn chạy hết chiều ngang.
- **Tránh:** Không thêm màu nhấn thứ hai, không đổ bóng, không khung lồng khung.
- **Điện thoại:** Nhãn lên trên nội dung, số liệu xếp hai cột, tên ở chân trang vẫn hết chiều ngang.
