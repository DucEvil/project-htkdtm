"""Trace the winning impression and wait for the session observation window."""

from pathlib import Path

from alembic import op, util

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def _previous():
    return util.load_python_file(str(Path(__file__).parent), "004_bi_star_schema.py")


def _sqlite_us(column: str) -> str:
    # SQLAlchemy stores UTC as YYYY-MM-DD HH:MM:SS.ffffff. julianday rounds to ms.
    return (
        f"(CAST(strftime('%s', substr({column}, 1, 19)) AS INTEGER) * 1000000"
        f" + CAST(substr(substr({column}, 21) || '000000', 1, 6) AS INTEGER))"
    )


def _order_sql(pg: bool) -> str:
    date_key = _previous()._date_key("o.created_at")
    if pg:
        window = "c.occurred_at BETWEEN o.created_at - INTERVAL '30 minutes' AND o.created_at"
    else:
        order = _sqlite_us("o.created_at")
        window = f"{_sqlite_us('c.occurred_at')} BETWEEN {order} - 1800000000 AND {order}"
    return f"""
    SELECT oi.id AS fact_id, oi.order_id, oi.menu_item_id, oi.quantity,
           oi.snapshot_price, oi.snapshot_name, o.user_id, o.restaurant_id,
           o.status, o.session_id, o.created_at, o.is_simulated,
           oi.quantity * oi.snapshot_price AS line_total,
           {date_key} AS order_date_key,
           CASE WHEN o.status NOT IN ('cancelled', 'rejected') THEN 1 ELSE 0 END AS is_valid_order,
           CASE WHEN o.status = 'completed' THEN 1 ELSE 0 END AS is_completed,
           CASE WHEN ri.id IS NOT NULL THEN 1 ELSE 0 END AS is_rec_attributed,
           ri.id AS attributed_impression_id,
           CASE WHEN chosen.is_simulated OR ri.is_simulated OR rr.is_simulated
                THEN 1 ELSE 0 END AS is_attribution_simulated,
           CASE WHEN o.status <> 'cancelled' OR EXISTS (
               SELECT 1 FROM order_status_history AS h
               WHERE h.order_id = o.id AND h.status = 'confirmed'
           ) THEN 1 ELSE 0 END AS is_completion_eligible
    FROM order_items AS oi
    JOIN orders AS o ON o.id = oi.order_id
    LEFT JOIN interaction_events AS chosen ON chosen.event_id = (
        SELECT c.event_id FROM interaction_events AS c
        JOIN recommendation_impressions AS i
          ON i.request_id = c.request_id AND i.menu_item_id = c.menu_item_id
        WHERE o.status NOT IN ('cancelled', 'rejected')
          AND c.session_id = o.session_id AND c.user_id = o.user_id
          AND c.menu_item_id = oi.menu_item_id AND c.event_type = 'click'
          AND i.displayed_at <= c.occurred_at AND {window}
        ORDER BY c.occurred_at DESC, c.event_id DESC LIMIT 1
    )
    LEFT JOIN recommendation_impressions AS ri
      ON ri.request_id = chosen.request_id AND ri.menu_item_id = chosen.menu_item_id
    LEFT JOIN recommendation_requests AS rr ON rr.id = chosen.request_id
    """


def _impression_sql() -> str:
    date_key = _previous()._date_key("rr.created_at")
    return f"""
    SELECT ri.id AS fact_id, ri.request_id, ri.menu_item_id, ri.rank, ri.displayed_at,
           rr.user_id, rr.session_id, rr.algorithm_version, rr.created_at AS request_created_at,
           (rr.is_simulated OR ri.is_simulated OR EXISTS (
               SELECT 1 FROM interaction_events AS e
               WHERE e.request_id = ri.request_id AND e.menu_item_id = ri.menu_item_id
                 AND e.is_simulated AND e.event_type IN ('impression', 'click', 'add_to_cart')
           )) AS is_simulated,
           CASE WHEN EXISTS (
               SELECT 1 FROM interaction_events AS e
               WHERE e.request_id = ri.request_id AND e.menu_item_id = ri.menu_item_id
                 AND e.event_type = 'click' AND ri.displayed_at <= e.occurred_at
           ) THEN 1 ELSE 0 END AS was_clicked,
           CASE WHEN EXISTS (
               SELECT 1 FROM interaction_events AS e
               WHERE e.request_id = ri.request_id AND e.menu_item_id = ri.menu_item_id
                 AND e.event_type = 'add_to_cart' AND ri.displayed_at <= e.occurred_at
           ) THEN 1 ELSE 0 END AS was_added_to_cart,
           {date_key} AS request_date_key
    FROM recommendation_impressions AS ri
    JOIN recommendation_requests AS rr ON rr.id = ri.request_id
    """


