"""Validate the BI layer: reconciliation, data quality and KPI summary.

Usage: ``python -m app.etl.run_etl [--include-simulated]`` (or ``make etl``).
Exits 1 when a reconciliation pair differs or an error-level quality check has
violations. The BI layer is made of views (revisions 003–005), so there is nothing
to load and the command is idempotent. KPIs exclude simulated data unless
``--include-simulated`` is given.
"""

import argparse
import sys

from app.database import SessionLocal
from app.etl.fact_builders import reconcile
from app.etl.kpi import compute_kpis
from app.etl.validation import run_quality_checks, validate_quality, validate_reconciliation


def _format_kpi(name: str, value: float | None) -> str:
    if value is None:
        return "n/a"
    if name in {"completed_revenue", "average_order_value"}:
        return f"{value:,.0f} đ"
    if name == "average_rating":
        return f"{value:.2f}"
    return f"{value:.2%}"


def main(argv: list[str] | tuple[str, ...] = ()) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra lớp BI")
    parser.add_argument(
        "--include-simulated",
        action="store_true",
        help="Tính KPI trên cả dữ liệu mô phỏng (is_simulated = TRUE).",
    )
    args = parser.parse_args(list(argv))
    with SessionLocal() as db:
        # Tất cả truy vấn đối chiếu nhìn cùng một ảnh chụp dù có đơn mới trong lúc chạy.
        if db.get_bind().dialect.name == "postgresql":
            db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            db.connection().exec_driver_sql("SET TRANSACTION READ ONLY")
        elif db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN")
        result = reconcile(db)
        quality = run_quality_checks(db)
        kpis = compute_kpis(db, include_simulated=args.include_simulated)

    print("== Đối soát OLTP ↔ view BI")
    for check in result.checks:
        mark = "PASS" if check.passed else "FAIL"
        print(f"  [{mark}] {check.name}: nguồn={check.source} fact={check.fact}")

    print("== Chất lượng dữ liệu")
    for check in quality:
        mark = "PASS" if check.passed else check.severity.upper()
        print(f"  [{mark}] {check.name}: {check.violations} — {check.description}")

    scope = "gồm cả dữ liệu mô phỏng" if args.include_simulated else "loại dữ liệu mô phỏng"
    print(f"== KPI ({scope})")
    for kpi in kpis:
        print(f"  {kpi.name}: {_format_kpi(kpi.name, kpi.value)} — {kpi.description}")

    errors = []
    for validate, arg in ((validate_reconciliation, result), (validate_quality, quality)):
        try:
            validate(arg)
        except RuntimeError as exc:
            errors.append(str(exc))
    if errors:
        print("ETL FAIL: " + "; ".join(errors), file=sys.stderr)
        return 1
    print("ETL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
