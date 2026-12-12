"""BI views for Power BI on top of the OLTP schema."""

from collections.abc import Sequence

from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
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
            o.is_simulated
        FROM order_items AS oi
        JOIN orders AS o ON o.id = oi.order_id
        """
    )

    op.execute(
        """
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
            ) THEN 1 ELSE 0 END AS was_added_to_cart
        FROM recommendation_impressions AS ri
        JOIN recommendation_requests AS rr ON rr.id = ri.request_id
        """
    )

    op.execute(
        """
        CREATE VIEW fact_session AS
        SELECT
            s.session_id,
            s.user_id,
            s.session_started_at,
            s.session_ended_at,
            CASE WHEN s.has_rec_impression = 1 THEN 1 ELSE 0 END AS has_rec_impression,
            CASE WHEN s.has_rec_click = 1 THEN 1 ELSE 0 END AS has_rec_click,
            CASE WHEN s.has_valid_order = 1 THEN 1 ELSE 0 END AS has_valid_order,
            s.is_simulated
        FROM (
            SELECT
                COALESCE(ie.session_id, o.session_id) AS session_id,
                COALESCE(ie.user_id, o.user_id) AS user_id,
                MIN(CASE WHEN ie.event_type = 'session_start' THEN ie.occurred_at END)
                    AS session_started_at,
                MAX(CASE WHEN ie.event_type = 'session_end' THEN ie.occurred_at END)
                    AS session_ended_at,
                MAX(CASE WHEN ie.event_type = 'impression' THEN 1 ELSE 0 END)
                    AS has_rec_impression,
                MAX(CASE WHEN ie.event_type = 'click' THEN 1 ELSE 0 END)
                    AS has_rec_click,
                MAX(CASE WHEN o.status NOT IN ('cancelled', 'rejected') THEN 1 ELSE 0 END)
                    AS has_valid_order,
                MAX(CASE WHEN ie.is_simulated = TRUE OR o.is_simulated = TRUE THEN 1 ELSE 0 END)
                    AS is_simulated
            FROM interaction_events AS ie
            FULL OUTER JOIN orders AS o
                ON o.session_id = ie.session_id AND o.user_id = ie.user_id
            GROUP BY COALESCE(ie.session_id, o.session_id), COALESCE(ie.user_id, o.user_id)
        ) AS s
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS fact_session")
    op.execute("DROP VIEW IF EXISTS fact_rec_impression")
    op.execute("DROP VIEW IF EXISTS fact_order_item")
