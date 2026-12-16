# Lớp BI — Star Schema trên PostgreSQL/SQLite

Các migration `003` đến `005` tạo và cập nhật 8 view BI. Migration `006` bổ sung bảng đánh giá mù. Migration `007` thêm thư viện công thức và số lượt tìm theo ngày, thống kê riêng ở `/admin/data-quality`. Chạy `python -m alembic upgrade head` trong `src/backend` trước khi dùng ETL hoặc trang quản trị. Xem [kết quả đối soát PostgreSQL, Power BI và Superset](../../../docs/DOI_SOAT_BI.md).

## Mô hình hình sao

Trong Power BI, các bảng chiều lọc một chiều tới bảng fact. Bảng dưới đây thể hiện [11 quan hệ](../powerbi/dashboard_guide.md) của báo cáo. Dấu ✓ chỉ các bộ lọc có đường nối trực tiếp.

| Bảng fact | `dim_date` | `dim_user` | `dim_dish` | `dim_restaurant` |
|---|:---:|:---:|:---:|:---:|
| `fact_order_item` | ✓ | ✓ | ✓ | ✓ |
| `fact_rec_impression` | ✓ | ✓ | ✓ | — |
| `fact_review` | ✓ | — | ✓ | ✓ |
| `fact_session` | — | ✓ | — | — |

| View | Grain (một dòng là) | Khóa nối | Cột đo / cờ chính |
|---|---|---|---|
| `fact_order_item` | một món trong một đơn | `order_date_key`, `user_id`, `menu_item_id`, `restaurant_id` | `quantity`, `snapshot_price`, `line_total`, `is_valid_order`, `is_completed`, `is_completion_eligible`, `is_rec_attributed`, `attributed_impression_id`, `is_attribution_simulated` |
| `fact_rec_impression` | một món trong một lần gợi ý | `request_date_key`, `user_id`, `menu_item_id` | `displayed_at`, `rank`, `was_clicked`, `was_added_to_cart`, `algorithm_version` |
| `fact_session` | một phiên `(session_id, user_id)` | `user_id` | `has_rec_impression`, `has_rec_click`, `has_add_to_cart`, `has_valid_order`, `has_attributed_order`, `is_observation_complete`, `order_count` |
| `fact_review` | một đánh giá | `review_date_key`, `user_id`, `menu_item_id`, `restaurant_id` | `rating` |
| `fact_review_aspect` | một khía cạnh trong một nhận xét | `review_date_key`, `menu_item_id`, `restaurant_id` | `aspect`, `sentiment`, `source`, `rating` |
| `dim_date` | một ngày 2025-01-01 → 2028-12-31 | `date_key` (YYYYMMDD) | `month`, `quarter`, `year`, `iso_weekday`, `is_weekend` |
| `dim_user` | một tài khoản | `user_id` | `role`, `signup_date_key`, `has_preference` — **không có email, họ tên, tọa độ** |
| `dim_restaurant` | một quán | `restaurant_id` | `status`, `accepting_orders`, `delivery_radius_km`, giờ mở cửa |
| `dim_dish` | một món trên thực đơn | `menu_item_id` | `canonical_dish_name`, `region`, `spice_level`, `method`, `current_price` |

Mọi `*_date_key` tính theo **giờ Việt Nam** (UTC+7), khớp với `GET /vendor/stats`. Đơn lúc 00:30 giờ Việt Nam thuộc đúng ngày đó, không bị đẩy sang hôm trước như khi cắt ngày theo UTC.

## Quy tắc quy thuộc (`is_rec_attributed`)

Một dòng món được tính là **nhờ gợi ý** khi:

1. đơn không bị hủy hoặc từ chối;
2. có sự kiện `click` vào **cùng món**, từ một lần gợi ý (`request_id` khác rỗng);
3. cùng `user_id` và cùng `session_id` với đơn;
4. click xảy ra trong **30 phút trước** thời điểm tạo đơn (tính cả mốc 30 phút).

