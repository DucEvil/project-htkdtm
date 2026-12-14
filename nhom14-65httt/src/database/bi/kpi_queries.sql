-- KPI tổng hợp trên các view BI. Mặc định loại dữ liệu mô phỏng (is_simulated);
-- tham số :include_simulated = 1 tính cả dữ liệu mô phỏng (run_etl --include-simulated).
-- Mỗi truy vấn trả về MỘT số; NULL khi mẫu số bằng 0.
-- run_etl in các KPI này; Power BI tính cùng công thức bằng DAX (powerbi/dax_measures.md).
-- SQL dùng cú pháp chung, chạy được trên cả PostgreSQL và SQLite.

-- name: rec_ctr
-- desc: CTR gợi ý = lượt hiển thị được click / lượt đã hiển thị
SELECT 1.0 * SUM(was_clicked) / NULLIF(COUNT(*), 0)
FROM fact_rec_impression
WHERE displayed_at IS NOT NULL AND (:include_simulated = 1 OR is_simulated = FALSE);

-- name: rec_add_to_cart_rate
-- desc: Tỷ lệ thêm giỏ từ gợi ý = lượt hiển thị được thêm giỏ / lượt đã hiển thị
SELECT 1.0 * SUM(was_added_to_cart) / NULLIF(COUNT(*), 0)
FROM fact_rec_impression
WHERE displayed_at IS NOT NULL AND (:include_simulated = 1 OR is_simulated = FALSE);

-- name: rec_session_conversion
-- desc: Phiên có đơn từ gợi ý trên số phiên đã qua 30 phút kể từ lần hiển thị hoặc nhấp cuối
SELECT 1.0 * SUM(has_attributed_order) / NULLIF(COUNT(*), 0)
FROM fact_session
WHERE has_rec_impression = 1 AND is_observation_complete = 1
  AND (:include_simulated = 1 OR is_simulated = 0);

-- name: attributed_revenue_share
-- desc: Tỷ trọng doanh thu completed đến từ dòng món được quy thuộc cho gợi ý
SELECT 1.0 * SUM(CASE WHEN is_rec_attributed = 1
                      AND (:include_simulated = 1 OR is_attribution_simulated = 0)
                     THEN line_total ELSE 0 END)
       / NULLIF(SUM(line_total), 0)
FROM fact_order_item
WHERE is_completed = 1 AND (:include_simulated = 1 OR is_simulated = FALSE);

-- name: completion_rate
-- desc: Số đơn hoàn tất trên tổng số đơn đã hoàn tất, bị hủy hoặc bị từ chối
SELECT 1.0 * SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END)
       / NULLIF(SUM(CASE WHEN status IN ('completed', 'cancelled', 'rejected') THEN 1 ELSE 0 END), 0)
FROM orders
WHERE (:include_simulated = 1 OR is_simulated = FALSE);

-- name: overall_completion_rate
-- desc: Số đơn hoàn tất trên tổng số đơn, kể cả đơn đang xử lý và loại đơn hủy trước xác nhận
SELECT 1.0 * COUNT(DISTINCT CASE WHEN is_completed = 1 THEN order_id END)
       / NULLIF(COUNT(DISTINCT order_id), 0)
FROM fact_order_item
WHERE is_completion_eligible = 1 AND (:include_simulated = 1 OR is_simulated = FALSE);

-- name: completed_revenue
-- desc: Doanh thu đơn completed (VND)
SELECT COALESCE(SUM(line_total), 0)
FROM fact_order_item
WHERE is_completed = 1 AND (:include_simulated = 1 OR is_simulated = FALSE);

-- name: average_order_value
-- desc: Giá trị đơn trung bình của đơn completed (VND)
SELECT 1.0 * SUM(line_total) / NULLIF(COUNT(DISTINCT order_id), 0)
FROM fact_order_item
WHERE is_completed = 1 AND (:include_simulated = 1 OR is_simulated = FALSE);

-- name: average_rating
-- desc: Điểm đánh giá trung bình (1–5)
SELECT AVG(1.0 * rating) FROM fact_review WHERE (:include_simulated = 1 OR is_simulated = FALSE);
