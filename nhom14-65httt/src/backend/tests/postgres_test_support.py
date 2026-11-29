"""Isolated temporary PostgreSQL 16 test database support for integration tests.

This module enforces strict local-only safety guards before creating or dropping
any temporary database. It never mutates the application database (`viviet`),
global SQLAlchemy engine/session, or application settings.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Connection, Engine, make_url
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.pool import NullPool

from app.config import settings
from app.database import build_connect_args

OPT_IN_ENV_VAR = "RUN_POSTGRES_TESTS"
EXPECTED_MAJOR_VERSION = 16
DEFAULT_POSTGRES_PORT = 5432
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
ALLOWED_DRIVERNAMES = frozenset({"postgresql", "postgresql+psycopg2"})
TEMP_DB_PREFIX = "viviet_test_"
TEMP_DB_NAME_PATTERN = re.compile(r"^viviet_test_[0-9a-f]{32}$")
MAX_PG_IDENTIFIER_BYTES = 63
RESERVED_DB_NAMES = frozenset({"viviet", "postgres", "template0", "template1"})
UNSAFE_LIBPQ_ENV_VARS = frozenset(
    {
        "PGHOST",
        "PGHOSTADDR",
        "PGPORT",
        "PGDATABASE",
        "PGSERVICE",
        "PGSERVICEFILE",
        "PGOPTIONS",
        "PGTARGETSESSIONATTRS",
    }
)
DUPLICATE_DATABASE_PGCODE = "42P04"
MAX_CREATE_ATTEMPTS = 3

DOCKER_CLI_TIMEOUT_SECONDS = 5
DOCKER_COMPOSE_SERVICE = "db"
DOCKER_POSTGRES_PORT_KEY = "5432/tcp"
COMPOSE_PROJECT_DIR = Path(__file__).resolve().parents[3]
COMPOSE_FILE_PATH = COMPOSE_PROJECT_DIR / "docker-compose.yml"
_DOCKER_INSPECT_FORMAT = (
    "{{.State.Running}}\n"
    '{{index .Config.Labels "com.docker.compose.service"}}\n'
    '{{index .Config.Labels "com.docker.compose.project.working_dir"}}\n'
    "{{json .NetworkSettings.Ports}}\n"
    "{{json .NetworkSettings.Networks}}"
)
_WSL_DRIVE_PATTERN = re.compile(r"^/mnt/([a-zA-Z])/(.*)$")
_GIT_BASH_DRIVE_PATTERN = re.compile(r"^/([a-zA-Z])/(.*)$")
_WIN_DRIVE_PATTERN = re.compile(r"^[a-zA-Z]:/")


class PostgresTestSafetyError(RuntimeError):
    """Raised when a PostgreSQL integration test safety guard fails."""


@dataclass(frozen=True)
class PostgresTestDatabase:
    """Handle for an isolated temporary PostgreSQL test database."""

    name: str
    url: URL = field(repr=False)
    engine: Engine = field(repr=False)


def is_postgres_tests_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Return True only when PostgreSQL integration tests are explicitly opted in."""
    env = os.environ if environ is None else environ
    return env.get(OPT_IN_ENV_VAR) == "1"


def _check_unsafe_libpq_env(environ: Mapping[str, str]) -> None:
    present = sorted(var for var in UNSAFE_LIBPQ_ENV_VARS if environ.get(var))
    if present:
        names = ", ".join(present)
        raise PostgresTestSafetyError(
            f"Refusing to run PostgreSQL test fixture while libpq override variables are set: "
            f"{names}."
        )


def _has_multi_host_authority(raw_url: str) -> bool:
    scheme_sep = raw_url.find("://")
    if scheme_sep == -1:
        return False
    remainder = raw_url[scheme_sep + 3 :]
    authority = remainder.split("/", 1)[0].split("?", 1)[0]
    hostport = authority.rsplit("@", 1)[-1]
    return "," in hostport


