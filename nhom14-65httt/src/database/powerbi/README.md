# Power BI — Vị Việt Dashboard

File [`Vi_Viet_Dashboard.pbix`](Vi_Viet_Dashboard.pbix) được dựng bằng **Power BI Desktop** (Windows) theo hướng dẫn trong thư mục này, lưu ngày 05/12/2026.
- Kết nối PostgreSQL `localhost:5432/viviet` ở chế độ Import, gồm 4 trang.
- Dữ liệu import là bộ mẫu `seed_bi_sample`, toàn bộ là **dữ liệu mô phỏng**. Các KPI khớp với `make etl-all`.
- File không lưu mật khẩu cơ sở dữ liệu. Mở trên máy khác thì Power BI hỏi lại tài khoản `powerbi_reader`, rồi bấm **Làm mới**.

| File | Nội dung |
|---|---|
| `dashboard_guide.md` | Kết nối dữ liệu, quan hệ giữa các bảng, bố cục 4 trang dashboard, cách đối chiếu số liệu |
| `dax_measures.md` | Toàn bộ measure DAX, mỗi measure ghi rõ KPI tương ứng trong `bi/kpi_queries.sql` |

Mô hình dữ liệu (fact, dimension, grain, quy tắc quy thuộc) được mô tả trong [`../bi/README.md`](../bi/README.md).

## Yêu cầu trước khi dựng

1. PostgreSQL đang chạy (`make dev-db`) và đã ở revision `005` (`make migrate`).
2. Có dữ liệu: dữ liệu thử thật, hoặc dữ liệu mẫu từ `make seed-bi`. Lệnh này tạo 14 quán, 30 khách, 300 phiên, 100 đơn và lượt gợi ý, đánh giá; mọi bản ghi đều có `is_simulated = TRUE`. `make seed` chỉ chạy trên SQLite nên không dùng được với PostgreSQL.
3. `make etl` in ra `ETL PASS`. Với dữ liệu mẫu, dùng `make etl-all` để KPI tính cả dữ liệu mô phỏng. Nếu ETL báo lỗi thì xử lý dữ liệu trước, đừng dựng dashboard trên dữ liệu đang lệch.
4. Tạo tài khoản PostgreSQL **chỉ đọc** cho Power BI:

```sql
CREATE ROLE powerbi_reader LOGIN PASSWORD '<đặt mật khẩu riêng>';
GRANT CONNECT ON DATABASE viviet TO powerbi_reader;
GRANT USAGE ON SCHEMA public TO powerbi_reader;
GRANT SELECT ON fact_order_item, fact_rec_impression, fact_session, fact_review,
               dim_date, dim_user, dim_restaurant, dim_dish TO powerbi_reader;
```

Chỉ cấp quyền trên các view BI. `dim_user` không có email hay họ tên, nên Power BI không chạm tới dữ liệu cá nhân.

## Cập nhật báo cáo cũ lên revision `005`

File PBIX ngày 05/12/2026 vẫn dùng công thức của bản `004`. Sau khi nâng cơ sở dữ liệu, mở Power BI Desktop và làm mới lược đồ của `fact_order_item` và `fact_session`. Kiểm tra các cột mới theo [mô hình BI](../bi/README.md).

Trong Model view, cập nhật các measure ở mục 2 và 3 của [công thức DAX](dax_measures.md), thêm thẻ `Overall Completion Rate`, rồi làm mới dữ liệu và đối chiếu 9 KPI. Chỉ bấm Refresh sẽ giữ nguyên công thức cũ. Khi dùng Import, thời gian quan sát được tính tại lần làm mới gần nhất.
