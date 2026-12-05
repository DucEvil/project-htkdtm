-- Kiểm tra chất lượng dữ liệu. Mỗi truy vấn trả về SỐ DÒNG VI PHẠM (0 = đạt).
-- severity: error → run_etl thất bại; warning → chỉ cảnh báo.
-- Được dùng bởi app/etl/validation.py (run_etl) và GET /api/v1/admin/data-quality.
-- SQL dùng cú pháp chung, chạy được trên cả PostgreSQL và SQLite.

-- name: order_total_mismatch
-- desc: Đơn có tổng tiền khác tổng (số lượng × giá snapshot) của các món
-- severity: error
SELECT COUNT(*) FROM orders AS o
WHERE o.total <> (
    SELECT COALESCE(SUM(oi.quantity * oi.snapshot_price), 0)
    FROM order_items AS oi WHERE oi.order_id = o.id
);

-- name: order_without_items
-- desc: Đơn không có món nào
-- severity: error
SELECT COUNT(*) FROM orders AS o
WHERE NOT EXISTS (SELECT 1 FROM order_items AS oi WHERE oi.order_id = o.id);

-- name: order_without_history
-- desc: Đơn không có lịch sử trạng thái
-- severity: warning
SELECT COUNT(*) FROM orders AS o
WHERE NOT EXISTS (SELECT 1 FROM order_status_history AS h WHERE h.order_id = o.id);

-- name: order_item_orphan_menu_item
-- desc: Dòng món trỏ tới món không tồn tại
-- severity: error
SELECT COUNT(*) FROM order_items AS oi
WHERE NOT EXISTS (SELECT 1 FROM menu_items AS mi WHERE mi.id = oi.menu_item_id);

-- name: order_item_restaurant_mismatch
-- desc: Dòng món thuộc quán khác với quán của đơn
-- severity: error
SELECT COUNT(*) FROM order_items AS oi
JOIN orders AS o ON o.id = oi.order_id
JOIN menu_items AS mi ON mi.id = oi.menu_item_id
WHERE mi.restaurant_id <> o.restaurant_id;

-- name: click_without_displayed_impression
-- desc: Click gợi ý nhưng món chưa được ghi nhận hiển thị (làm sai CTR)
-- severity: error
SELECT COUNT(*) FROM interaction_events AS e
WHERE e.event_type = 'click' AND e.request_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM recommendation_impressions AS ri
      WHERE ri.request_id = e.request_id
        AND ri.menu_item_id = e.menu_item_id
        AND ri.displayed_at IS NOT NULL
  );

-- name: impression_displayed_before_request
-- desc: Lượt hiển thị có thời điểm trước khi tạo yêu cầu gợi ý
-- severity: warning
SELECT COUNT(*) FROM recommendation_impressions AS ri
JOIN recommendation_requests AS rr ON rr.id = ri.request_id
WHERE ri.displayed_at IS NOT NULL AND ri.displayed_at < rr.created_at;

-- name: event_occurred_after_received
-- desc: Sự kiện có occurred_at sau thời điểm server nhận (lệch đồng hồ client)
-- severity: warning
SELECT COUNT(*) FROM interaction_events WHERE occurred_at > received_at;

-- name: session_end_without_start
-- desc: Phiên có session_end nhưng không có session_start
-- severity: warning
SELECT COUNT(*) FROM fact_session
WHERE session_ended_at IS NOT NULL AND session_started_at IS NULL;

-- name: menu_item_non_positive_price
-- desc: Món có giá không dương
-- severity: error
SELECT COUNT(*) FROM menu_items WHERE price <= 0;

-- name: approved_restaurant_without_available_item
-- desc: Quán đã duyệt nhưng không có món nào đang bán
-- severity: warning
SELECT COUNT(*) FROM restaurants AS r
WHERE r.status = 'approved'
  AND NOT EXISTS (
      SELECT 1 FROM menu_items AS mi
      WHERE mi.restaurant_id = r.id AND mi.is_available = TRUE
  );

-- name: vendor_without_restaurant
-- desc: Tài khoản vendor chưa gắn với quán nào
-- severity: warning
SELECT COUNT(*) FROM users AS u
WHERE u.role = 'vendor'
  AND NOT EXISTS (SELECT 1 FROM restaurant_memberships AS m WHERE m.user_id = u.id);

-- name: available_item_ingredients_unverified
-- desc: Món đang bán nhưng chưa xác nhận nguyên liệu (ảnh hưởng lọc dị ứng)
-- severity: warning
SELECT COUNT(*) FROM menu_items
WHERE is_available = TRUE AND ingredients_verified = FALSE;
