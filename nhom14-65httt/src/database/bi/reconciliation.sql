-- Đối soát OLTP ↔ view BI. Mỗi cặp `<check>.source` / `<check>.fact` trả về MỘT số;
-- run_etl (app/etl/fact_builders.py) chạy file này và báo lỗi nếu hai số khác nhau.
-- SQL dùng cú pháp chung, chạy được trên cả PostgreSQL và SQLite.

-- name: order_items.source
-- desc: Số dòng món trong đơn
SELECT COUNT(*) FROM order_items;

-- name: order_items.fact
SELECT COUNT(*) FROM fact_order_item;

-- name: displayed_impressions.source
-- desc: Số lượt gợi ý đã thực sự hiển thị
SELECT COUNT(*) FROM recommendation_impressions WHERE displayed_at IS NOT NULL;

-- name: displayed_impressions.fact
SELECT COUNT(*) FROM fact_rec_impression WHERE displayed_at IS NOT NULL;

-- name: completed_revenue.source
-- desc: Doanh thu đơn completed (VND)
SELECT COALESCE(SUM(total), 0) FROM orders WHERE status = 'completed';

-- name: completed_revenue.fact
SELECT COALESCE(SUM(line_total), 0) FROM fact_order_item WHERE is_completed = 1;

-- name: valid_orders.source
-- desc: Số đơn hợp lệ (không hủy/từ chối) có ít nhất một món
SELECT COUNT(DISTINCT o.id) FROM orders AS o
JOIN order_items AS oi ON oi.order_id = o.id
WHERE o.status NOT IN ('cancelled', 'rejected');

-- name: valid_orders.fact
SELECT COUNT(DISTINCT order_id) FROM fact_order_item WHERE is_valid_order = 1;

-- name: sessions.source
-- desc: Số phiên (session_id, user_id) có sự kiện hoặc đơn
SELECT COUNT(*) FROM (
    SELECT session_id, user_id FROM interaction_events
    UNION
    SELECT session_id, user_id FROM orders
) AS s;

-- name: sessions.fact
SELECT COUNT(*) FROM fact_session;

-- name: reviews.source
-- desc: Số đánh giá
SELECT COUNT(*) FROM reviews;

-- name: reviews.fact
SELECT COUNT(*) FROM fact_review;
