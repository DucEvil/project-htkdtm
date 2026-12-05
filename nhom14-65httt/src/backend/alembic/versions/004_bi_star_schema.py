"""Star schema for Power BI: dimension views, attribution flag and portable fact_session.

- Recreates fact_order_item with line_total, order_date_key (Vietnam day), validity flags
  and is_rec_attributed (last click on a recommended item, same user and session,
  within 30 minutes before the order; cancelled/rejected orders never count).
- Recreates fact_rec_impression with request_date_key.
- Recreates fact_session without FULL OUTER JOIN and adds add-to-cart/attribution flags.
- Adds fact_review and dimensions dim_date, dim_user (no PII), dim_restaurant, dim_dish.

Date keys use Asia/Ho_Chi_Minh (UTC+7, no DST), matching GET /vendor/stats.
"""

import importlib.util
from collections.abc import Sequence
from pathlib import Path

from alembic import op

revision: str = "004"
down_revision: str | None = "003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DIM_DATE_START = "2025-01-01"
DIM_DATE_END = "2028-12-31"
ATTRIBUTION_MINUTES = 30


def _is_postgres() -> bool:
    return op.get_context().dialect.name == "postgresql"


def _date_key(column: str) -> str:
    """Integer YYYYMMDD of a UTC timestamp, in Vietnam local time."""
    if _is_postgres():
        return f"CAST(to_char({column} AT TIME ZONE 'Asia/Ho_Chi_Minh', 'YYYYMMDD') AS INTEGER)"
    return f"CAST(strftime('%Y%m%d', {column}, '+7 hours') AS INTEGER)"


def _within_window(click: str, order: str) -> str:
    """click <= order AND click >= order - 30 minutes."""
    if _is_postgres():
        return (
            f"{click} <= {order} AND {click} >= {order} - INTERVAL '{ATTRIBUTION_MINUTES} minutes'"
        )
    return (
        f"julianday({click}) <= julianday({order}) "
        f"AND ROUND((julianday({order}) - julianday({click})) * 86400000.0) "
        f"<= {ATTRIBUTION_MINUTES * 60000}"
    )


def _dim_date_sql() -> str:
    if _is_postgres():
        return f"""
        CREATE VIEW dim_date AS
        SELECT
            CAST(to_char(d, 'YYYYMMDD') AS INTEGER) AS date_key,
            CAST(d AS DATE) AS full_date,
            CAST(EXTRACT(DAY FROM d) AS INTEGER) AS day_of_month,
            CAST(EXTRACT(MONTH FROM d) AS INTEGER) AS month,
            CAST(EXTRACT(QUARTER FROM d) AS INTEGER) AS quarter,
            CAST(EXTRACT(YEAR FROM d) AS INTEGER) AS year,
            CAST(EXTRACT(ISODOW FROM d) AS INTEGER) AS iso_weekday,
            CASE WHEN EXTRACT(ISODOW FROM d) IN (6, 7) THEN 1 ELSE 0 END AS is_weekend
        FROM generate_series(
            DATE '{DIM_DATE_START}', DATE '{DIM_DATE_END}', INTERVAL '1 day'
        ) AS d
        """
    return f"""
    CREATE VIEW dim_date AS
    WITH RECURSIVE days(d) AS (
        SELECT date('{DIM_DATE_START}')
        UNION ALL
        SELECT date(d, '+1 day') FROM days WHERE d < date('{DIM_DATE_END}')
    )
    SELECT
        CAST(strftime('%Y%m%d', d) AS INTEGER) AS date_key,
        d AS full_date,
        CAST(strftime('%d', d) AS INTEGER) AS day_of_month,
        CAST(strftime('%m', d) AS INTEGER) AS month,
        (CAST(strftime('%m', d) AS INTEGER) + 2) / 3 AS quarter,
        CAST(strftime('%Y', d) AS INTEGER) AS year,
        ((CAST(strftime('%w', d) AS INTEGER) + 6) % 7) + 1 AS iso_weekday,
        CASE WHEN strftime('%w', d) IN ('0', '6') THEN 1 ELSE 0 END AS is_weekend
    FROM days
    """


