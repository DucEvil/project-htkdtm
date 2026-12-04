"""Print BI reconciliation for the migration-backed views."""

from app.database import SessionLocal
from app.etl.fact_builders import reconcile
from app.etl.validation import validate_reconciliation


def main() -> None:
    with SessionLocal() as db:
        result = reconcile(db)
        validate_reconciliation(result)
        print(
            "BI reconciliation PASS "
            f"(orders={result.source_orders}, "
            f"order_items={result.fact_order_items}, "
            f"impressions={result.fact_impressions})"
        )


if __name__ == "__main__":
    main()