def validate_local_postgres_url(
    raw_url: str,
    *,
    environ: Mapping[str, str] | None = None,
) -> URL:
    """Validate that a database URL targets only a local PostgreSQL instance safely.

    Never includes the raw URL, username, or password in error messages.
    """
    env = os.environ if environ is None else environ
    _check_unsafe_libpq_env(env)

    if not isinstance(raw_url, str) or not raw_url.strip():
        raise PostgresTestSafetyError("Database URL must be a non-empty string.")

    if _has_multi_host_authority(raw_url):
        raise PostgresTestSafetyError(
            "Multi-host PostgreSQL URLs are not allowed for integration test databases."
        )

    try:
        url = make_url(raw_url)
    except Exception:
        raise PostgresTestSafetyError(
            "Invalid database URL format for PostgreSQL integration tests."
        ) from None

    if url.get_backend_name() != "postgresql":
        raise PostgresTestSafetyError(
            f"Expected a PostgreSQL database URL, got backend {url.get_backend_name()!r}."
        )

    if url.drivername not in ALLOWED_DRIVERNAMES:
        raise PostgresTestSafetyError(
            f"Unsupported PostgreSQL drivername {url.drivername!r}; "
            f"allowed: {sorted(ALLOWED_DRIVERNAMES)}."
        )

    if not url.host or url.host.startswith("/"):
        raise PostgresTestSafetyError(
            "PostgreSQL test database URL must specify a local TCP host, not a Unix socket."
        )

    if "," in url.host:
        raise PostgresTestSafetyError(
            "Multi-host PostgreSQL URLs are not allowed for integration test databases."
        )

    if url.host.lower() not in LOCAL_HOSTS:
        raise PostgresTestSafetyError(
            f"Refusing to connect to non-local PostgreSQL host {url.host!r}; "
            f"allowed hosts: {sorted(LOCAL_HOSTS)}."
        )

    if not url.database or not url.database.strip():
        raise PostgresTestSafetyError("PostgreSQL URL must specify a non-empty database name.")

    if url.query:
        query_keys = ", ".join(sorted(url.query.keys()))
        raise PostgresTestSafetyError(
            f"PostgreSQL URL query parameters are not allowed for test fixture safety: "
            f"{query_keys}."
        )

    return url


def validate_temp_db_name(name: str, *, app_db_name: str | None = None) -> str:
    """Validate that a database name matches the strict temporary test DB naming contract."""
    if not isinstance(name, str):
        raise PostgresTestSafetyError("Temporary database name must be a string.")

    if len(name.encode("utf-8")) > MAX_PG_IDENTIFIER_BYTES:
        raise PostgresTestSafetyError(
            f"Temporary database name exceeds PostgreSQL {MAX_PG_IDENTIFIER_BYTES}-byte limit."
        )

    if not TEMP_DB_NAME_PATTERN.fullmatch(name):
        raise PostgresTestSafetyError(
            f"Temporary database name {name!r} does not match required pattern "
            f"{TEMP_DB_NAME_PATTERN.pattern!r}."
        )

    lowered = name.lower()
    if lowered in RESERVED_DB_NAMES:
        raise PostgresTestSafetyError(f"Refusing to use reserved database name {name!r}.")

    if app_db_name is not None and lowered == app_db_name.lower():
        raise PostgresTestSafetyError(
            f"Temporary database name {name!r} must not match application database name."
        )

    return name


def generate_temp_db_name(*, app_db_name: str | None = None) -> str:
    """Generate a unique, validated temporary database name with prefix `viviet_test_`."""
    candidate = f"{TEMP_DB_PREFIX}{uuid4().hex}"
    return validate_temp_db_name(candidate, app_db_name=app_db_name)


def _parse_server_ip(addr: object) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if addr is None:
        return None
    addr_str = str(addr).strip()
    if not addr_str:
        return None
    ip_part = addr_str.split("/", 1)[0]
    try:
        return ipaddress.ip_address(ip_part)
    except ValueError:
        return None


def _is_loopback_server_addr(addr: object) -> bool:
    parsed = _parse_server_ip(addr)
    return parsed is not None and parsed.is_loopback


