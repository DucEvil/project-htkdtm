def validate_reconciliation(result) -> None:
    if not result.passed:
        raise RuntimeError(
            "Reconciliation BI thất bại: "
            f"fact_order_items={result.fact_order_items}/{result.source_order_items}, "
            f"fact_impressions={result.fact_impressions}/{result.source_impressions}"
        )
