# Hướng dẫn dashboard

1. Chạy Alembic revision `003` trước khi làm nguồn dữ liệu.
2. Kết nối Power BI Desktop tới PostgreSQL bằng tài khoản chỉ đọc.
3. Lấy `fact_order_item`, `fact_rec_impression`, `fact_session` và các bảng danh mục cần thiết.
4. Ẩn địa chỉ giao chi tiết, tọa độ người dùng và thông tin nhận dạng trong dashboard công khai.
5. Trang đề xuất: CTR theo thuật toán/ngày, phiên đặt theo quy thuộc, trạng thái đơn và đơn hoàn tất.
6. Trang dữ liệu mô phỏng: lọc `is_simulated` để tách rõ dữ liệu thử khỏi dữ liệu thật.
7. Chốt cửa sổ quan sát 30 phút trước khi xem KPI quy thuộc đơn.
