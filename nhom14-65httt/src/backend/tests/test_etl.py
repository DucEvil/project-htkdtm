from app.etl.fact_builders import ReconciliationResult
from app.etl.validation import validate_reconciliation


def test_reconciliation_passes_when_fact_counts_match():
    result = ReconciliationResult(
        source_orders=2,
        source_order_items=3,
        source_impressions=4,
        fact_order_items=3,
        fact_impressions=4,
    )
    assert result.passed is True
    validate_reconciliation(result)


def test_reconciliation_rejects_order_item_mismatch():
    result = ReconciliationResult(
        source_orders=1,
        source_order_items=3,
        source_impressions=1,
        fact_order_items=2,
        fact_impressions=1,
    )
    assert result.passed is False

    try:
        validate_reconciliation(result)
    except RuntimeError as exc:
        assert "fact_order_items=2/3" in str(exc)
    else:
        raise AssertionError("Kỳ vọng reconciliation mismatch gây RuntimeError")


def test_reconciliation_rejects_impression_mismatch():
    result = ReconciliationResult(
        source_orders=1,
        source_order_items=1,
        source_impressions=5,
        fact_order_items=1,
        fact_impressions=4,
    )
    assert result.passed is False

    try:
        validate_reconciliation(result)
    except RuntimeError as exc:
        assert "fact_impressions=4/5" in str(exc)
    else:
        raise AssertionError("Kỳ vọng reconciliation mismatch gây RuntimeError")
