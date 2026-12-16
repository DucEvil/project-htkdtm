# Kế hoạch thực hiện và đánh giá

Kế hoạch dự kiến 8 tuần, tính từ ngày bắt đầu được giảng viên chấp thuận. Đây là phân rã công việc từ đề cương, chưa phải nhật ký hoàn thành. Phân công theo tên tại [danhsachnhom.md](../danhsachnhom.md) cần nhóm xác nhận.

## 1. Các mốc thực hiện

| Tuần | Công việc | Đầu ra và điều kiện chuyển bước |
| :-: | :--- | :--- |
| 1 | Xác định phạm vi, vai trò và các tình huống đặt món | Yêu cầu ưu tiên, câu hỏi nghiên cứu và kịch bản mô phỏng |
| 2 | Làm sạch ViFoodRec, chuẩn hóa món và thiết kế ERD, luồng sử dụng, giao diện và ca kiểm thử | Từ điển dữ liệu, khoảng 100 món chuẩn và kế hoạch tạo 20 quán với 200 mục thực đơn mô phỏng |
| 3 | Xác thực, phân quyền, quản lý quán và thực đơn | API ba vai trò, nhập được dữ liệu hợp lệ, chặn truy cập ngoài quyền |
| 4 | Giao diện, vị trí, giỏ hàng, đơn hàng và trạng thái | Chạy được đặt–xác nhận–hoàn tất và hủy/từ chối; gửi lặp không tạo đơn trùng |
| 5 | Hồ sơ khẩu vị, gợi ý theo nội dung, lọc, xếp hạng, đa dạng và giải thích | Có Top 5 và đối chứng trên cùng tập món đủ điều kiện; tham số được chọn bằng tập phát triển |
| 6 | Tạo sự kiện mô phỏng, chạy ETL, xây dựng bảng phân tích và dashboard | Đối soát với dữ liệu nguồn, cố định bộ dữ liệu và phiên bản mô hình trước khi so sánh |
| 7 | So sánh gợi ý cá nhân hóa với danh sách phổ biến, kiểm thử chức năng và hiệu năng | Báo cáo kết quả theo từng tiêu chí, chênh lệch giữa hai cách gợi ý và giới hạn của bộ mô phỏng |
| 8 | Kiểm thử lại, tài liệu cài đặt, báo cáo, slide và demo | Bộ bàn giao tái chạy được; nguồn dữ liệu rõ ràng và kết quả thực tế được báo cáo |

Nhóm chuẩn hóa dữ liệu món trước khi chốt mô hình, kiểm tra luồng ghi sự kiện trước khi đối soát BI và cố định thuật toán trước tuần 7.

## 2. Tiêu chí đánh giá dự kiến

| Nội dung | Cách đo | Mục tiêu |
| :--- | :--- | :--- |
| Chất lượng dữ liệu gợi ý | Kiểm tra trường bắt buộc, nhãn, tọa độ và trạng thái | 100% món đưa vào gợi ý có trường bắt buộc hợp lệ; thiếu thông tin bị chặn theo điều kiện |
| Độ khớp với hồ sơ mô phỏng | Precision@5 trung bình trên các hồ sơ có đủ 5 món ở cả hai danh sách | Ít nhất 0,60 và cao hơn đối chứng ít nhất 0,05 điểm tuyệt đối |
| Ràng buộc | 100 ca kiểm tra nguyên liệu, phạm vi phục vụ, trạng thái món/quán | Không vi phạm trong bộ ca thử |
| Giao dịch | 30 ca cốt lõi, gồm tạo/hủy/từ chối, gửi lặp, sai trạng thái và phân quyền | Toàn bộ ca cốt lõi đạt |
| Hiệu năng | Sau khi khởi động, gửi 100 yêu cầu với 10 phiên mô phỏng đồng thời và ghi cấu hình máy | p95 phản hồi gợi ý dưới 2 giây, không tính API bản đồ ngoài |
| BI | Đối soát 100 đơn mô phỏng và các sự kiện liên quan | Số đơn, trạng thái và lượt hiển thị khớp 100% với nguồn sau ETL |

Precision@5 bằng số món khớp quy tắc trong 5 gợi ý đầu chia cho 5. Báo cáo nêu tỷ lệ hồ sơ thiếu món, tính riêng Precision@k cho trường hợp có từ 1 đến 4 món và giải thích các trường hợp không có món.

## 3. So sánh trên dữ liệu mô phỏng

Từ `src/backend`, chạy `python -m scripts.benchmark_recommendation` để so sánh hai cách xếp hạng trên cùng tập món đủ điều kiện. Bộ kiểm thử dùng 200 món bán của 20 quán mô phỏng và chạy độc lập với cơ sở dữ liệu của website.

