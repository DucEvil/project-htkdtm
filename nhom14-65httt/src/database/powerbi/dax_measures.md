# Đối chiếu công thức DAX với ETL

Các công thức nằm trong [kiem_tra_kpi.dax](kiem_tra_kpi.dax). Tệp gồm 29 measure dùng cho bốn trang và hai truy vấn đối chiếu. Khi mở báo cáo ngày 05/12/2026, hãy [cập nhật mô hình](README.md#cập-nhật-báo-cáo-ngày-05122026) trước khi chạy.

## 1. Chọn phạm vi dữ liệu

Trong Power BI Desktop, dùng **Modeling → New table** để tạo bảng sau. Giữ bảng này độc lập với các bảng khác.

```DAX
Chế độ dữ liệu =
DATATABLE(
    "Dữ liệu", STRING,
    { { "Chỉ dữ liệu thật" }, { "Gồm dữ liệu mô phỏng" } }
)
```

Dùng cột `'Chế độ dữ liệu'[Dữ liệu]` làm slicer chọn một giá trị. Khi chưa chọn hoặc có nhiều giá trị, `Include Simulated` mặc định chỉ lấy dữ liệu thật. Các công thức kiểm tra cờ của từng giao dịch, sự kiện hoặc phiên. Cờ `is_simulated` ở `fact_session` là số 0/1, ở ba bảng fact còn lại là True/False.

| Phạm vi | Lệnh đối chiếu trong `src/backend` |
|---|---|
| Chỉ dữ liệu thật | `python -m app.etl.run_etl` |
| Gồm dữ liệu mô phỏng | `python -m app.etl.run_etl --include-simulated` |

Mở **DAX Query View** và chạy toàn bộ [truy vấn](kiem_tra_kpi.dax). Bảng kết quả đầu tiên trả về cả hai phạm vi với tên cột theo [kpi_queries.sql](../bi/kpi_queries.sql). Bảng thứ hai là sáu số đối soát ở mục 6. Khi so sánh, dùng cùng nguồn và thời điểm cập nhật. Tỷ lệ trả về dạng số từ 0 đến 1. Mẫu số bằng 0 cho kết quả trống, tương ứng `NULL` trong SQL. Doanh thu khi chưa có đơn hoàn tất bằng 0.

## 2. Đơn hàng và doanh thu

| Measure | Cột SQL | Cách tính |
|---|---|---|
| Completed Revenue | `completed_revenue` | Tổng tiền dòng món đã hoàn tất |
| Average Order Value | `average_order_value` | Doanh thu chia số đơn hoàn tất |
| Completion Rate | `completion_rate` | Số đơn hoàn tất chia số đơn đã kết thúc, gồm hoàn tất, hủy và từ chối |
| Overall Completion Rate | `overall_completion_rate` | Số đơn hoàn tất chia số đơn đủ điều kiện, gồm đơn đang xử lý và loại đơn hủy trước xác nhận |

Một đơn có thể có nhiều dòng món. `Orders` đếm một lần theo `order_id`. `Units Sold` cộng số phần của đơn hợp lệ, loại đơn hủy và bị từ chối.

## 3. Hiệu quả gợi ý

| Measure | Cột SQL | Cách tính |
|---|---|---|
| Recommendation CTR | `rec_ctr` | Lượt có nhấp chia lượt đã hiển thị |
| Add To Cart Rate | `rec_add_to_cart_rate` | Lượt có thêm giỏ chia lượt đã hiển thị |
| Rec Session Conversion | `rec_session_conversion` | Phiên có đơn từ gợi ý chia phiên có hiển thị đã đủ 30 phút quan sát |
| Attributed Revenue Share | `attributed_revenue_share` | Doanh thu từ dòng món được quy thuộc cho gợi ý chia doanh thu hoàn tất |

Chỉ đếm lượt có `displayed_at`. Thời gian quan sát tính từ lần hiển thị hoặc nhấp cuối cùng của phiên. Khi chỉ xem giao dịch thật, doanh thu từ gợi ý còn loại các dòng có `is_attribution_simulated = 1`. Xem [quy tắc quy thuộc](../bi/README.md).

## 4. Đánh giá

`Average Rating` tương ứng `average_rating`, là trung bình điểm của các lượt đánh giá trong phạm vi đang chọn. `Review Count` cho biết số lượt dùng để tính.

## 5. So sánh theo thời gian

Đánh dấu `dim_date` là bảng ngày tại **Table tools → Mark as date table**, chọn cột `full_date`. Chọn một khoảng ngày liên tục. `Revenue Previous Period` lấy doanh thu của khoảng liền trước có cùng số ngày. `Revenue Growth` để trống khi doanh thu kỳ trước bằng 0.

## 6. Đối soát toàn bộ dữ liệu

Các thẻ dưới đây tính cả dữ liệu mô phỏng. Bỏ các bộ lọc ngày, quán và món trước khi so sánh với cột `fact` của ETL.

| Measure | Dòng `run_etl` |
|---|---|
| `Rows Order Item` | `order_items` |
| `Rows Displayed Impression` | `displayed_impressions` |
| `Rows Session` | `sessions` |
| `Rows Review` | `reviews` |
| `All Completed Revenue` | `completed_revenue` |
| `All Valid Orders` | `valid_orders` |
