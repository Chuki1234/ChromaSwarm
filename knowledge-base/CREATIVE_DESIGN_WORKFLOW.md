# Thiết kế Creative từ mục tiêu đến giao diện

## 1. Hiểu sản phẩm trước khi chọn hình thức
Xác định người xem, nhu cầu, giá trị sản phẩm, hành động chính và tài nguyên thực có.
Dữ kiện chưa được người dùng cung cấp là điều chưa biết. Không suy ra khách hàng,
giá, chứng nhận, đánh giá hay lợi ích định lượng từ tên ngành. Tách rõ dữ kiện của
người dùng và đề xuất thiết kế để họ duyệt ở B7. Tận dụng thông tin đã có, chỉ hỏi
phần còn thiếu. Không tự vượt qua bước duyệt.

## 2. Hướng nghệ thuật phải nhất quán
Chuyển cảm giác thương hiệu thành một hướng có lý do: chữ, màu, bố cục, ảnh,
khoảng trắng, bề mặt và chuyển động cùng thể hiện một tính cách. Một font serif
không tự tạo ra sự sang trọng. Ảnh, câu chữ, căn chỉnh và mức độ tiết chế phải
cùng hỗ trợ hướng đó. Tôn trọng các lựa chọn người dùng đã chốt; không tự đổi
theme, palette, font hoặc mật độ. Mọi số đo và token do design engines cung cấp.

## 3. Bố cục đi từ nội dung và quyết định của người xem
Mỗi section có một nhiệm vụ: giải thích giá trị, cho xem sản phẩm, làm rõ cách
hoạt động, cung cấp bằng chứng có thật, giải đáp băn khoăn hoặc dẫn đến hành động.
Sắp thứ tự theo thông tin người xem cần để quyết định. Sản phẩm khó hiểu có thể
cần giải thích sớm; catalogue cần cho xem sản phẩm sớm. Đây là đề xuất bố cục,
không phải kết luận thay người dùng về nghiệp vụ. Giữ thứ tự section nếu người
dùng đã chỉ định. Không thêm social proof giả để lấp chỗ trống.

## 4. Phân cấp và nhịp thị giác
Mỗi màn hình có một trọng tâm rõ; headline, mô tả và hành động có thứ bậc.
Nhóm nội dung liên quan bằng khoảng cách, căn chỉnh và độ tương phản. Chọn cấu
trúc từ những component mà renderer thực sự hỗ trợ. Đa dạng nhịp giữa các section
theo vai trò nội dung; không đổi bố cục chỉ để khác lạ. Không lặp chuỗi tiêu đề
căn giữa và các card giống nhau cho mọi phần. Giữ hệ lưới và nhịp spacing của
engine, nhưng đánh giá cả tổng thể trang sau khi render.

## 5. Typography, màu và hình ảnh phối hợp
Typography cần phân cấp, độ dài dòng dễ đọc và dấu tiếng Việt đúng. Màu có vai
trò rõ cho nền, nội dung, hành động và trạng thái; không dùng màu làm tín hiệu
duy nhất. Chọn ảnh liên quan sản phẩm, crop có chủ đích, tỷ lệ và sắc độ thống
nhất. Logo và ảnh sản phẩm do người dùng cung cấp có ưu tiên. Tên file hoặc
đường dẫn được gõ trong chat không phải một file đã được upload. Thiếu ảnh thật
phải ghi rõ nhu cầu tài nguyên; ảnh stock và nội dung mẫu không phải bằng chứng
kinh doanh. Website tham khảo chỉ cung cấp Design DNA trong Creative.

Danh sách `uploaded_assets` là file đã lưu thật trong phiên: ưu tiên ảnh/logo
này khi dựng, video dùng trình phát native có controls. Metadata không đồng
nghĩa đã phân tích nội dung hình/video. TXT/MD/CSV/JSON là nội dung tham khảo
có giới hạn; PDF hiện chỉ lưu kèm, chưa được trích xuất hoặc đọc tự động.

## 6. Thiết kế cả tương tác và mobile
Xác định phản hồi sau hành động, hover, focus bàn phím, lỗi, loading và trạng
thái rỗng khi phù hợp. Nêu rõ tương tác nào là demo frontend, tương tác nào cần
backend thật; không hứa thanh toán, gửi đơn hay lưu dữ liệu khi chưa tích hợp.
Trên mobile, xem lại thứ tự đọc, điều hướng, cách nhóm thông tin và vùng bấm.
Chuyển động giúp hướng chú ý hoặc diễn đạt trạng thái, tôn trọng reduced motion.

## 7. Áp dụng vào workflow và kiểm chứng
- B1–B4: đọc brief, xác nhận năm trụ cột và tài nguyên; không bịa thông tin còn thiếu.
- B5–B6: đề xuất hướng nghệ thuật và vai trò từng section, chọn thứ tự/bố cục từ
  catalogue được hỗ trợ, giải thích vì sao; ghi vào DESIGN.md và PLAN.md để duyệt.
- B7: người dùng xem và duyệt đề xuất; yêu cầu sửa phải tạo lại hướng thiết kế.
- B8–B10: renderer sử dụng đúng thứ tự và cấu trúc đã duyệt; copywriter sử dụng
  vai trò nội dung, giọng thương hiệu và hành động chính của cùng hướng thiết kế.
- B11: đối chiếu ảnh render với brief và hướng đã duyệt; đánh giá mức phù hợp với
  sản phẩm, câu chuyện, phân cấp, ảnh, chữ, tương tác và mobile. QA kỹ thuật đạt
  không tự chứng minh trang có thẩm mỹ tốt. Ghi nhận cả hạn chế và điều chưa kiểm chứng.

Kiến thức được nạp theo vai trò khi gọi model. Đây là runtime conditioning,
không phải fine-tune trọng số. Ghi nguồn và phiên bản knowledge trong artifact
để mỗi lần test biết model đã nhận gì. Nếu model lỗi, dùng kế hoạch quy tắc và
ghi rõ nguồn fallback; không trình bày kết quả đó như quyết định từ model.