- **Lịch sử cho đối chứng** gồm 100 phiên mô phỏng với hạt giống ngẫu nhiên 2025. Mỗi phiên chọn tối đa 5 món để xem trong số món đúng vùng miền và qua bộ lọc, sau đó đặt một món ở quán gần nhất. Nếu cùng khoảng cách, ưu tiên món rẻ hơn. Việc chọn món để xem dùng hạt giống 42. Đối chứng xếp theo tổng lượt đặt, rồi đến lượt xem và mã món.
- **Tập đánh giá** gồm 30 hồ sơ riêng với hạt giống 2026. Mỗi hồ sơ có vùng miền, mức cay, danh sách cần tránh và hai nguyên liệu yêu thích. Hệ thống loại nhóm cần tránh trước khi chọn nguyên liệu yêu thích, kể cả khi hai bên dùng tên khác nhau như “thịt heo” và “thịt lợn”.

Món phải thuộc vùng miền ưa thích của hồ sơ. Ngoài ra, món cần có mức cay lệch tối đa một cấp hoặc chứa ít nhất một nguyên liệu yêu thích. Áp dụng cùng quy tắc cho cả hai danh sách. Cố định trọng số trên tập phát triển trước khi so sánh. Kết quả chỉ phản ánh mức khớp với quy tắc của bộ mô phỏng.

### Chọn trọng số trên tập phát triển

Chạy `python -m scripts.benchmark_recommendation --development` để so sánh trên 30 hồ sơ có hạt giống 2024, tách khỏi lịch sử 2025 và tập đánh giá 2026. Ba bộ trọng số theo thứ tự vùng miền, độ cay, nguyên liệu là (0,35 / 0,25 / 0,40), (0,40 / 0,30 / 0,30) và (0,45 / 0,25 / 0,30). Cả ba đều đạt Precision@5 bằng 0,9800. Nhóm giữ bộ đầu theo thiết kế ban đầu. Phép đo này chưa phân biệt được ưu thế của từng bộ trọng số.

### Kết quả chạy ngày 16/12/2026

Lịch sử có 500 lượt xem và 100 lượt đặt trong bộ nhớ. Cả 30 hồ sơ đều nhận đủ 5 món ở mỗi cách xếp hạng. Tỷ lệ thiếu món là 0%, nên không có trường hợp cần tính Precision@k với k từ 1 đến 4.

| Cách xếp hạng | Lượt gợi ý khớp quy tắc | Precision@5 |
| :--- | ---: | ---: |
| Cá nhân hóa theo nội dung (`content_v2`) | 147/150 | 0,9800 |
| Phiên bản trước (`content_v1`) | 144/150 | 0,9600 |
| Phổ biến theo lượt đặt và lượt xem | 61/150 | 0,4067 |

Phiên bản mới khớp thêm 3 lượt so với phiên bản trước và cao hơn đối chứng **0,5733 điểm**. Không có lượt gợi ý nào khớp nguyên liệu cần tránh đã khai báo trong bộ kiểm thử. Quy tắc gán nhãn dùng cùng đặc trưng với mô hình cá nhân hóa nên kết quả chỉ đo mức khớp quy tắc.

Các hồ sơ đánh giá chưa có lịch sử riêng. Vì vậy, số đo trên chưa phản ánh tác động của đơn hoàn tất, phản hồi, cách chế biến và mức khám phá. Để kiểm tra riêng những yếu tố này, chạy `python -m pytest -q tests/test_ai_recommendation.py -k "history_personalizes or history_cutoff or method_feedback or zero_spice"`. Xem [báo cáo hiệu năng API](BAO_CAO_HIEU_NANG_AI.md) để đối chiếu phép đo HTTP với nhiều yêu cầu đồng thời.

### Kiểm tra ràng buộc trước khi xếp hạng

Từ `src/backend`, chạy `python -m pytest -q tests/test_ai_recommendation.py::test_candidate_filter_constraints`. Bộ kiểm thử kết hợp 10 tình huống về thành phần với 10 điều kiện bán và giao hàng. Các ca kiểm tra cả hai bán kính tại ranh giới và cách ranh giới 1 mét, trạng thái duyệt quán, nhận đơn, còn món, tên gọi tương đương và trường hợp thiếu xác nhận nguyên liệu. **100/100 ca đạt** ngày 16/12/2026, gồm 20 ca giữ món và 80 ca loại món.

## 4. Sản phẩm bàn giao

- Báo cáo phân tích thiết kế và bản mẫu website ba vai trò.
- Cơ sở dữ liệu, từ điển dữ liệu và hướng dẫn tạo dữ liệu.
- Bộ xử lý đặc trưng, mô hình gợi ý và đối chứng.
- Dashboard BI và định nghĩa KPI có thể đối soát.
- Bộ ca kiểm thử, kết quả đánh giá, hướng dẫn cài đặt và kịch bản demo.

