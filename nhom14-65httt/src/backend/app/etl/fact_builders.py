from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ReconciliationResult:
    source_orders: int
    source_order_items: int
    source_impressions: int
    fact_order_items: int
    fact_impressions: int

    @property
    def passed(self) -> bool:
        return (
            self.source_order_items == self.fact_order_items
            and self.source_impressions == self.fact_impressions
        )


def reconcile(db: Session) -> ReconciliationResult:
    def scalar(sql: str) -> int:
        return int(db.execute(text(sql)).scalar_one())

    source_orders = scalar("SELECT COUNT(*) FROM orders")
    source_order_items = scalar("SELECT COUNT(*) FROM order_items")
    source_impressions = scalar(
        "SELECT COUNT(*) FROM recommendation_impressions WHERE displayed_at IS NOT NULL"
    )
    fact_order_items = scalar("SELECT COUNT(*) FROM fact_order_item")
    fact_impressions = scalar(
        "SELECT COUNT(*) FROM fact_rec_impression WHERE displayed_at IS NOT NULL"
    )
    return ReconciliationResult(
        source_orders=source_orders,
        source_order_items=source_order_items,
        source_impressions=source_impressions,
        fact_order_items=fact_order_items,
        fact_impressions=fact_impressions,
    )
