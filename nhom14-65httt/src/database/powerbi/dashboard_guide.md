# Hướng dẫn dựng dashboard

## 1. Lấy dữ liệu

1. Power BI Desktop → **Get data → PostgreSQL database**.
2. Server `localhost:5432`, Database `viviet`, chế độ **Import** (dữ liệu đồ án nhỏ; DirectQuery cũng được nhưng chậm hơn khi đổi slicer).
3. Đăng nhập bằng tài khoản `powerbi_reader` (xem `README.md`).
4. Chọn đúng 8 view: `fact_order_item`, `fact_rec_impression`, `fact_session`, `fact_review`, `dim_date`, `dim_user`, `dim_restaurant`, `dim_dish`. Không chọn các bảng OLTP gốc.

## 2. Quan hệ (Model view)

Tắt *Auto date/time* (File → Options → Current file → Data load), rồi tạo các quan hệ dưới đây. Tất cả là **nhiều → một**, lọc một chiều từ dimension sang fact.

| Từ fact | Cột | Tới dimension | Cột |
|---|---|---|---|
| `fact_order_item` | `order_date_key` | `dim_date` | `date_key` |
| `fact_order_item` | `menu_item_id` | `dim_dish` | `menu_item_id` |
| `fact_order_item` | `restaurant_id` | `dim_restaurant` | `restaurant_id` |
| `fact_order_item` | `user_id` | `dim_user` | `user_id` |
| `fact_rec_impression` | `request_date_key` | `dim_date` | `date_key` |
| `fact_rec_impression` | `menu_item_id` | `dim_dish` | `menu_item_id` |
| `fact_rec_impression` | `user_id` | `dim_user` | `user_id` |
| `fact_review` | `review_date_key` | `dim_date` | `date_key` |
| `fact_review` | `menu_item_id` | `dim_dish` | `menu_item_id` |
| `fact_review` | `restaurant_id` | `dim_restaurant` | `restaurant_id` |
| `fact_session` | `user_id` | `dim_user` | `user_id` |

Không nối `dim_dish` → `dim_restaurant`, vì `fact_order_item` đã có `restaurant_id`. Thêm quan hệ đó sẽ tạo hai đường lọc, Power BI sẽ báo mơ hồ.

Đánh dấu `dim_date` là bảng ngày (cột `full_date`), ẩn các cột khóa (`*_id`, `*_date_key`) khỏi Report view. Tạo bảng tách rời `Chế độ dữ liệu` (không nối với bảng nào), rồi tạo các measure trong `dax_measures.md`.

## 3. Bố cục 4 trang

Đồng bộ slicer `'Chế độ dữ liệu'[Dữ liệu]` trên ba trang phân tích. Bật **Single select** và dùng *Gồm dữ liệu mô phỏng* khi trình bày bộ mẫu. Ghi rõ “Dữ liệu mô phỏng” trên ảnh và báo cáo. Mặc định, nếu toàn bộ dữ liệu là mô phỏng thì doanh thu thật bằng 0 và các tỷ lệ để trống.

- Trên trang 1 và 3, lọc ngày bằng `dim_date[full_date]` kiểu Between và quán bằng `dim_restaurant[restaurant_name]`.
- Trên trang 2, bộ lọc quán không truyền tới lượt hiển thị. Bỏ bộ lọc quán trên trang này. Bộ lọc ngày chỉ áp dụng cho các biểu đồ có khóa ngày. Ghi rõ “Toàn kỳ” cho `Rec Session Conversion` vì `fact_session` chỉ nối với `dim_user`.
- Trang 4 dùng cả dữ liệu mô phỏng. Không đồng bộ bộ lọc từ các trang phân tích sang trang này.

Dùng một màu chính cho mọi biểu đồ một chuỗi, không dùng biểu đồ hai trục y.

