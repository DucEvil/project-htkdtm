"""Khởi tạo Superset bằng tác vụ một lần của Docker Compose."""

import argparse
import os
import subprocess
from pathlib import Path

import psycopg2
from psycopg2 import sql
from sqlalchemy.engine import URL

VIEWS = (
    "dim_date",
    "dim_user",
    "dim_restaurant",
    "dim_dish",
    "fact_order_item",
    "fact_rec_impression",
    "fact_session",
    "fact_review",
)


def secret(name):
    return Path(f"/run/secrets/superset_{name}").read_text(encoding="ascii").strip()


def provision(database, views):
    if database == "vv_superset" or os.environ["POSTGRES_USER"] in ("vv_metadata", "vv_reader"):
        raise ValueError("Tên tài khoản hoặc database trùng với cấu hình Superset.")
    connection = psycopg2.connect(
        host="db",
        dbname=database,
        user=os.environ["POSTGRES_USER"],
        password=os.environ.pop("POSTGRES_PASSWORD"),
    )
    try:
        connection.autocommit = True  # CREATE DATABASE chạy ngoài transaction.
        with connection.cursor() as cur:
            for role, key in (("vv_metadata", "metadata"), ("vv_reader", "reader")):
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
                if cur.fetchone() is None:
                    cur.execute(
                        sql.SQL("CREATE ROLE {} LOGIN PASSWORD %s").format(sql.Identifier(role)),
                        (secret(key),),
                    )
            cur.execute("SELECT 1 FROM pg_database WHERE datname = 'vv_superset'")
            if cur.fetchone() is None:
                cur.execute("CREATE DATABASE vv_superset OWNER vv_metadata")
            cur.execute("REVOKE CONNECT ON DATABASE vv_superset FROM PUBLIC")
            cur.execute("ALTER ROLE vv_reader SET default_transaction_read_only = on")
            cur.execute("GRANT USAGE ON SCHEMA public TO vv_reader")
            cur.execute(
                sql.SQL("GRANT SELECT ON {} TO vv_reader").format(
                    sql.SQL(", ").join(sql.Identifier("public", name) for name in views)
                )
            )
            cur.execute(
                "SELECT table_name FROM information_schema.role_table_grants "
                "WHERE grantee = 'vv_reader' AND table_schema = 'public' "
                "AND privilege_type = 'SELECT'"
            )
            if {row[0] for row in cur.fetchall()} != set(views):
                raise RuntimeError("Quyền đọc view BI không khớp danh sách cho phép.")
    finally:
        connection.close()


def register(database, views, sample):
    from superset.app import create_app

    with create_app().app_context():
        from dashboard import CATALOG, CATALOG_SQL, create_dashboard
        from superset.connectors.sqla.models import SqlaTable
        from superset.extensions import db, security_manager
        from superset.models.core import Database

        admin = security_manager.find_user(username="admin")
        if not admin:
            admin = security_manager.add_user(
                "admin",
                "Vị Việt",
                "BI",
                "admin@viviet.local",
                security_manager.find_role("Admin"),
                password=secret("admin"),
            )
        if not admin:
            raise RuntimeError("Không tạo được tài khoản quản trị Superset.")
        name = "Vị Việt BI · Mô phỏng" if sample else "Vị Việt BI"
        source = db.session.query(Database).filter_by(database_name=name).one_or_none()
        if source is None:
            source = Database(database_name=name, expose_in_sqllab=True, allow_dml=False)
            db.session.add(source)
        url = URL.create(
            "postgresql+psycopg2",
            username="vv_reader",
            password=secret("reader"),
            host="db",
            port=5432,
            database=database,
        )
        source.set_sqlalchemy_uri(url.render_as_string(hide_password=False))
        db.session.flush()
        virtual = {CATALOG: CATALOG_SQL}
        if sample:
            from sample_dashboard import VIRTUAL_DATASETS, create_sample_dashboard

            virtual = VIRTUAL_DATASETS
            create_dashboard = create_sample_dashboard
        datasets = {}
        for name in (*views, *virtual):
            spec = dict(database_id=source.id, schema="public", table_name=name)
            dataset = db.session.query(SqlaTable).filter_by(**spec).one_or_none()
            if dataset is None:
                dataset = SqlaTable(database=source, owners=[admin], **spec)
                if name in virtual:
                    dataset.sql = virtual[name]
                db.session.add(dataset)
                db.session.flush()
                dataset.fetch_metadata()
            elif sample and name in virtual and dataset.sql != virtual[name]:
                dataset.sql = virtual[name]
                db.session.flush()
                dataset.fetch_metadata()
            datasets[name] = dataset
        create_dashboard(db.session, datasets, admin)
        db.session.commit()
        print(f"Đã kết nối {database} với {len(views)} view và {len(virtual)} tập dữ liệu ảo.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", action="store_true", help="Đăng ký riêng báo cáo 100 đơn")
    sample = parser.parse_args().sample
    database = "viviet_bi_sample" if sample else os.environ["POSTGRES_DB"]
    views = (*VIEWS, "sample_rejections") if sample else VIEWS
    provision(database, views)
    subprocess.run(["superset", "db", "upgrade"], check=True)
    subprocess.run(["superset", "init"], check=True)
    register(database, views, sample)
