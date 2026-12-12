# Lớp BI — Star Schema trên PostgreSQL/SQLite

Lớp phân tích được hiện thực bằng **SQL view** (Alembic revision `003` và `004`), không có kho dữ liệu riêng và không có job nạp: view luôn đồng bộ với dữ liệu giao dịch. Power BI kết nối PostgreSQL và đọc trực tiếp các view này.

## Mô hình hình sao

```
                 dim_date (date_key)
                        │
 dim_user ── fact_order_item ── dim_dish ── dim_restaurant
    │        fact_rec_impression
    │        fact_review
    └─────── fact_session
```

| View | Grain (một dòng là) | Khóa nối | Cột đo / cờ chính |
|---|---|---|---|
| `fact_order_item` | một món trong một đơn | `order_date_key`, `user_id`, `menu_item_id`, `restaurant_id` | `quantity`, `snapshot_price`, `line_total`, `is_valid_order`, `is_completed`, `is_rec_attributed` |
| `fact_rec_impression` | một món trong một lần gợi ý | `request_date_key`, `user_id`, `menu_item_id` | `displayed_at`, `rank`, `was_clicked`, `was_added_to_cart`, `algorithm_version` |
| `fact_session` | một phiên `(session_id, user_id)` | `user_id` | `has_rec_impression`, `has_rec_click`, `has_add_to_cart`, `has_valid_order`, `has_attributed_order`, `order_count` |
| `fact_review` | một đánh giá | `review_date_key`, `user_id`, `menu_item_id`, `restaurant_id` | `rating` |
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

Quy tắc được viết hai lần: bằng SQL trong view và bằng Python trong `app/etl/attribution.py`. Kiểm tra `attribution_consistency` so sánh hai cách tính trên từng dòng và báo lỗi nếu lệch.

## Các file SQL

| File | Nội dung | Dùng bởi |
|---|---|---|
| `reconciliation.sql` | Các cặp `<chỉ tiêu>.source` / `<chỉ tiêu>.fact`: số dòng món, lượt hiển thị, doanh thu completed, số đơn hợp lệ, số phiên, số đánh giá | `run_etl`, `GET /admin/data-quality` |
| `data_quality_checks.sql` | 13 quy tắc chất lượng, mỗi quy tắc trả số dòng vi phạm; mức `error` làm ETL thất bại, mức `warning` chỉ cảnh báo | `run_etl`, `GET /admin/data-quality` |
| `kpi_queries.sql` | 8 KPI tổng hợp; tham số `:include_simulated` (mặc định 0) quyết định có tính dữ liệu mô phỏng hay không | `run_etl`, `GET /admin/data-quality`, đối chiếu với DAX |

Định dạng khối: `-- name:`, `-- desc:`, `-- severity:` rồi đến một câu `SELECT`. Mã nguồn đọc file qua `DATA_DIR/bi` (cục bộ là `src/database/bi`, trong Docker là `/data/bi`), nên **thêm một quy tắc mới chỉ cần thêm một khối SQL**, không phải sửa Python. SQL chỉ dùng cú pháp chung, chạy được trên cả PostgreSQL và SQLite.

## Chạy kiểm tra

```bash
make seed-bi                      # (một lần) sinh dữ liệu mẫu, is_simulated = TRUE
make etl                          # trong Docker, KPI loại dữ liệu mô phỏng
make etl-all                      # KPI tính cả dữ liệu mô phỏng (--include-simulated)
cd src/backend && python -m app.etl.run_etl   # cục bộ
```

Lệnh in bảng đối soát, kết quả kiểm tra chất lượng và KPI, trả mã thoát 1 nếu có lỗi. Admin xem cùng kết quả trên giao diện tại `/admin/data-quality`.