### Trang 1 — Tổng quan kinh doanh (cho quản trị)
- Hàng thẻ KPI gồm `Completed Revenue`, `Completed Orders`, `Average Order Value`, `Completion Rate`, `Overall Completion Rate` và `Average Rating`.
- Biểu đồ cột: `Completed Revenue` theo `dim_date[full_date]`.
- Biểu đồ thanh ngang: Top 10 quán theo `Completed Revenue`.
- Biểu đồ thanh ngang: measure `Orders` theo `fact_order_item[status]`. Measure này dùng `DISTINCTCOUNT(order_id)`.

### Trang 2 — Hiệu quả gợi ý (AI)
- Hàng thẻ KPI: `Recommendation CTR`, `Add To Cart Rate`, `Rec Session Conversion`, `Attributed Revenue Share`.
- Phễu (Funnel): `Displayed Impressions` → `Clicked Impressions` → `Carted Impressions`. Cả ba đều đếm lượt, cùng đơn vị.
- Biểu đồ đường: `Recommendation CTR` theo ngày, mỗi `algorithm_version` một đường (tối đa 4 phiên bản, có legend).
- Bảng CTR theo vị trí dùng `rank` làm nhóm 1–5, chọn **Don't summarize** để giữ từng vị trí.

### Trang 3 — Món và vùng miền
- Ma trận: `dim_dish[region]` × `dim_dish[spice_level]`, giá trị `Completed Revenue`. Với bộ dữ liệu local hiện tại, mọi món đều có vùng miền "Chưa xác minh" và độ cay 0, vì nhãn chưa được xác minh và không được gán nhãn đoán (`docs/NGUON_DU_LIEU.md`). Ma trận vì thế chỉ có một ô. Cho tới khi có nhãn, thay bằng ma trận `dim_restaurant[restaurant_name]` × `dim_date[month]` và thêm ghi chú lý do.
- Biểu đồ thanh: Top 10 món theo `Units Sold`.
- Biểu đồ phân tán: `Average Rating` (trục x) và `Units Sold` (trục y) theo `dim_dish[menu_item_name]`, để tìm món bán chạy nhưng bị chấm thấp.

### Trang 4 — Chất lượng dữ liệu
- Thẻ: `Rows Order Item`, `Rows Displayed Impression`, `Rows Session`, `Rows Review`, `All Completed Revenue`, `All Valid Orders`. Đối chiếu với phần "Đối soát" của `run_etl` (bảng ở `dax_measures.md`, mục 6).
- Ghi chú dạng text box: ngày làm mới dữ liệu gần nhất và kết quả `make etl`.

## 4. Đối chiếu trước khi nộp

1. Chạy lệnh đúng với chế độ dữ liệu đang chọn rồi ghi lại các số KPI:
   - *Chỉ dữ liệu thật*: `make etl`;
   - *Gồm dữ liệu mô phỏng*: `make etl-all`.
2. Trong Power BI, bỏ slicer ngày và quán (giữ nguyên chế độ dữ liệu), rồi so từng thẻ với kết quả `run_etl`:

| Thẻ Power BI | Dòng trong `run_etl` |
|---|---|
| Completed Revenue | `completed_revenue` |
| Average Order Value | `average_order_value` |
| Completion Rate | `completion_rate` |
| Overall Completion Rate | `overall_completion_rate` |
| Recommendation CTR | `rec_ctr` |
| Add To Cart Rate | `rec_add_to_cart_rate` |
| Rec Session Conversion | `rec_session_conversion` |
| Attributed Revenue Share | `attributed_revenue_share` |
| Average Rating | `average_rating` |

3. Nếu có số lệch, kiểm tra theo thứ tự:
   - có quan hệ nào bị lọc hai chiều;
   - có measure nào dùng `COUNTROWS` thay cho `DISTINCTCOUNT`;
   - slicer ngày còn đang bật;
   - chế độ dữ liệu không khớp với lệnh đã chạy.
4. Lưu file thành `Vi_Viet_Dashboard.pbix`, chụp ảnh từng trang để đưa vào báo cáo.

## 5. Làm mới dữ liệu

Home → **Refresh**. View luôn phản ánh dữ liệu mới nhất, nên không cần chạy ETL nạp lại; chỉ nên chạy `make etl` trước khi refresh để biết dữ liệu nguồn còn sạch.