def _fact_order_item_sql() -> str:
    return f"""
    CREATE VIEW fact_order_item AS
    SELECT
        oi.id AS fact_id,
        oi.order_id,
        oi.menu_item_id,
        oi.quantity,
        oi.snapshot_price,
        oi.snapshot_name,
        o.user_id,
        o.restaurant_id,
        o.status,
        o.session_id,
        o.created_at,
        o.is_simulated,
        oi.quantity * oi.snapshot_price AS line_total,
        {_date_key("o.created_at")} AS order_date_key,
        CASE WHEN o.status NOT IN ('cancelled', 'rejected') THEN 1 ELSE 0 END AS is_valid_order,
        CASE WHEN o.status = 'completed' THEN 1 ELSE 0 END AS is_completed,
        CASE WHEN o.status NOT IN ('cancelled', 'rejected') AND EXISTS (
            SELECT 1 FROM interaction_events AS click
            WHERE click.session_id = o.session_id
              AND click.user_id = o.user_id
              AND click.menu_item_id = oi.menu_item_id
              AND click.request_id IS NOT NULL
              AND click.event_type = 'click'
              AND {_within_window("click.occurred_at", "o.created_at")}
        ) THEN 1 ELSE 0 END AS is_rec_attributed
    FROM order_items AS oi
    JOIN orders AS o ON o.id = oi.order_id
    """


def _fact_rec_impression_sql() -> str:
    return f"""
    CREATE VIEW fact_rec_impression AS
    SELECT
        ri.id AS fact_id,
        ri.request_id,
        ri.menu_item_id,
        ri.rank,
        ri.displayed_at,
        rr.user_id,
        rr.session_id,
        rr.algorithm_version,
        rr.created_at AS request_created_at,
        rr.is_simulated,
        CASE WHEN EXISTS (
            SELECT 1 FROM interaction_events AS click
            WHERE click.request_id = ri.request_id
              AND click.menu_item_id = ri.menu_item_id
              AND click.event_type = 'click'
        ) THEN 1 ELSE 0 END AS was_clicked,
        CASE WHEN EXISTS (
            SELECT 1 FROM interaction_events AS cart
            WHERE cart.request_id = ri.request_id
              AND cart.menu_item_id = ri.menu_item_id
              AND cart.event_type = 'add_to_cart'
        ) THEN 1 ELSE 0 END AS was_added_to_cart,
        {_date_key("rr.created_at")} AS request_date_key
    FROM recommendation_impressions AS ri
    JOIN recommendation_requests AS rr ON rr.id = ri.request_id
    """


FACT_SESSION = """
CREATE VIEW fact_session AS
WITH session_keys AS (
    SELECT session_id, user_id FROM interaction_events
    UNION
    SELECT session_id, user_id FROM orders
)
SELECT
    k.session_id,
    k.user_id,
    (SELECT MIN(e.occurred_at) FROM interaction_events AS e
     WHERE e.session_id = k.session_id AND e.user_id = k.user_id
       AND e.event_type = 'session_start') AS session_started_at,
    (SELECT MAX(e.occurred_at) FROM interaction_events AS e
     WHERE e.session_id = k.session_id AND e.user_id = k.user_id
       AND e.event_type = 'session_end') AS session_ended_at,
    CASE WHEN EXISTS (
        SELECT 1 FROM interaction_events AS e
        WHERE e.session_id = k.session_id AND e.user_id = k.user_id
          AND e.event_type = 'impression'
    ) THEN 1 ELSE 0 END AS has_rec_impression,
    CASE WHEN EXISTS (
        SELECT 1 FROM interaction_events AS e
        WHERE e.session_id = k.session_id AND e.user_id = k.user_id
          AND e.event_type = 'click'
    ) THEN 1 ELSE 0 END AS has_rec_click,
    CASE WHEN EXISTS (
        SELECT 1 FROM interaction_events AS e
        WHERE e.session_id = k.session_id AND e.user_id = k.user_id
          AND e.event_type = 'add_to_cart'
    ) THEN 1 ELSE 0 END AS has_add_to_cart,
    CASE WHEN EXISTS (
        SELECT 1 FROM orders AS o
        WHERE o.session_id = k.session_id AND o.user_id = k.user_id
          AND o.status NOT IN ('cancelled', 'rejected')
    ) THEN 1 ELSE 0 END AS has_valid_order,
    CASE WHEN EXISTS (
        SELECT 1 FROM fact_order_item AS f
        WHERE f.session_id = k.session_id AND f.user_id = k.user_id
          AND f.is_rec_attributed = 1
    ) THEN 1 ELSE 0 END AS has_attributed_order,
    (SELECT COUNT(*) FROM orders AS o
     WHERE o.session_id = k.session_id AND o.user_id = k.user_id) AS order_count,
    CASE WHEN EXISTS (
        SELECT 1 FROM interaction_events AS e
        WHERE e.session_id = k.session_id AND e.user_id = k.user_id
          AND e.is_simulated = TRUE
    ) OR EXISTS (
        SELECT 1 FROM orders AS o
        WHERE o.session_id = k.session_id AND o.user_id = k.user_id
          AND o.is_simulated = TRUE
    ) THEN 1 ELSE 0 END AS is_simulated
FROM session_keys AS k
"""