def _is_local_docker_endpoint(endpoint: str) -> bool:
    cleaned = endpoint.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    if lowered.startswith("unix:///"):
        return True
    if lowered.startswith("npipe:////./pipe/") or lowered.startswith("npipe:////localhost/pipe/"):
        return True
    return False


def _normalize_compose_dir(raw_path: str) -> str:
    normalized = raw_path.strip().replace("\\", "/").rstrip("/")
    wsl_match = _WSL_DRIVE_PATTERN.match(normalized)
    if wsl_match:
        normalized = f"{wsl_match.group(1)}:/{wsl_match.group(2)}"
    else:
        git_bash_match = _GIT_BASH_DRIVE_PATTERN.match(normalized)
        if git_bash_match:
            normalized = f"{git_bash_match.group(1)}:/{git_bash_match.group(2)}"
    if _WIN_DRIVE_PATTERN.match(normalized):
        return normalized.lower()
    return normalized


def _run_docker_readonly(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
) -> str:
    try:
        completed = subprocess.run(
            ["docker", *args],
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            timeout=DOCKER_CLI_TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        raise PostgresTestSafetyError(
            "Unable to verify local Docker PostgreSQL container via Docker CLI."
        ) from None

    if completed.returncode != 0:
        raise PostgresTestSafetyError(
            "Local Docker CLI verification command failed while inspecting PostgreSQL container."
        )
    return completed.stdout.strip()


def _verify_local_docker_postgres_server(
    server_ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    *,
    expected_port: int,
    environ: Mapping[str, str],
) -> None:
    """Verify a non-loopback `inet_server_addr()` belongs to this project's local Docker DB."""
    docker_host = environ.get("DOCKER_HOST", "").strip()
    if docker_host and not _is_local_docker_endpoint(docker_host):
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: DOCKER_HOST points to a non-local daemon."
        )

    context_endpoint = _run_docker_readonly(
        ["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"]
    )
    if not _is_local_docker_endpoint(context_endpoint):
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: active Docker context is not local."
        )

    container_ids_raw = _run_docker_readonly(
        ["compose", "-f", str(COMPOSE_FILE_PATH), "ps", "-q", DOCKER_COMPOSE_SERVICE],
        cwd=COMPOSE_PROJECT_DIR,
    )
    container_ids = [line.strip() for line in container_ids_raw.splitlines() if line.strip()]
    if len(container_ids) != 1:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: could not uniquely identify the running "
            "local Docker Compose `db` container for this project."
        )

    inspect_raw = _run_docker_readonly(
        ["inspect", "--format", _DOCKER_INSPECT_FORMAT, container_ids[0]]
    )
    lines = inspect_raw.splitlines()
    if len(lines) != 5:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: unexpected Docker inspect metadata format."
        )

    running_flag, service_label, working_dir, ports_json, networks_json = lines
    if running_flag.strip().lower() != "true":
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: Docker `db` container is not running."
        )

    if service_label.strip() != DOCKER_COMPOSE_SERVICE:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: Docker container service label mismatch."
        )

    if _normalize_compose_dir(working_dir) != _normalize_compose_dir(str(COMPOSE_PROJECT_DIR)):
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: Docker container does not belong to "
            "this Compose project directory."
        )

    try:
        ports_data = json.loads(ports_json)
        networks_data = json.loads(networks_json)
    except json.JSONDecodeError:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: invalid Docker network metadata."
        ) from None

    if not isinstance(ports_data, dict) or not isinstance(networks_data, dict):
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: invalid Docker network metadata."
        )

    bindings = ports_data.get(DOCKER_POSTGRES_PORT_KEY)
    if not isinstance(bindings, list) or not bindings:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: Docker `db` container has no published "
            "PostgreSQL port binding."
        )

    matched_port = False
    for binding in bindings:
        if not isinstance(binding, dict):
            raise PostgresTestSafetyError(
                "Refusing to operate on PostgreSQL server: malformed Docker port binding."
            )
        host_ip = _parse_server_ip(binding.get("HostIp"))
        if host_ip is None or not host_ip.is_loopback:
            raise PostgresTestSafetyError(
                "Refusing to operate on PostgreSQL server: Docker `db` published port is not "
                "restricted to loopback."
            )
        if str(binding.get("HostPort", "")).strip() == str(expected_port):
            matched_port = True

    if not matched_port:
        raise PostgresTestSafetyError(
            f"Refusing to operate on PostgreSQL server: Docker `db` published port does not "
            f"match expected port {expected_port}."
        )

    container_ips: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    for net_info in networks_data.values():
        if not isinstance(net_info, dict):
            continue
        for key in ("IPAddress", "GlobalIPv6Address"):
            parsed_ip = _parse_server_ip(net_info.get(key))
            if parsed_ip is not None:
                container_ips.add(parsed_ip)

    if server_ip not in container_ips:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server: server IP does not match the local "
            "Docker Compose `db` container network address."
        )