Chỉ nhận nhấp từ lúc món đã hiển thị đến lúc đặt đơn. Chọn lần gần nhất theo `occurred_at`. Nếu trùng thời điểm, chọn UUID `event_id` lớn nhất. Cột `fact_order_item.attributed_impression_id` trỏ đến `fact_rec_impression.fact_id` hoặc để trống khi không có nhấp hợp lệ. Kiểm tra `attribution_consistency` đối chiếu mã này và cờ quy thuộc với kết quả Python độc lập trên từng dòng.

## Cách tính KPI

- Tỷ lệ phiên đặt từ gợi ý chỉ tính các phiên có hiển thị và `fact_session.is_observation_complete = 1`. Cả tử số và mẫu số chờ 30 phút sau lần hiển thị hoặc nhấp cuối trong phiên. Sự kiện đến muộn có thể thay đổi kết quả lần truy vấn sau. Không cần nhận được `session_end`.
- Mặc định, loại lượt hiển thị có yêu cầu, món hiển thị hoặc tương tác hiển thị/nhấp/thêm giỏ mang cờ mô phỏng. Phiên có sự kiện hoặc đơn mô phỏng cũng bị loại. Nếu đơn thật đến từ nhấp mô phỏng, doanh thu đơn vẫn được giữ nhưng phần doanh thu từ gợi ý loại dòng có `is_attribution_simulated = 1`.
- `completion_rate` dùng số đơn đã kết thúc, giống thống kê quán. `overall_completion_rate` theo mục E.7 của thiết kế dùng mọi đơn kể cả đang xử lý, loại đơn hủy chưa có lịch sử xác nhận (`is_completion_eligible = 0`). Cả hai đếm mỗi đơn một lần.

## Các file SQL

| File | Nội dung | Dùng bởi |
|---|---|---|
| `reconciliation.sql` | Các cặp `<chỉ tiêu>.source` / `<chỉ tiêu>.fact`: 11 phép đối chiếu về số đơn, trạng thái, dòng món, số đơn hợp lệ, doanh thu, phiên, đánh giá, vị trí gợi ý, lượt hiển thị, lượt nhấp và lượt thêm giỏ | `run_etl`, `GET /admin/data-quality` |
| `data_quality_checks.sql` | 13 quy tắc chất lượng, mỗi quy tắc trả số dòng vi phạm; mức `error` làm ETL thất bại, mức `warning` chỉ cảnh báo | `run_etl`, `GET /admin/data-quality` |
| `kpi_queries.sql` | 9 KPI tổng hợp, chỉ tính cả dữ liệu mô phỏng khi `:include_simulated = 1` | `run_etl`, `GET /admin/data-quality`, đối chiếu với DAX |

Định dạng khối: `-- name:`, `-- desc:`, `-- severity:` rồi đến một câu `SELECT`. Mã nguồn đọc file qua `DATA_DIR/bi` (cục bộ là `src/database/bi`, trong Docker là `/data/bi`), nên **thêm một quy tắc mới chỉ cần thêm một khối SQL**, không phải sửa Python. SQL chỉ dùng cú pháp chung, chạy được trên cả PostgreSQL và SQLite.

## Chạy kiểm tra

Dùng `make bi-sample` từ thư mục nhóm sau khi thiết lập Docker để dựng [dashboard 100 đơn trên PostgreSQL riêng](../../../docs/DOI_SOAT_BI.md#4-chạy-lại). Các lệnh bên dưới dùng database ứng dụng đang cấu hình. Riêng `make seed-bi` sẽ ghi thêm dữ liệu vào đó.

```bash
make seed-bi                      # (một lần) sinh dữ liệu mẫu, is_simulated = TRUE
make etl                          # trong Docker, KPI loại dữ liệu mô phỏng
make etl-all                      # KPI tính cả dữ liệu mô phỏng (--include-simulated)
cd src/backend && python -m app.etl.run_etl   # cục bộ
```

Lệnh in bảng đối soát, kết quả kiểm tra chất lượng và KPI, trả mã thoát 1 nếu có lỗi. Admin xem cùng kết quả trên giao diện tại `/admin/data-quality`.
