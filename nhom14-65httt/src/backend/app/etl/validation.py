"""Data quality checks (bi/data_quality_checks.sql) and pass/fail rules for run_etl."""

from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from app.etl.attribution import is_attributed
from app.etl.fact_builders import ReconciliationResult, scalar
from app.etl.sql_files import load_queries
from app.orders.models import OrderItem

QUALITY_FILE = "data_quality_checks.sql"


@dataclass(frozen=True)
class QualityCheck:
    name: str
    description: str
    severity: str
    violations: int

    @property
    def passed(self) -> bool:
        return self.violations == 0


def attribution_consistency(db: Session) -> QualityCheck:
    """Python attribution rule and the SQL view flag must agree on every order line."""
    flags = dict(db.execute(text("SELECT fact_id, is_rec_attributed FROM fact_order_item")).all())
    items = db.scalars(select(OrderItem).options(joinedload(OrderItem.order))).all()
    mismatches = sum(
        1
        for item in items
        if bool(flags.get(item.id)) != is_attributed(db, item.order, item.menu_item_id)
    )
    return QualityCheck(
        name="attribution_consistency",
        description="Quy thuộc Python (etl/attribution.py) khác cờ is_rec_attributed của view",
        severity="error",
        violations=mismatches,
    )


def run_quality_checks(db: Session) -> list[QualityCheck]:
    checks = [
        QualityCheck(
            name=query.name,
            description=query.description,
            severity=query.severity,
            violations=int(scalar(db, query.sql) or 0),
        )
        for query in load_queries(QUALITY_FILE)
    ]
    checks.append(attribution_consistency(db))
    return checks


def validate_reconciliation(result: ReconciliationResult) -> None:
    if not result.passed:
        detail = ", ".join(f"{c.name}={c.fact}/{c.source}" for c in result.failures)
        raise RuntimeError(f"Reconciliation BI thất bại: {detail}")


def validate_quality(checks: list[QualityCheck]) -> None:
    errors = [c for c in checks if c.severity == "error" and not c.passed]
    if errors:
        detail = ", ".join(f"{c.name}={c.violations}" for c in errors)
        raise RuntimeError(f"Kiểm tra chất lượng dữ liệu thất bại: {detail}")
