"""Data quality checks (bi/data_quality_checks.sql) and pass/fail rules for run_etl."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.etl.attribution import bulk_attributed_impressions
from app.etl.fact_builders import ReconciliationResult, scalar
from app.etl.sql_files import load_queries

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
    """Compare both the flag and the winning impression, once per order line."""
    rows = db.execute(
        text("SELECT fact_id, is_rec_attributed, attributed_impression_id FROM fact_order_item")
    )
    actual = {item: (flag, imp) for item, flag, imp in rows}
    expected = bulk_attributed_impressions(db)
    mismatches = len(actual.keys() ^ expected.keys()) + sum(
        actual[item] != (int(expected[item] is not None), expected[item])
        for item in actual.keys() & expected.keys()
    )
    return QualityCheck(
        name="attribution_consistency",
        description="Dòng món thiếu hoặc sai cờ quy thuộc hay mã lượt hiển thị so với nguồn",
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
