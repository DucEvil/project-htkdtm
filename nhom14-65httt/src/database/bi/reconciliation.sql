-- Đối soát OLTP ↔ view BI. Mỗi cặp `<check>.source` / `<check>.fact` trả về MỘT số;
-- run_etl (app/etl/fact_builders.py) chạy file này và báo lỗi nếu hai số khác nhau.
-- SQL dùng cú pháp chung, chạy được trên cả PostgreSQL và SQLite.

-- name: order_items.source
-- desc: Số dòng món trong đơn
SELECT COUNT(*) FROM order_items;

-- name: order_items.fact
SELECT COUNT(*) FROM fact_order_item;

-- name: orders.source
-- desc: Số đơn ở mọi trạng thái, kể cả đơn hủy hoặc bị từ chối
SELECT COUNT(*) FROM orders;

-- name: orders.fact
SELECT COUNT(DISTINCT order_id) FROM fact_order_item;

-- name: order_statuses.source
-- desc: Mã đơn có trạng thái khớp ở tất cả các dòng món
SELECT COUNT(*) FROM orders;

-- name: order_statuses.fact
SELECT COUNT(*) FROM (
    SELECT o.id FROM orders AS o
    JOIN fact_order_item AS f ON f.order_id = o.id
    GROUP BY o.id, o.status
    HAVING COUNT(*) = SUM(CASE WHEN f.status = o.status THEN 1 ELSE 0 END)
) AS matched;

-- name: displayed_impressions.source
-- desc: Số lượt gợi ý đã thực sự hiển thị
SELECT COUNT(*) FROM recommendation_impressions WHERE displayed_at IS NOT NULL;

-- name: displayed_impressions.fact
SELECT COUNT(*) FROM fact_rec_impression WHERE displayed_at IS NOT NULL;

-- name: matched_impressions.source
-- desc: Vị trí gợi ý khớp cả mã yêu cầu, món, hạng và thời điểm hiển thị
SELECT COUNT(*) FROM recommendation_impressions;

-- name: matched_impressions.fact
SELECT COUNT(DISTINCT i.id) FROM recommendation_impressions AS i
JOIN fact_rec_impression AS f ON f.fact_id = i.id
WHERE i.request_id = f.request_id AND i.menu_item_id = f.menu_item_id AND i.rank = f.rank
  AND (i.displayed_at = f.displayed_at OR (i.displayed_at IS NULL AND f.displayed_at IS NULL));

-- name: clicked_impressions.source
-- desc: Lượt hiển thị có ít nhất một lần nhấp sau khi hiển thị
SELECT COUNT(DISTINCT i.id) FROM recommendation_impressions AS i
JOIN interaction_events AS e ON e.request_id = i.request_id AND e.menu_item_id = i.menu_item_id
WHERE e.event_type = 'click' AND e.occurred_at >= i.displayed_at;

-- name: clicked_impressions.fact
SELECT COUNT(*) FROM fact_rec_impression WHERE displayed_at IS NOT NULL AND was_clicked = 1;

-- name: carted_impressions.source
-- desc: Lượt hiển thị có thêm giỏ từ chính yêu cầu gợi ý
SELECT COUNT(DISTINCT i.id) FROM recommendation_impressions AS i
JOIN interaction_events AS e ON e.request_id = i.request_id AND e.menu_item_id = i.menu_item_id
WHERE e.event_type = 'add_to_cart' AND e.occurred_at >= i.displayed_at;

-- name: carted_impressions.fact
SELECT COUNT(*) FROM fact_rec_impression WHERE displayed_at IS NOT NULL AND was_added_to_cart = 1;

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