def _fact_review_sql() -> str:
    return f"""
    CREATE VIEW fact_review AS
    SELECT
        rv.id AS fact_id,
        rv.order_id,
        rv.menu_item_id,
        o.restaurant_id,
        rv.user_id,
        rv.rating,
        rv.created_at,
        {_date_key("rv.created_at")} AS review_date_key,
        rv.is_simulated
    FROM reviews AS rv
    JOIN orders AS o ON o.id = rv.order_id
    """


def _dim_user_sql() -> str:
    # Pseudonymous: only the surrogate id; no email, name or coordinates.
    return f"""
    CREATE VIEW dim_user AS
    SELECT
        u.id AS user_id,
        u.role,
        {_date_key("u.created_at")} AS signup_date_key,
        CASE WHEN EXISTS (
            SELECT 1 FROM preferences AS p WHERE p.user_id = u.id
        ) THEN 1 ELSE 0 END AS has_preference,
        u.is_simulated
    FROM users AS u
    """


DIM_RESTAURANT = """
CREATE VIEW dim_restaurant AS
SELECT
    r.id AS restaurant_id,
    r.name AS restaurant_name,
    r.status,
    r.accepting_orders,
    r.delivery_radius_km,
    r.opens_at,
    r.closes_at,
    r.is_simulated
FROM restaurants AS r
"""

DIM_DISH = """
CREATE VIEW dim_dish AS
SELECT
    mi.id AS menu_item_id,
    mi.restaurant_id,
    mi.name AS menu_item_name,
    mi.price AS current_price,
    mi.is_available,
    mi.canonical_dish_id,
    cd.name AS canonical_dish_name,
    cd.region,
    cd.spice_level,
    cd.method,
    mi.is_simulated
FROM menu_items AS mi
JOIN canonical_dishes AS cd ON cd.id = mi.canonical_dish_id
"""

NEW_VIEWS = (
    "dim_dish",
    "dim_restaurant",
    "dim_user",
    "dim_date",
    "fact_review",
)


def upgrade() -> None:
    op.execute("DROP VIEW IF EXISTS fact_session")
    op.execute("DROP VIEW IF EXISTS fact_rec_impression")
    op.execute("DROP VIEW IF EXISTS fact_order_item")

    op.execute(_fact_order_item_sql())
    op.execute(_fact_rec_impression_sql())
    op.execute(FACT_SESSION)
    op.execute(_fact_review_sql())
    op.execute(_dim_date_sql())
    op.execute(_dim_user_sql())
    op.execute(DIM_RESTAURANT)
    op.execute(DIM_DISH)


def _revision_003():
    path = Path(__file__).with_name("003_bi_views.py")
    spec = importlib.util.spec_from_file_location("_bi_views_003", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def downgrade() -> None:
    for name in NEW_VIEWS:
        op.execute(f"DROP VIEW IF EXISTS {name}")
    op.execute("DROP VIEW IF EXISTS fact_session")
    op.execute("DROP VIEW IF EXISTS fact_rec_impression")
    op.execute("DROP VIEW IF EXISTS fact_order_item")
    _revision_003().upgrade()
