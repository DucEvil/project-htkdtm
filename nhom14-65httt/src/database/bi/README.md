# BI views

Revision `003` tạo ba SQL view trực tiếp trên PostgreSQL/SQLite:

- `fact_order_item`: một dòng cho mỗi mục món trong đơn.
- `fact_rec_impression`: một dòng cho mỗi món trong yêu cầu gợi ý, kèm cờ click và thêm giỏ.
- `fact_session`: tổng hợp theo `(session_id, user_id)` cho trạng thái phiên.

Không tạo warehouse riêng. Power BI kết nối PostgreSQL và đọc các view này cùng các bảng chiều cần thiết.