def _parse_major_version(version_num: object) -> int:
    try:
        return int(str(version_num).strip()) // 10000
    except (TypeError, ValueError):
        raise PostgresTestSafetyError(
            "Unable to parse PostgreSQL server_version_num from server."
        ) from None


def verify_server_identity(
    connection: Connection,
    *,
    expected_db: str,
    expected_port: int = DEFAULT_POSTGRES_PORT,
    environ: Mapping[str, str] | None = None,
) -> None:
    """Verify server is local PostgreSQL 16 (native loopback or verified local Docker Compose)."""
    env = os.environ if environ is None else environ

    current_db = connection.execute(text("SELECT current_database()")).scalar_one()
    if current_db != expected_db:
        raise PostgresTestSafetyError(
            f"Expected connection to database {expected_db!r}, got {current_db!r}."
        )

    server_addr = connection.execute(text("SELECT inet_server_addr()")).scalar_one()
    server_ip = _parse_server_ip(server_addr)
    if server_ip is None:
        raise PostgresTestSafetyError(
            "Refusing to operate on PostgreSQL server without a valid TCP address "
            "(Unix sockets are not allowed)."
        )

    if not server_ip.is_loopback:
        _verify_local_docker_postgres_server(
            server_ip,
            expected_port=expected_port,
            environ=env,
        )

    version_num = connection.execute(text("SHOW server_version_num")).scalar_one()
    major_version = _parse_major_version(version_num)
    if major_version != EXPECTED_MAJOR_VERSION:
        raise PostgresTestSafetyError(
            f"Expected PostgreSQL major version {EXPECTED_MAJOR_VERSION}, got {major_version}."
        )


def create_maintenance_engine(validated_url: URL, *, connect_timeout: int) -> Engine:
    """Create a NullPool AUTOCOMMIT engine connected to the `postgres` maintenance database."""
    maintenance_url = validated_url.set(database="postgres")
    connect_args = build_connect_args(
        maintenance_url.render_as_string(hide_password=True),
        connect_timeout,
    )
    return create_engine(
        maintenance_url,
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
        connect_args=connect_args,
        echo=False,
    )


def create_test_engine(test_url: URL, *, connect_timeout: int) -> Engine:
    """Create a NullPool engine connected to an isolated temporary PostgreSQL database."""
    connect_args = build_connect_args(
        test_url.render_as_string(hide_password=True),
        connect_timeout,
    )
    return create_engine(
        test_url,
        poolclass=NullPool,
        connect_args=connect_args,
        echo=False,
    )


def _is_duplicate_database_error(exc: Exception) -> bool:
    orig = getattr(exc, "orig", None)
    return getattr(orig, "pgcode", None) == DUPLICATE_DATABASE_PGCODE