def _session_sql(pg: bool) -> str:
    cutoff = (
        "CURRENT_TIMESTAMP - INTERVAL '30 minutes'"
        if pg
        else "strftime('%Y-%m-%d %H:%M:%f', 'now', '-30 minutes') || '000'"
    )
    return f"""
    WITH events AS (
        SELECT session_id, user_id,
               MIN(CASE WHEN event_type = 'session_start' THEN occurred_at END) AS started,
               MAX(CASE WHEN event_type = 'session_end' THEN occurred_at END) AS ended,
               MAX(CASE WHEN event_type = 'impression' THEN 1 ELSE 0 END) AS displayed,
               MAX(CASE WHEN event_type = 'click' THEN 1 ELSE 0 END) AS clicked,
               MAX(CASE WHEN event_type = 'add_to_cart' THEN 1 ELSE 0 END) AS carted,
               MAX(CASE WHEN event_type IN ('impression', 'click')
                        THEN occurred_at END) AS last_rec,
               MAX(CASE WHEN is_simulated THEN 1 ELSE 0 END) AS simulated
        FROM interaction_events GROUP BY session_id, user_id
    ), purchases AS (
        SELECT session_id, user_id, COUNT(*) AS order_count,
               MAX(CASE WHEN status NOT IN ('cancelled', 'rejected') THEN 1 ELSE 0 END) AS valid,
               MAX(CASE WHEN is_simulated THEN 1 ELSE 0 END) AS simulated
        FROM orders GROUP BY session_id, user_id
    ), session_keys AS (
        SELECT session_id, user_id FROM events
        UNION
        SELECT session_id, user_id FROM purchases
    )
    SELECT k.session_id, k.user_id, e.started AS session_started_at, e.ended AS session_ended_at,
           COALESCE(e.displayed, 0) AS has_rec_impression,
           COALESCE(e.clicked, 0) AS has_rec_click,
           COALESCE(e.carted, 0) AS has_add_to_cart,
           COALESCE(p.valid, 0) AS has_valid_order,
           CASE WHEN EXISTS (
               SELECT 1 FROM fact_order_item AS f
               WHERE f.session_id = k.session_id AND f.user_id = k.user_id
                 AND f.is_rec_attributed = 1
           ) THEN 1 ELSE 0 END AS has_attributed_order,
           COALESCE(p.order_count, 0) AS order_count,
           CASE WHEN e.simulated = 1 OR p.simulated = 1 THEN 1 ELSE 0 END AS is_simulated,
           CASE WHEN e.displayed = 1 AND e.last_rec <= {cutoff}
                THEN 1 ELSE 0 END AS is_observation_complete
    FROM session_keys AS k
    LEFT JOIN events AS e USING (session_id, user_id)
    LEFT JOIN purchases AS p USING (session_id, user_id)
    """


def _drop_views() -> None:
    op.execute("DROP VIEW IF EXISTS fact_session")
    op.execute("DROP VIEW IF EXISTS fact_order_item")
    op.execute("DROP VIEW IF EXISTS fact_rec_impression")


def upgrade() -> None:
    pg = op.get_context().dialect.name == "postgresql"
    # Append columns in place on PostgreSQL to preserve Power BI reader grants.
    if not pg:
        _drop_views()
    create = "CREATE OR REPLACE VIEW" if pg else "CREATE VIEW"
    op.execute(f"{create} fact_order_item AS {_order_sql(pg)}")
    op.execute(f"{create} fact_rec_impression AS {_impression_sql()}")
    op.execute(f"{create} fact_session AS {_session_sql(pg)}")


def downgrade() -> None:
    previous = _previous()
    _drop_views()
    op.execute(previous._fact_order_item_sql())
    op.execute(previous._fact_rec_impression_sql())
    op.execute(previous.FACT_SESSION)
