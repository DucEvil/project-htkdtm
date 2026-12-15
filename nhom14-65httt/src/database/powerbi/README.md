# Power BI — Vị Việt Dashboard

File [`Vi_Viet_Dashboard.pbix`](Vi_Viet_Dashboard.pbix) được dựng bằng **Power BI Desktop** (Windows) theo hướng dẫn trong thư mục này, lưu ngày 05/12/2026.
- Kết nối PostgreSQL `localhost:5432/viviet` ở chế độ Import, gồm 4 trang.
- Bản lưu chứa **dữ liệu mô phỏng** của 100 đơn. Tám trong chín KPI có công thức trong bản này. Xem [kết quả đối soát và giới hạn kiểm tra](../../../docs/DOI_SOAT_BI.md) trước khi làm mới dữ liệu.
- Khi kết nối lại, dùng tài khoản chỉ đọc `powerbi_reader`. Làm mới từ một cơ sở dữ liệu khác sẽ thay dữ liệu mẫu trong bản đang mở.

| File | Nội dung |
|---|---|
| `dashboard_guide.md` | Kết nối dữ liệu, quan hệ giữa các bảng, bố cục 4 trang dashboard, cách đối chiếu số liệu |
| [dax_measures.md](dax_measures.md) | Tạo bộ lọc chế độ dữ liệu và đọc kết quả đối chiếu với SQL |
| [kiem_tra_kpi.dax](kiem_tra_kpi.dax) | Công thức cho bốn trang, truy vấn 9 KPI ở hai chế độ và 6 chỉ tiêu đối soát |

Mô hình dữ liệu (fact, dimension, grain, quy tắc quy thuộc) được mô tả trong [`../bi/README.md`](../bi/README.md).

## Yêu cầu trước khi dựng

1. PostgreSQL đang chạy (`make dev-db`). Dùng `make migrate` để cập nhật đến revision `008`, trong đó các view BI dùng quy tắc từ `005`.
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

## Cập nhật báo cáo ngày 05/12/2026

1. Mở bản sao PBIX trong Power BI Desktop. Làm mới lược đồ và dữ liệu từ PostgreSQL. Kiểm tra các cột `is_completion_eligible`, `is_attribution_simulated` và `attributed_impression_id` của `fact_order_item`, cùng `is_observation_complete` của `fact_session`. Thời gian quan sát trong chế độ Import tính tại lần làm mới gần nhất.
2. Giữ bảng `_Measures` sẵn có. Nếu dựng từ đầu, tạo bảng này bằng **Enter data**. Tạo bảng rời `Chế độ dữ liệu` theo [hướng dẫn DAX](dax_measures.md).
3. Chạy [kiem_tra_kpi.dax](kiem_tra_kpi.dax) trong **DAX Query View**. So hai bảng kết quả với ETL trên cùng nguồn. Nếu khớp, áp dụng các định nghĩa mới vào mô hình. Chạy truy vấn hay bấm **Refresh** riêng lẻ đều chưa lưu công thức vào mô hình.
4. Bổ sung slicer trên ba trang phân tích. Thêm thẻ `Overall Completion Rate` ở trang tổng quan. Ở trang gợi ý, dùng `rank` làm nhóm từ 1 đến 5. Ở trang món, dùng `Units Sold` thay tổng `quantity` để loại đơn hủy và từ chối. Ở trang chất lượng, thay `Rows Rec Impression` bằng `Rows Displayed Impression` và thêm hai thẻ `All Completed Revenue`, `All Valid Orders`.
5. Bỏ bộ lọc quán và thời gian. Đối chiếu lại [từng thẻ](dashboard_guide.md) ở cả hai chế độ trước khi lưu bản mới. Tệp PBIX trong kho vẫn là bản ngày 05/12/2026.
