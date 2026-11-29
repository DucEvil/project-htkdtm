"""Unit tests for isolated PostgreSQL temporary test database support (no real DB)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.pool import NullPool

import app.database as app_database
from app.config import settings
from tests import postgres_test_support as support
from tests.postgres_test_support import (
    DUPLICATE_DATABASE_PGCODE,
    MAX_PG_IDENTIFIER_BYTES,
    OPT_IN_ENV_VAR,
    TEMP_DB_PREFIX,
    UNSAFE_LIBPQ_ENV_VARS,
    PostgresTestDatabase,
    PostgresTestSafetyError,
    generate_temp_db_name,
    is_postgres_tests_enabled,
    managed_postgres_test_db,
    validate_local_postgres_url,
    validate_temp_db_name,
)

SENTINEL_PASSWORD = "SUPER_SECRET_SENTINEL_PASS_9981"
LOCAL_PG_URL = f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet"


class _FakeScalarResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one(self) -> Any:
        return self._value

    def scalar_one_or_none(self) -> Any:
        return self._value


class _FakePgOrigError(Exception):
    def __init__(self, pgcode: str) -> None:
        super().__init__(f"pgcode={pgcode}")
        self.pgcode = pgcode


@dataclass
class _RecordedEngine:
    role: str
    url: Any
    kwargs: dict[str, Any]
    statements: list[str]
    events: list[str]
    disposed: bool = False


class _FakeConnection:
    def __init__(
        self,
        *,
        engine: _FakeEngine,
        handler: Any,
    ) -> None:
        self._engine = engine
        self._handler = handler

    def __enter__(self) -> _FakeConnection:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False

    def execute(self, statement: Any, params: dict[str, Any] | None = None) -> _FakeScalarResult:
        sql = str(statement)
        self._engine.record.statements.append(sql)
        self._engine.record.events.append(f"{self._engine.record.role}:execute:{sql}")
        return _FakeScalarResult(self._handler(sql, params or {}))


class _FakeEngine:
    def __init__(
        self,
        record: _RecordedEngine,
        handler: Any,
        *,
        connect_error: Exception | None = None,
    ) -> None:
        self.record = record
        self._handler = handler
        self._connect_error = connect_error
        self.dialect = postgresql.dialect()

    def connect(self) -> _FakeConnection:
        self.record.events.append(f"{self.record.role}:connect")
        if self._connect_error is not None:
            raise self._connect_error
        return _FakeConnection(engine=self, handler=self._handler)

    def dispose(self) -> None:
        self.record.disposed = True
        self.record.events.append(f"{self.record.role}:dispose")


def _install_fake_engines(
    monkeypatch: pytest.MonkeyPatch,
    *,
    maint_current_db: str = "postgres",
    maint_server_addr: Any = "127.0.0.1/32",
    maint_version_num: str = "160004",
    test_current_db: str | None = None,
    test_server_addr: Any = "127.0.0.1/32",
    test_version_num: str = "160004",
    create_error: Exception | None = None,
    duplicate_attempts: int = 0,
    create_test_engine_error: Exception | None = None,
    test_connect_error: Exception | None = None,
    teardown_oid_override: int | None = None,
    drop_error: Exception | None = None,
) -> tuple[list[_RecordedEngine], list[str]]:
    records: list[_RecordedEngine] = []
    shared_events: list[str] = []
    state: dict[str, Any] = {
        "duplicate_remaining": duplicate_attempts,
        "created_name": None,
        "oid_queries": 0,
    }

    def maint_handler(sql: str, params: dict[str, Any]) -> Any:
        if sql == "SELECT current_database()":
            return maint_current_db
        if sql == "SELECT inet_server_addr()":
            return maint_server_addr
        if sql == "SHOW server_version_num":
            return maint_version_num
        if sql.startswith("CREATE DATABASE "):
            if state["duplicate_remaining"] > 0:
                state["duplicate_remaining"] -= 1
                raise ProgrammingError(
                    sql,
                    {},
                    _FakePgOrigError(DUPLICATE_DATABASE_PGCODE),
                )
            if create_error is not None:
                raise create_error
            # Extract quoted name between CREATE DATABASE and TEMPLATE
            raw_name = sql.removeprefix("CREATE DATABASE ").split(" TEMPLATE ", 1)[0]
            state["created_name"] = raw_name.strip('"')
            return None
        if sql == "SELECT oid FROM pg_database WHERE datname = :name":
            state["oid_queries"] += 1
            if state["oid_queries"] >= 2 and teardown_oid_override is not None:
                return teardown_oid_override
            if params.get("name") == state["created_name"]:
                return 42001
            return None
        if sql.startswith("DROP DATABASE "):
            if drop_error is not None:
                raise drop_error
            return None
        raise AssertionError(f"Unexpected maintenance SQL: {sql}")

    def test_handler(sql: str, _params: dict[str, Any]) -> Any:
        if sql == "SELECT current_database()":
            return state["created_name"] if test_current_db is None else test_current_db
        if sql == "SELECT inet_server_addr()":
            return test_server_addr
        if sql == "SHOW server_version_num":
            return test_version_num
        raise AssertionError(f"Unexpected test SQL: {sql}")

    def fake_create_engine(url: Any, **kwargs: Any) -> _FakeEngine:
        is_maint = kwargs.get("isolation_level") == "AUTOCOMMIT"
        role = "maint" if is_maint else "test"
        if not is_maint and create_test_engine_error is not None:
            raise create_test_engine_error
        record = _RecordedEngine(
            role=role,
            url=url,
            kwargs=kwargs,
            statements=[],
            events=shared_events,
        )
        records.append(record)
        if is_maint:
            return _FakeEngine(record, maint_handler)
        return _FakeEngine(record, test_handler, connect_error=test_connect_error)

    monkeypatch.setattr(support, "create_engine", fake_create_engine)
    return records, shared_events


# ---------------------------------------------------------------------------
# 6.1 Safety guard unit tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw_url",
    [
        f"postgresql://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@127.0.0.1:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@[::1]:5432/viviet",
    ],
)
def test_validate_local_postgres_url_accepts_local_urls(raw_url: str) -> None:
    parsed = validate_local_postgres_url(raw_url, environ={})
    assert parsed.get_backend_name() == "postgresql"
    assert parsed.database == "viviet"


@pytest.mark.parametrize(
    "bad_url",
    [
        "sqlite:///./viviet.db",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@db.example.com:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@10.0.0.5:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@192.168.1.20:5432/viviet",
        "postgresql:///viviet",
        f"postgresql+asyncpg://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet",
        f"postgresql+psycopg://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet?host=/tmp",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@localhost:5432/viviet?sslmode=disable",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@localhost:5432,remote:5432/viviet",
        f"postgresql+psycopg2://viviet:{SENTINEL_PASSWORD}@localhost:5432/",
        "",
        "not-a-valid-url://[::1:bad",
    ],
)
def test_validate_local_postgres_url_rejects_unsafe_urls_without_leaking_secret(
    bad_url: str,
) -> None:
    with pytest.raises(PostgresTestSafetyError) as exc_info:
        validate_local_postgres_url(bad_url, environ={})
    assert SENTINEL_PASSWORD not in str(exc_info.value)


@pytest.mark.parametrize("var_name", sorted(UNSAFE_LIBPQ_ENV_VARS))
def test_validate_local_postgres_url_rejects_unsafe_libpq_env_vars(var_name: str) -> None:
    with pytest.raises(PostgresTestSafetyError) as exc_info:
        validate_local_postgres_url(
            LOCAL_PG_URL,
            environ={var_name: f"evil-{SENTINEL_PASSWORD}"},
        )
    message = str(exc_info.value)
    assert var_name in message
    assert SENTINEL_PASSWORD not in message


@pytest.mark.parametrize(
    ("overrides", "expected_fragment"),
    [
        ({"maint_version_num": "150004"}, "major version 16"),
        ({"maint_version_num": "170001"}, "major version 16"),
        ({"maint_server_addr": "10.0.0.12/32"}, "Docker"),
        ({"maint_server_addr": None}, "Unix sockets are not allowed"),
        ({"maint_current_db": "viviet"}, "postgres"),
    ],
)
def test_server_identity_guard_rejects_before_any_ddl(
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict[str, Any],
    expected_fragment: str,
) -> None:
    records, _ = _install_fake_engines(monkeypatch, **overrides)
    _install_fake_docker_cli(monkeypatch, container_ip="172.18.0.2")

    with pytest.raises(PostgresTestSafetyError, match=expected_fragment):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pytest.fail("Context manager must not yield when server identity guard fails")

    assert len(records) == 1
    maint_record = records[0]
    assert not any(
        stmt.startswith(("CREATE DATABASE", "DROP DATABASE")) for stmt in maint_record.statements
    )
    assert maint_record.disposed is True


def _install_fake_docker_cli(
    monkeypatch: pytest.MonkeyPatch,
    *,
    context_endpoint: str = "npipe:////./pipe/dockerDesktopLinuxEngine",
    container_ids: str = "abc123def456",
    running: str = "true",
    service_label: str = "db",
    working_dir: str | None = None,
    ports: dict[str, Any] | None = None,
    container_ip: str = "172.18.0.2",
    extra_networks: dict[str, Any] | None = None,
    raw_inspect_override: str | None = None,
    returncode_on: str | None = None,
    raise_exc: Exception | None = None,
) -> list[list[str]]:
    calls: list[list[str]] = []
    effective_working_dir = str(support.COMPOSE_PROJECT_DIR) if working_dir is None else working_dir
    effective_ports = (
        {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "5432"}]} if ports is None else ports
    )
    effective_networks = (
        {"nhom14-65httt_default": {"IPAddress": container_ip, "GlobalIPv6Address": ""}}
        if extra_networks is None
        else extra_networks
    )

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs.get("shell") is False
        assert isinstance(kwargs.get("timeout"), (int, float))
        assert kwargs["timeout"] > 0
        calls.append(list(cmd))

        if raise_exc is not None:
            raise raise_exc

        subcommand = cmd[1] if len(cmd) > 1 else ""
        if returncode_on == subcommand:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="docker error")

        if subcommand == "context":
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{context_endpoint}\n", stderr="")
        if subcommand == "compose":
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{container_ids}\n", stderr="")
        if subcommand == "inspect":
            assert ".Config.Env" not in " ".join(cmd)
            if raw_inspect_override is not None:
                out = raw_inspect_override
            else:
                out = "\n".join(
                    [
                        running,
                        service_label,
                        effective_working_dir,
                        json.dumps(effective_ports),
                        json.dumps(effective_networks),
                    ]
                )
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{out}\n", stderr="")
        raise AssertionError(f"Unexpected docker CLI command: {cmd}")

    monkeypatch.setattr(support.subprocess, "run", fake_run)
    return calls


# ---------------------------------------------------------------------------
# 6.1b Native loopback & Docker Compose local identity verification tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("loopback_addr", ["127.0.0.1/32", "::1/128"])
def test_native_local_loopback_accepted_without_calling_docker(
    monkeypatch: pytest.MonkeyPatch,
    loopback_addr: str,
) -> None:
    _install_fake_engines(
        monkeypatch,
        maint_server_addr=loopback_addr,
        test_server_addr=loopback_addr,
    )
    docker_calls = _install_fake_docker_cli(
        monkeypatch,
        raise_exc=AssertionError("Docker CLI must not be called for native loopback"),
    )

    with managed_postgres_test_db(
        database_url=LOCAL_PG_URL,
        connect_timeout=3,
        environ={OPT_IN_ENV_VAR: "1"},
    ) as test_db:
        assert test_db.name.startswith(TEMP_DB_PREFIX)

    assert docker_calls == []


@pytest.mark.parametrize(
    ("context_endpoint", "working_dir"),
    [
        ("npipe:////./pipe/dockerDesktopLinuxEngine", str(support.COMPOSE_PROJECT_DIR)),
        ("unix:///var/run/docker.sock", str(support.COMPOSE_PROJECT_DIR)),
        (
            "npipe:////./pipe/docker_engine",
            "/"
            + str(support.COMPOSE_PROJECT_DIR).replace("\\", "/").replace(":", "", 1).lstrip("/"),
        ),
    ],
)
def test_docker_bridge_address_accepted_when_local_container_verified(
    monkeypatch: pytest.MonkeyPatch,
    context_endpoint: str,
    working_dir: str,
) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        maint_server_addr="172.18.0.2/32",
        test_server_addr="172.18.0.2/32",
    )
    docker_calls = _install_fake_docker_cli(
        monkeypatch,
        context_endpoint=context_endpoint,
        working_dir=working_dir,
        container_ip="172.18.0.2",
    )

    with managed_postgres_test_db(
        database_url=LOCAL_PG_URL,
        connect_timeout=3,
        environ={OPT_IN_ENV_VAR: "1"},
    ) as test_db:
        assert test_db.name.startswith(TEMP_DB_PREFIX)

    assert len(docker_calls) >= 3
    maint_record, test_record = records
    assert any(s.startswith("CREATE DATABASE ") for s in maint_record.statements)
    assert any(s.startswith("DROP DATABASE ") for s in maint_record.statements)
    assert test_record.disposed is True
    assert maint_record.disposed is True


@pytest.mark.parametrize(
    ("server_addr", "docker_kwargs", "extra_env", "expected_fragment"),
    [
        # Private IP not belonging to verified container
        ("172.18.0.99/32", {"container_ip": "172.18.0.2"}, {}, "does not match"),
        ("192.168.1.50/32", {"container_ip": "172.18.0.2"}, {}, "does not match"),
        # Public / remote IP
        ("203.0.113.10/32", {"container_ip": "172.18.0.2"}, {}, "does not match"),
        # Remote Docker context
        (
            "172.18.0.2/32",
            {"context_endpoint": "ssh://admin@prod-db.example.com"},
            {},
            "context is not local",
        ),
        (
            "172.18.0.2/32",
            {"context_endpoint": "tcp://10.0.0.5:2376"},
            {},
            "context is not local",
        ),
        # Remote DOCKER_HOST env var
        (
            "172.18.0.2/32",
            {},
            {"DOCKER_HOST": "tcp://10.0.0.5:2375"},
            "DOCKER_HOST",
        ),
        # Published port mismatch
        (
            "172.18.0.2/32",
            {"ports": {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "5433"}]}},
            {},
            "expected port 5432",
        ),
        # Published port bound to 0.0.0.0 (not loopback-only)
        (
            "172.18.0.2/32",
            {"ports": {"5432/tcp": [{"HostIp": "0.0.0.0", "HostPort": "5432"}]}},
            {},
            "not restricted to loopback",
        ),
        # Container not running
        ("172.18.0.2/32", {"running": "false"}, {}, "not running"),
        # Wrong Compose service label
        ("172.18.0.2/32", {"service_label": "backend"}, {}, "service label mismatch"),
        # Wrong Compose project working_dir
        ("172.18.0.2/32", {"working_dir": "/tmp/other-project"}, {}, "project directory"),
        # Missing or ambiguous container ID
        ("172.18.0.2/32", {"container_ids": ""}, {}, "uniquely identify"),
        ("172.18.0.2/32", {"container_ids": "id1\nid2"}, {}, "uniquely identify"),
        # Docker CLI failures -> fail closed
        ("172.18.0.2/32", {"returncode_on": "context"}, {}, "verification command failed"),
        ("172.18.0.2/32", {"returncode_on": "compose"}, {}, "verification command failed"),
        ("172.18.0.2/32", {"returncode_on": "inspect"}, {}, "verification command failed"),
        ("172.18.0.2/32", {"raise_exc": FileNotFoundError("docker")}, {}, "Docker CLI"),
        (
            "172.18.0.2/32",
            {"raise_exc": subprocess.TimeoutExpired(["docker"], 5)},
            {},
            "Docker CLI",
        ),
        ("172.18.0.2/32", {"raw_inspect_override": "malformed"}, {}, "metadata format"),
    ],
)
def test_docker_verification_rejects_unverified_or_mismatched_servers_before_ddl(
    monkeypatch: pytest.MonkeyPatch,
    server_addr: str,
    docker_kwargs: dict[str, Any],
    extra_env: dict[str, str],
    expected_fragment: str,
) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        maint_server_addr=server_addr,
        test_server_addr=server_addr,
    )
    _install_fake_docker_cli(monkeypatch, **docker_kwargs)

    env = {OPT_IN_ENV_VAR: "1", **extra_env}
    with pytest.raises(PostgresTestSafetyError, match=expected_fragment) as exc_info:
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ=env,
        ):
            pytest.fail("Must not yield when Docker identity verification fails")

    assert SENTINEL_PASSWORD not in str(exc_info.value)
    assert len(records) == 1
    assert not any(
        stmt.startswith(("CREATE DATABASE", "DROP DATABASE")) for stmt in records[0].statements
    )
    assert records[0].disposed is True


def test_docker_verified_container_still_rejects_wrong_postgres_major_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        maint_server_addr="172.18.0.2/32",
        maint_version_num="150004",
    )
    _install_fake_docker_cli(monkeypatch, container_ip="172.18.0.2")

    with pytest.raises(PostgresTestSafetyError, match="major version 16"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pytest.fail("Must not yield when PostgreSQL major version != 16")

    assert len(records) == 1
    assert not any(
        stmt.startswith(("CREATE DATABASE", "DROP DATABASE")) for stmt in records[0].statements
    )
    assert records[0].disposed is True


# ---------------------------------------------------------------------------
# 6.2 Database naming unit tests
# ---------------------------------------------------------------------------


def test_generate_temp_db_name_is_valid_unique_and_within_pg_limit() -> None:
    names = [generate_temp_db_name(app_db_name="viviet") for _ in range(10)]
    assert len(set(names)) == 10
    for name in names:
        assert name.startswith(TEMP_DB_PREFIX)
        assert len(name.encode("utf-8")) <= MAX_PG_IDENTIFIER_BYTES
        assert validate_temp_db_name(name, app_db_name="viviet") == name


@pytest.mark.parametrize(
    "bad_name",
    [
        "viviet",
        "postgres",
        "template0",
        "template1",
        'viviet_test_"; DROP DATABASE viviet; --',
        "other_prefix_" + "a" * 32,
        "viviet_test_" + "A" * 32,
        "viviet_test_" + "a" * 31,
        "viviet_test_" + "a" * 60,
        "viviet_test_invalid-chars-12345678901234",
    ],
)
def test_validate_temp_db_name_rejects_invalid_and_reserved_names(bad_name: str) -> None:
    with pytest.raises(PostgresTestSafetyError):
        validate_temp_db_name(bad_name, app_db_name="viviet")


def test_validate_temp_db_name_rejects_matching_app_db_name() -> None:
    valid_candidate = f"{TEMP_DB_PREFIX}{'a' * 32}"
    with pytest.raises(PostgresTestSafetyError):
        validate_temp_db_name(valid_candidate, app_db_name=valid_candidate)


# ---------------------------------------------------------------------------
# 6.3 Lifecycle creation unit tests
# ---------------------------------------------------------------------------


def test_managed_postgres_test_db_creation_order_and_engine_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, events = _install_fake_engines(monkeypatch)

    with managed_postgres_test_db(
        database_url=LOCAL_PG_URL,
        connect_timeout=5,
        environ={OPT_IN_ENV_VAR: "1"},
    ) as test_db:
        assert isinstance(test_db, PostgresTestDatabase)
        assert test_db.name.startswith(TEMP_DB_PREFIX)
        assert test_db.url.database == test_db.name
        assert test_db.url.host == "localhost"
        assert SENTINEL_PASSWORD not in repr(test_db)

    assert len(records) == 2
    maint_record, test_record = records

    assert maint_record.url.database == "postgres"
    assert maint_record.kwargs["isolation_level"] == "AUTOCOMMIT"
    assert maint_record.kwargs["poolclass"] is NullPool
    assert maint_record.kwargs["connect_args"] == {"connect_timeout": 5}

    assert test_record.url.database == test_db.name
    assert test_record.kwargs["poolclass"] is NullPool
    assert test_record.kwargs["connect_args"] == {"connect_timeout": 5}

    create_stmts = [s for s in maint_record.statements if s.startswith("CREATE DATABASE ")]
    assert len(create_stmts) == 1
    assert "TEMPLATE template0" in create_stmts[0]
    assert test_db.name in create_stmts[0]

    # Server identity check must happen strictly before CREATE DATABASE
    version_idx = maint_record.statements.index("SHOW server_version_num")
    create_idx = maint_record.statements.index(create_stmts[0])
    assert version_idx < create_idx

    # Test engine must be disposed before DROP DATABASE
    test_dispose_idx = events.index("test:dispose")
    drop_event_idx = next(
        i for i, e in enumerate(events) if e.startswith("maint:execute:DROP DATABASE ")
    )
    assert test_dispose_idx < drop_event_idx
    assert maint_record.disposed is True
    assert test_record.disposed is True


def test_create_database_failure_does_not_drop(monkeypatch: pytest.MonkeyPatch) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        create_error=RuntimeError("permission denied to create database"),
    )

    with pytest.raises(RuntimeError, match="permission denied"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pytest.fail("Must not yield when CREATE DATABASE fails")

    assert len(records) == 1
    assert not any(s.startswith("DROP DATABASE") for s in records[0].statements)
    assert records[0].disposed is True


def test_duplicate_database_collision_retries_without_dropping_existing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(monkeypatch, duplicate_attempts=1)

    with managed_postgres_test_db(
        database_url=LOCAL_PG_URL,
        connect_timeout=3,
        environ={OPT_IN_ENV_VAR: "1"},
    ) as test_db:
        assert test_db.name.startswith(TEMP_DB_PREFIX)

    maint_record = records[0]
    create_stmts = [s for s in maint_record.statements if s.startswith("CREATE DATABASE ")]
    drop_stmts = [s for s in maint_record.statements if s.startswith("DROP DATABASE ")]
    assert len(create_stmts) == 2
    assert len(drop_stmts) == 1
    assert test_db.name in drop_stmts[0]


def test_test_engine_identity_mismatch_prevents_yield_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(monkeypatch, test_current_db="viviet")

    with pytest.raises(PostgresTestSafetyError, match="viviet"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pytest.fail("Must not yield when test connection points to wrong database")

    maint_record, test_record = records
    assert test_record.disposed is True
    assert maint_record.disposed is True
    assert any(s.startswith("DROP DATABASE ") for s in maint_record.statements)


# ---------------------------------------------------------------------------
# 6.4 Cleanup and teardown unit tests
# ---------------------------------------------------------------------------


def test_teardown_cleans_up_on_test_body_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    records, _ = _install_fake_engines(monkeypatch)

    with pytest.raises(ValueError, match="boom inside test"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            raise ValueError("boom inside test")

    maint_record, test_record = records
    assert test_record.disposed is True
    assert maint_record.disposed is True
    assert any(s.startswith("DROP DATABASE ") for s in maint_record.statements)


def test_teardown_cleans_up_when_test_engine_creation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        create_test_engine_error=RuntimeError("failed creating test engine"),
    )

    with pytest.raises(RuntimeError, match="failed creating test engine"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pytest.fail("Must not yield when test engine creation fails")

    assert len(records) == 1
    assert records[0].disposed is True
    assert any(s.startswith("DROP DATABASE ") for s in records[0].statements)


def test_teardown_cleans_up_when_test_engine_connect_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        test_connect_error=RuntimeError("test connect failed"),
    )

    with pytest.raises(RuntimeError, match="test connect failed"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pytest.fail("Must not yield when test connect fails")

    maint_record, test_record = records
    assert test_record.disposed is True
    assert maint_record.disposed is True
    assert any(s.startswith("DROP DATABASE ") for s in maint_record.statements)


def test_teardown_refuses_drop_on_oid_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    records, _ = _install_fake_engines(monkeypatch, teardown_oid_override=99999)

    with pytest.raises(PostgresTestSafetyError, match="OID identity mismatch"):
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ):
            pass

    maint_record = records[0]
    assert not any(s.startswith("DROP DATABASE") for s in maint_record.statements)
    assert maint_record.disposed is True


def test_teardown_drop_failure_raises_clear_error_with_db_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(
        monkeypatch,
        drop_error=RuntimeError("database is being accessed by other users"),
    )
    captured_name: list[str] = []

    with pytest.raises(RuntimeError) as exc_info:
        with managed_postgres_test_db(
            database_url=LOCAL_PG_URL,
            connect_timeout=3,
            environ={OPT_IN_ENV_VAR: "1"},
        ) as test_db:
            captured_name.append(test_db.name)

    message = str(exc_info.value)
    assert captured_name[0] in message
    assert SENTINEL_PASSWORD not in message
    assert records[0].disposed is True


def test_never_uses_force_drop_or_pg_terminate_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records, _ = _install_fake_engines(monkeypatch)

    with managed_postgres_test_db(
        database_url=LOCAL_PG_URL,
        connect_timeout=3,
        environ={OPT_IN_ENV_VAR: "1"},
    ):
        pass

    all_sql = " ".join(stmt for rec in records for stmt in rec.statements).lower()
    assert "pg_terminate_backend" not in all_sql
    assert "with (force)" not in all_sql
    assert "if exists" not in all_sql


# ---------------------------------------------------------------------------
# 6.5 Security and isolation unit tests
# ---------------------------------------------------------------------------


def test_opt_in_disabled_raises_without_creating_any_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = False

    def fail_if_called(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal called
        called = True
        raise AssertionError("create_engine must not be called when opt-in is disabled")

    monkeypatch.setattr(support, "create_engine", fail_if_called)
    assert is_postgres_tests_enabled({}) is False
    assert is_postgres_tests_enabled({OPT_IN_ENV_VAR: "0"}) is False
    assert is_postgres_tests_enabled({OPT_IN_ENV_VAR: "true"}) is False
    assert is_postgres_tests_enabled({OPT_IN_ENV_VAR: "1"}) is True

    with pytest.raises(PostgresTestSafetyError, match=OPT_IN_ENV_VAR):
        with managed_postgres_test_db(database_url=LOCAL_PG_URL, environ={}):
            pytest.fail("Must not yield when RUN_POSTGRES_TESTS != 1")

    assert called is False


def test_fixture_does_not_mutate_global_app_database_or_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_engines(monkeypatch)
    original_engine = app_database.engine
    original_session_local = app_database.SessionLocal
    original_database_url = settings.DATABASE_URL

    dispose_called = False

    def spy_dispose() -> None:
        nonlocal dispose_called
        dispose_called = True

    monkeypatch.setattr(app_database.engine, "dispose", spy_dispose)

    with managed_postgres_test_db(
        database_url=LOCAL_PG_URL,
        connect_timeout=3,
        environ={OPT_IN_ENV_VAR: "1"},
    ):
        pass

    assert app_database.engine is original_engine
    assert app_database.SessionLocal is original_session_local
    assert settings.DATABASE_URL == original_database_url
    assert dispose_called is False


def test_postgres_test_database_repr_hides_credentials() -> None:
    url = make_url(LOCAL_PG_URL).set(database=f"{TEMP_DB_PREFIX}{'b' * 32}")
    dummy = PostgresTestDatabase(name=url.database or "", url=url, engine=object())  # type: ignore[arg-type]
    rendered = repr(dummy)
    assert SENTINEL_PASSWORD not in rendered
    assert "viviet_test_" in rendered
