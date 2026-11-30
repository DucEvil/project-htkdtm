"""Opt-in integration tests for the isolated PostgreSQL 16 test database fixture."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.config import settings
from tests.postgres_test_support import (
    EXPECTED_MAJOR_VERSION,
    OPT_IN_ENV_VAR,
    RESERVED_DB_NAMES,
    TEMP_DB_PREFIX,
    PostgresTestDatabase,
    create_maintenance_engine,
    is_postgres_tests_enabled,
    managed_postgres_test_db,
    validate_local_postgres_url,
)

pytestmark = [
    pytest.mark.postgresql,
    pytest.mark.skipif(
        not is_postgres_tests_enabled(),
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL integration fixture tests.",
    ),
]


def _database_exists(maint_engine, db_name: str) -> bool:
    with maint_engine.connect() as conn:
        result = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": db_name},
        ).scalar_one_or_none()
        return result == 1


def test_postgres_test_db_fixture_provides_isolated_empty_pg16_database(
    postgres_test_db: PostgresTestDatabase,
) -> None:
    assert postgres_test_db.engine.dialect.name == "postgresql"
    assert postgres_test_db.name.startswith(TEMP_DB_PREFIX)
    assert postgres_test_db.name not in RESERVED_DB_NAMES

    with postgres_test_db.engine.begin() as conn:
        current_db = conn.execute(text("SELECT current_database()")).scalar_one()
        assert current_db == postgres_test_db.name
        assert current_db not in RESERVED_DB_NAMES

        version_num = int(str(conn.execute(text("SHOW server_version_num")).scalar_one()))
        assert version_num // 10000 == EXPECTED_MAJOR_VERSION

        # Fixture must NOT auto-run Alembic migrations or Base.metadata.create_all()
        existing_tables = (
            conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
                )
            )
            .scalars()
            .all()
        )
        assert existing_tables == []

        # Minimal isolated write/read probe strictly inside the verified temp database
        conn.execute(text("CREATE TABLE fixture_smoke (id INTEGER PRIMARY KEY, label TEXT)"))
        conn.execute(
            text("INSERT INTO fixture_smoke (id, label) VALUES (:id, :label)"),
            {"id": 1, "label": "isolated-ok"},
        )
        row_label = conn.execute(
            text("SELECT label FROM fixture_smoke WHERE id = :id"),
            {"id": 1},
        ).scalar_one()
        assert row_label == "isolated-ok"


def test_managed_postgres_test_db_cleans_up_on_normal_exit_and_exception() -> None:
    validated_url = validate_local_postgres_url(settings.database_url)
    maint_engine = create_maintenance_engine(
        validated_url,
        connect_timeout=settings.POSTGRES_CONNECT_TIMEOUT,
    )
    try:
        # 1. Normal exit cleanup
        with managed_postgres_test_db() as test_db:
            normal_db_name = test_db.name
            assert _database_exists(maint_engine, normal_db_name) is True
        assert _database_exists(maint_engine, normal_db_name) is False

        # 2. Exception exit cleanup
        exc_db_name: str | None = None
        with pytest.raises(RuntimeError, match="controlled fixture teardown check"):
            with managed_postgres_test_db() as test_db:
                exc_db_name = test_db.name
                assert _database_exists(maint_engine, exc_db_name) is True
                raise RuntimeError("controlled fixture teardown check")

        assert exc_db_name is not None
        assert _database_exists(maint_engine, exc_db_name) is False
    finally:
        maint_engine.dispose()
