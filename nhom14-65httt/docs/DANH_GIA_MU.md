# Đánh giá mù chất lượng gợi ý Vị Việt

**Ngày 15/12/2026, tiến độ thu thập thực tế là 0/150 phiếu.** Nhóm chưa đặt `EVALUATION_CUTOFF`. Khi kiểm tra riêng SQLite và PostgreSQL của nhóm, mỗi nguồn có một tài khoản khách chưa gắn cờ mô phỏng đã khai báo khẩu vị. Cả 116 món đang bán đều là dữ liệu mô phỏng. Đợt chính thức hiện chưa có món để chấm.

## 1. Chuẩn bị đợt đánh giá

Theo [kế hoạch thử nghiệm](KE_HOACH_THUC_HIEN.md), nhóm mời 30 người, mỗi người dùng một tài khoản khách hàng riêng và đánh giá 5 tình huống. Chọn **một** hệ thống dùng chung cho cả đợt. Các cơ sở dữ liệu SQLite và PostgreSQL hoạt động độc lập.

1. Chủ quán thực tế tạo thực đơn tại quán đã duyệt, liên kết với món chuẩn, xác minh nguyên liệu, bật bán và nhận đơn. Giữ nguyên cờ mô phỏng của dữ liệu mẫu.
2. Chạy lệnh sau từ thư mục `nhom14-65httt` khi dùng Docker. Lệnh chỉ đọc dữ liệu. Ngay cả khi chưa đặt mốc khảo sát, báo cáo vẫn cho biết số món và tài khoản đã có khẩu vị.

   ```powershell
   docker compose exec -T backend python -m scripts.benchmark_recommendation --blind --markdown
   ```

3. Kiểm tra các điểm nhận dự kiến trong giờ quán mở. Cần ít nhất 5 món sau khi lọc để tính Precision@5. Nếu chỉ còn đúng 5 món thì hai thuật toán cùng chọn cả 5 và chênh lệch tất yếu bằng 0. Nên chọn bối cảnh có nhiều lựa chọn hơn. Giữ nguyên các ràng buộc nguyên liệu cần tránh.
4. Đặt `EVALUATION_CUTOFF` trong `.env` bằng mốc bắt đầu thực tế có múi giờ. Dùng định dạng `YYYY-MM-DDTHH:mm:ss+07:00`. Với Docker, chạy `docker compose up -d --force-recreate backend` để nhận cấu hình mới. Khi chạy cục bộ, khởi động lại API. Chốt phiên bản và giữ nguyên cấu hình trong suốt đợt.
5. Trước giờ hẹn, trang đánh giá thông báo chưa mở. Khi đến giờ, kiểm tra bằng tài khoản người tham gia. Nếu thấy thông báo chạy thử, hãy kiểm tra tài khoản và cấu hình máy chủ trước khi chấm.

## 2. Hướng dẫn cho người tham gia

Mở **Tài khoản → Đánh giá gợi ý** (`/evaluation`), khai báo khẩu vị và chọn điểm nhận. Có thể dùng một địa điểm công cộng thuận tiện. Hãy tự chọn **Phù hợp** hoặc **Không phù hợp** cho mỗi món dựa trên bữa ăn bạn thực sự muốn đặt. Món xuất hiện trong cả hai danh sách chỉ cần chấm một lần.

| Lượt | Gợi ý bối cảnh để lựa chọn điểm nhận và bán kính |
|---|---|
| 1 | Ăn trưa nhanh gần trường hoặc nơi làm việc |
| 2 | Ăn tối gần nơi ở |
| 3 | Ăn nhẹ trong giờ nghỉ tại một địa điểm khác |
| 4 | Đặt bữa khi đang học hoặc làm việc ở ngoài |
| 5 | Chọn một bữa cuối tuần và khoảng cách giao bạn chấp nhận |

Đây là gợi ý cho người chấm. API nhận tọa độ và bán kính, không nhận tên bối cảnh. Có thể dùng tình huống khác phù hợp hơn. Chỉ tính lượt đã gửi. Nếu không có món, hãy kiểm tra địa điểm, giờ mở cửa và bán kính. Khi gặp lỗi gửi, thử lại trên cùng phiếu để giữ lựa chọn.

Trang hiển thị tiến độ theo tài khoản và dừng mời tạo lượt tiếp theo khi đủ 5 phiếu. [Ảnh giao diện điện thoại](images/demo/tien-do-danh-gia.png) dùng dữ liệu kiểm thử. Nếu đã mở nhiều tab, hãy đóng các phiếu còn lại sau khi đủ 5 lượt.

## 3. Tổng hợp kết quả

Chạy lại lệnh ở mục 1 để đọc báo cáo Markdown. Khi dùng Python cục bộ, từ `src/backend` chạy lệnh tương ứng trong môi trường của API.

```powershell
python -m scripts.benchmark_recommendation --blind --markdown
python -m scripts.benchmark_recommendation --preview --markdown
```

Lệnh đầu chỉ tính phiếu chính thức cùng mốc và phiên bản. Lệnh thứ hai chỉ xem các phiếu thử của phiên bản hiện tại. Bỏ `--markdown` để lấy JSON. Báo cáo tổng hợp không xuất mã tài khoản, địa điểm hay câu trả lời cá nhân.

- **Đủ mẫu** khi có đúng 30 tài khoản nộp đúng 5 phiếu mỗi tài khoản. Phiếu trống và phiếu chưa gửi không được tính. API vẫn lưu được lượt vượt kế hoạch. Báo cáo giữ nguyên số liệu, nêu số tài khoản thiếu hoặc vượt và chưa kết luận nếu phân bố sai. Nhóm điều phối cần xác nhận mỗi tài khoản ứng với một người và các bối cảnh khác nhau.
- **Chất lượng** được tính riêng trên phiếu đủ 5 món mỗi bên. Mục tiêu là Precision@5 của AI ít nhất 0,60 và cao hơn đối chứng ít nhất 0,05 điểm tuyệt đối. Ghi rõ số phiếu đủ 5 món, tỷ lệ thiếu ứng viên, số phiếu có cùng tập Top 5 và số lần đối chứng dùng thứ tự cố định do thiếu lịch sử. Phiếu ngắn vẫn tính vào tiến độ và được báo cáo riêng theo Precision@1 đến Precision@4.
- **Độ bất định** được ước lượng bằng 2.000 lần lấy mẫu lại theo tài khoản. Xem riêng nhóm khách mới và nhóm có đơn thật hoàn tất trước mốc. Báo cáo giữ trống khoảng tin cậy khi nhóm có dưới hai tài khoản. Nếu khoảng tin cậy của chênh lệch chứa 0, cần nêu rõ chưa phân biệt được hai phương án với độ tin cậy này.

## 4. Phạm vi kiểm thử kỹ thuật

Đã kiểm tra luồng qua FastAPI TestClient trên PostgreSQL 16.15 tạm với 30 tài khoản thử, 150 lượt tạo và gửi phiếu, 150 lượt đọc tiến độ và 30 lần gửi lại. Báo cáo vẫn đếm đúng 150 phiếu. Không phát sinh yêu cầu, lượt hiển thị gợi ý hay sự kiện tương tác trong các bảng theo dõi. Đã xóa môi trường thử. Các câu trả lời tự động chỉ dùng để kiểm tra xử lý dữ liệu và không được đưa vào kết quả khảo sát.