@contextmanager
def managed_postgres_test_db(
    *,
    database_url: str | None = None,
    connect_timeout: int | None = None,
    environ: Mapping[str, str] | None = None,
) -> Iterator[PostgresTestDatabase]:
    """Create, verify, yield, and strictly clean up a temporary PostgreSQL 16 database.

    Does not run migrations, `create_all`, or seed data. Only drops a database
    created and owned by this context manager after verifying its OID identity.
    """
    env = os.environ if environ is None else environ
    if not is_postgres_tests_enabled(env):
        raise PostgresTestSafetyError(
            f"PostgreSQL integration tests are disabled; set {OPT_IN_ENV_VAR}=1 to enable."
        )

    raw_url = settings.database_url if database_url is None else database_url
    timeout = settings.POSTGRES_CONNECT_TIMEOUT if connect_timeout is None else connect_timeout
    validated_url = validate_local_postgres_url(raw_url, environ=env)
    app_db_name = validated_url.database
    expected_port = validated_url.port or DEFAULT_POSTGRES_PORT

    maintenance_engine = create_maintenance_engine(validated_url, connect_timeout=timeout)
    test_engine: Engine | None = None
    created = False
    owned_name: str | None = None
    owned_oid: int | None = None

    try:
        with maintenance_engine.connect() as maint_conn:
            verify_server_identity(
                maint_conn,
                expected_db="postgres",
                expected_port=expected_port,
                environ=env,
            )

            for _attempt in range(MAX_CREATE_ATTEMPTS):
                candidate = generate_temp_db_name(app_db_name=app_db_name)
                validate_temp_db_name(candidate, app_db_name=app_db_name)
                quoted_name = maintenance_engine.dialect.identifier_preparer.quote(candidate)
                try:
                    maint_conn.execute(text(f"CREATE DATABASE {quoted_name} TEMPLATE template0"))
                except (ProgrammingError, OperationalError) as exc:
                    if _is_duplicate_database_error(exc):
                        continue
                    raise
                created = True
                owned_name = candidate
                owned_oid = maint_conn.execute(
                    text("SELECT oid FROM pg_database WHERE datname = :name"),
                    {"name": owned_name},
                ).scalar_one_or_none()
                if owned_oid is None:
                    raise PostgresTestSafetyError(
                        f"Temporary database {owned_name!r} was not found in pg_database "
                        f"immediately after creation."
                    )
                break
            else:
                raise PostgresTestSafetyError(
                    "Could not allocate a unique temporary PostgreSQL test database name."
                )

        assert owned_name is not None
        test_url = validated_url.set(database=owned_name)
        test_engine = create_test_engine(test_url, connect_timeout=timeout)

        with test_engine.connect() as test_conn:
            verify_server_identity(
                test_conn,
                expected_db=owned_name,
                expected_port=expected_port,
                environ=env,
            )

        yield PostgresTestDatabase(name=owned_name, url=test_url, engine=test_engine)
    finally:
        try:
            if test_engine is not None:
                test_engine.dispose()

            if created and owned_name is not None:
                validate_temp_db_name(owned_name, app_db_name=app_db_name)
                with maintenance_engine.connect() as maint_conn:
                    verify_server_identity(
                        maint_conn,
                        expected_db="postgres",
                        expected_port=expected_port,
                        environ=env,
                    )
                    current_oid = maint_conn.execute(
                        text("SELECT oid FROM pg_database WHERE datname = :name"),
                        {"name": owned_name},
                    ).scalar_one_or_none()
                    if owned_oid is None or current_oid != owned_oid:
                        raise PostgresTestSafetyError(
                            f"Refusing to drop temporary database {owned_name!r}: "
                            f"pg_database OID identity mismatch."
                        )
                    quoted_owned = maintenance_engine.dialect.identifier_preparer.quote(owned_name)
                    try:
                        maint_conn.execute(text(f"DROP DATABASE {quoted_owned}"))
                    except Exception as drop_exc:
                        raise RuntimeError(
                            f"Failed to drop temporary PostgreSQL test database "
                            f"{owned_name!r} ({type(drop_exc).__name__}). "
                            f"Manual cleanup may be required."
                        ) from drop_exc
        finally:
            maintenance_engine.dispose()
