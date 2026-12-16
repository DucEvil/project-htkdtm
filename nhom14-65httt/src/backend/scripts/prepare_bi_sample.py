"""Dựng bộ BI có thể chạy lại trên database riêng của PostgreSQL trong Compose."""

import os
import subprocess
import sys
from datetime import datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

from app.config import settings
from app.etl.fact_builders import reconcile
from app.etl.validation import run_quality_checks, validate_quality, validate_reconciliation
from scripts.seed_bi_sample import generate

DATABASE = "viviet_bi_sample"
MARKER = "Vị Việt BI · seed 2026 · 2026-12-05T13:42:52+07:00"
END_AT = datetime.fromisoformat("2026-12-05T13:42:52+07:00")

# Giới hạn dữ liệu Superset được phép xem. Không chuyển văn bản tự do lên dashboard.
REJECTIONS = """
CREATE OR REPLACE VIEW public.sample_rejections AS
SELECT o.id AS order_id, o.created_at,
       CASE h.reason
         WHEN 'Quán hết món (mô phỏng)' THEN 'Hết món'
         WHEN 'Quán quá tải đơn (mô phỏng)' THEN 'Quá tải đơn'
         ELSE 'Khác'
       END AS reason
FROM orders o
LEFT JOIN LATERAL (
    SELECT reason FROM order_status_history
    WHERE order_id = o.id AND status = 'rejected'
    ORDER BY created_at DESC, id DESC LIMIT 1
) h ON TRUE
WHERE o.is_simulated AND o.status = 'rejected'
"""


def ensure_database(server: Engine) -> None:
    """Không ghi vào database ứng dụng hay tái sử dụng database trùng tên của người khác."""
    if server.dialect.name != "postgresql" or server.url.database == DATABASE:
        raise RuntimeError("Hãy chạy công cụ từ backend Compose kết nối PostgreSQL ứng dụng.")
    with server.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        row = connection.execute(
            text(
                "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname=:name"
            ),
            {"name": DATABASE},
        ).first()
        if row is None:
            connection.exec_driver_sql(f"CREATE DATABASE {DATABASE}")
            connection.execute(
                text(f"COMMENT ON DATABASE {DATABASE} IS :marker"), {"marker": MARKER}
            )
        elif row[0] != MARKER:
            raise RuntimeError(
                "Database trùng tên, thiếu dấu nhận diện bộ mẫu. Giữ nguyên dữ liệu."
            )


def prepare(sample: Engine) -> None:
    with Session(sample) as db, db.begin():
        name, marker = db.execute(
            text(
                "SELECT datname, shobj_description(oid, 'pg_database') FROM pg_database "
                "WHERE datname=current_database()"
            )
        ).one()
        if (name, marker) != (DATABASE, MARKER):
            raise RuntimeError("Sai database mẫu.")
        db.execute(text("SELECT pg_advisory_xact_lock(65142026)"))
        if not db.scalar(text("SELECT COUNT(*) FROM users")):
            generate(db, seed=2026, end=END_AT)
        count, simulated = db.execute(
            text("SELECT COUNT(*), COUNT(*) FILTER (WHERE is_simulated) FROM orders")
        ).one()
        if count != 100 or simulated != count:
            raise RuntimeError("Bộ mẫu không đủ 100 đơn mô phỏng. Không ghi đè dữ liệu.")
        db.execute(text(REJECTIONS))
        result = reconcile(db)
        validate_reconciliation(result)
        validate_quality(run_quality_checks(db))
        print(f"{name} · {count} đơn mô phỏng · {len(result.checks)} cặp đối soát khớp")


def main() -> None:
    url = make_url(settings.database_url)
    if url.host != "db" or url.get_backend_name() != "postgresql":
        raise RuntimeError(
            "Chạy bằng docker compose exec backend python -m scripts.prepare_bi_sample"
        )
    ensure_database(create_engine(url))
    target = url.set(database=DATABASE)
    env = {**os.environ, "DATABASE_URL": target.render_as_string(hide_password=False)}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
    prepare(create_engine(target))
    subprocess.run(
        [sys.executable, "-m", "app.etl.run_etl", "--include-simulated"], env=env, check=True
    )


if __name__ == "__main__":
    main()
