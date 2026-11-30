"""Opt-in integration tests for concurrent Auth registration on PostgreSQL 16."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import event, inspect, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.auth.schemas import RegisterRequest
from app.auth.utils import verify_password
from app.exceptions import ConflictError
from app.users.models import User, UserRole
from tests.postgres_test_support import (
    OPT_IN_ENV_VAR,
    PostgresTestDatabase,
    is_postgres_tests_enabled,
)

pytestmark = [
    pytest.mark.postgresql,
    pytest.mark.skipif(
        not is_postgres_tests_enabled(),
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL auth registration integration tests.",
    ),
]

# Bounded execution timeouts (accounts for real 600_000-round PBKDF2-SHA256 hashing):
WORKER_LOCK_TIMEOUT_MS = 10_000
WORKER_STATEMENT_TIMEOUT_MS = 12_000
SYNC_TIMEOUT_SECONDS = 12.0
FUTURE_TIMEOUT_SECONDS = 25.0


@dataclass(frozen=True)
class RegistrationWorkerOutcome:
    """Immutable primitive result returned by a concurrent registration worker."""

    worker_name: str
    backend_pid: int
    user_id: int | None
    email: str | None
    full_name: str | None
    role: UserRole | None
    conflict_code: str | None
    recovered_select_one: int | None = None
    observed_winner_id_after_rollback: int | None = None


def _configure_worker_connection(conn: Connection) -> int:
    """Apply bounded per-connection timeouts and return persistent PostgreSQL backend PID."""
    conn.execute(text(f"SET SESSION statement_timeout = '{WORKER_STATEMENT_TIMEOUT_MS}'"))
    conn.execute(text(f"SET SESSION lock_timeout = '{WORKER_LOCK_TIMEOUT_MS}'"))
    pid = int(conn.execute(text("SELECT pg_backend_pid()")).scalar_one())
    conn.commit()
    return pid


def _run_concurrent_registrations(
    engine: Engine,
    *,
    payload_a: RegisterRequest,
    payload_b: RegisterRequest,
) -> tuple[
    RegistrationWorkerOutcome,
    RegistrationWorkerOutcome,
    list[tuple[str, str | None]],
    dict[str, int],
    dict[str, int],
]:
    """Run two `auth_service.register()` calls synchronized right before INSERT INTO users."""
    insert_barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)
    worker_conns: dict[Connection, str] = {}
    synced_conns: set[Connection] = set()
    sync_lock = threading.Lock()
    observed_pg_errors: list[tuple[str, str | None]] = []
    insert_attempts: dict[str, int] = {"w1": 0, "w2": 0}
    user_selects_during_register: dict[str, int] = {"w1": 0, "w2": 0}
    active_register_conns: set[Connection] = set()

    def barrier_before_user_insert(
        conn: Connection,
        _cursor: Any,
        statement: str,
        _params: Any,
        _ctx: Any,
        _many: bool,
    ) -> None:
        if conn not in worker_conns:
            return
        if not statement.lower().startswith("insert into users "):
            return
        worker_name = worker_conns[conn]
        with sync_lock:
            insert_attempts[worker_name] += 1
            if conn in synced_conns:
                return
            synced_conns.add(conn)
        insert_barrier.wait(timeout=SYNC_TIMEOUT_SECONDS)

    def count_user_selects(
        conn: Connection,
        _cursor: Any,
        statement: str,
        _params: Any,
        _ctx: Any,
        _many: bool,
    ) -> None:
        if conn not in active_register_conns:
            return
        sql_lower = statement.lower()
        if sql_lower.startswith("select ") and "from users" in sql_lower:
            worker_name = worker_conns[conn]
            with sync_lock:
                user_selects_during_register[worker_name] += 1

    def record_pg_error(exception_context: Any) -> None:
        orig = exception_context.original_exception
        pgcode = getattr(orig, "pgcode", None)
        if pgcode is not None:
            diag = getattr(orig, "diag", None)
            observed_pg_errors.append((str(pgcode), getattr(diag, "constraint_name", None)))

    def run_worker(worker_name: str, payload: RegisterRequest) -> RegistrationWorkerOutcome:
        with engine.connect() as conn:
            pid = _configure_worker_connection(conn)
            with sync_lock:
                worker_conns[conn] = worker_name
            with Session(bind=conn) as db:
                with sync_lock:
                    active_register_conns.add(conn)
                try:
                    user = auth_service.register(db, payload)
                    return RegistrationWorkerOutcome(
                        worker_name=worker_name,
                        backend_pid=pid,
                        user_id=user.id,
                        email=user.email,
                        full_name=user.full_name,
                        role=user.role,
                        conflict_code=None,
                    )
                except ConflictError as exc:
                    with sync_lock:
                        active_register_conns.discard(conn)
                    # Verify same-Session recovery immediately after register() rollback
                    select_one = int(db.execute(text("SELECT 1")).scalar_one())
                    winner_id = db.scalar(select(User.id).where(User.email == payload.email))
                    return RegistrationWorkerOutcome(
                        worker_name=worker_name,
                        backend_pid=pid,
                        user_id=None,
                        email=None,
                        full_name=None,
                        role=None,
                        conflict_code=exc.code,
                        recovered_select_one=select_one,
                        observed_winner_id_after_rollback=winner_id,
                    )
                finally:
                    with sync_lock:
                        active_register_conns.discard(conn)

    event.listen(engine, "before_cursor_execute", barrier_before_user_insert)
    event.listen(engine, "after_cursor_execute", count_user_selects)
    event.listen(engine, "handle_error", record_pg_error)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(run_worker, "w1", payload_a)
        fut2 = executor.submit(run_worker, "w2", payload_b)
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        insert_barrier.abort()
        executor.shutdown(wait=True)
        event.remove(engine, "before_cursor_execute", barrier_before_user_insert)
        event.remove(engine, "after_cursor_execute", count_user_selects)
        event.remove(engine, "handle_error", record_pg_error)

    assert r1.backend_pid != r2.backend_pid
    return r1, r2, observed_pg_errors, insert_attempts, user_selects_during_register


# ---------------------------------------------------------------------------
# 11.1 Concurrent same normalized email -> real PostgreSQL 23505 uq_users_email
# ---------------------------------------------------------------------------


def test_concurrent_registration_same_normalized_email_maps_postgresql_23505(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    pw_a = "SyntheticPass-Alpha-123!"
    pw_b = "SyntheticPass-Beta-456!"

    payload_a = RegisterRequest(
        email="User@Example.vn",
        full_name="Synthetic Customer A",
        role="customer",
        password=pw_a,
    )
    payload_b = RegisterRequest(
        email="  user@example.vn  ",
        full_name="Synthetic Vendor B",
        role="vendor",
        password=pw_b,
    )
    assert payload_a.email == payload_b.email == "user@example.vn"

    r1, r2, pg_errors, insert_attempts, selects_during_register = _run_concurrent_registrations(
        engine,
        payload_a=payload_a,
        payload_b=payload_b,
    )

    # Both workers passed initial pre-check and reached actual INSERT INTO users
    assert insert_attempts == {"w1": 1, "w2": 1}
    assert ("23505", "uq_users_email") in pg_errors

    outcomes = [r1, r2]
    winners = [o for o in outcomes if o.user_id is not None and o.conflict_code is None]
    losers = [o for o in outcomes if o.conflict_code == "EMAIL_EXISTS"]
    assert len(winners) == 1
    assert len(losers) == 1
    winner, loser = winners[0], losers[0]

    # PostgreSQL 23505 + uq_users_email maps directly without an extra recovery SELECT
    assert selects_during_register[loser.worker_name] == 1
    assert loser.recovered_select_one == 1
    assert loser.observed_winner_id_after_rollback == winner.user_id

    winner_pw = pw_a if winner.worker_name == "w1" else pw_b
    loser_pw = pw_b if winner.worker_name == "w1" else pw_a
    expected_name = "Synthetic Customer A" if winner.worker_name == "w1" else "Synthetic Vendor B"
    expected_role = UserRole.CUSTOMER if winner.worker_name == "w1" else UserRole.VENDOR

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(User).where(User.email == "user@example.vn")).all()
        assert len(rows) == 1
        persisted = rows[0]
        assert persisted.id == winner.user_id
        assert persisted.full_name == expected_name
        assert persisted.role == expected_role
        assert persisted.is_simulated is False
        assert persisted.created_at is not None and persisted.created_at.tzinfo is not None
        assert persisted.hashed_password != winner_pw
        assert verify_password(winner_pw, persisted.hashed_password) is True
        assert verify_password(loser_pw, persisted.hashed_password) is False


# ---------------------------------------------------------------------------
# 11.2 Concurrent distinct emails -> both succeed with distinct random salts
# ---------------------------------------------------------------------------


def test_concurrent_registration_distinct_emails_both_succeed(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    shared_pw = "SyntheticShared-Pass-789!"

    payload_a = RegisterRequest(
        email="  Alpha@Example.VN ",
        full_name="Synthetic Alpha",
        role="customer",
        password=shared_pw,
    )
    payload_b = RegisterRequest(
        email="Beta@Example.VN",
        full_name="Synthetic Beta",
        role="vendor",
        password=shared_pw,
    )

    r1, r2, pg_errors, insert_attempts, _ = _run_concurrent_registrations(
        engine,
        payload_a=payload_a,
        payload_b=payload_b,
    )

    assert insert_attempts == {"w1": 1, "w2": 1}
    assert pg_errors == []
    assert r1.conflict_code is None and r2.conflict_code is None
    assert r1.user_id is not None and r2.user_id is not None
    assert r1.user_id != r2.user_id

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(User).order_by(User.email)).all()
        assert len(rows) == 2
        alpha, beta = rows
        assert alpha.email == "alpha@example.vn"
        assert alpha.full_name == "Synthetic Alpha"
        assert alpha.role == UserRole.CUSTOMER
        assert beta.email == "beta@example.vn"
        assert beta.full_name == "Synthetic Beta"
        assert beta.role == UserRole.VENDOR
        assert alpha.is_simulated is False and beta.is_simulated is False
        assert verify_password(shared_pw, alpha.hashed_password) is True
        assert verify_password(shared_pw, beta.hashed_password) is True
        assert alpha.hashed_password != beta.hashed_password


# ---------------------------------------------------------------------------
# 11.3 Real PostgreSQL non-duplicate IntegrityError (23514 ck_users_role)
# ---------------------------------------------------------------------------


def test_registration_rolls_back_real_postgresql_check_violation(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    check_names = {
        ck["name"] for ck in inspect(engine).get_check_constraints("users", schema="public")
    }
    assert "ck_users_role" in check_names

    pw = "SyntheticCheck-Pass-123!"
    payload = RegisterRequest(
        email="checkfail@example.vn",
        full_name="Check Failure User",
        role="customer",
        password=pw,
    )

    target_conn_holder: list[Connection] = []
    injected = False

    def corrupt_user_role(
        conn: Connection,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal injected
        if (
            target_conn_holder
            and conn is target_conn_holder[0]
            and statement.lower().startswith("insert into users ")
            and not executemany
            and isinstance(parameters, dict)
            and "role" in parameters
        ):
            injected = True
            mutated = dict(parameters)
            mutated["role"] = "superadmin"  # Real PG 23514 ck_users_role violation
            return statement, mutated
        return statement, parameters

    with engine.connect() as conn:
        _configure_worker_connection(conn)
        target_conn_holder.append(conn)
        with Session(bind=conn) as db:
            rollbacks = 0
            original_rollback = db.rollback

            def spy_rollback() -> None:
                nonlocal rollbacks
                rollbacks += 1
                original_rollback()

            db.rollback = spy_rollback  # type: ignore[method-assign]

            event.listen(engine, "before_cursor_execute", corrupt_user_role, retval=True)
            try:
                with pytest.raises(IntegrityError) as exc_info:
                    auth_service.register(db, payload)
                orig = exc_info.value.orig
                assert getattr(orig, "pgcode", None) == "23514"
                assert (
                    getattr(getattr(orig, "diag", None), "constraint_name", None) == "ck_users_role"
                )
                assert rollbacks >= 1
                # Same Session must recover cleanly after rollback
                assert db.execute(text("SELECT 1")).scalar_one() == 1
            finally:
                event.remove(engine, "before_cursor_execute", corrupt_user_role)

            assert injected is True

            # Independent Session confirms zero persisted rows from failed registration
            with Session(engine) as verify_db:
                assert verify_db.scalars(select(User)).all() == []

            # Deliberate retry in the recovered Session succeeds cleanly
            created = auth_service.register(db, payload)
            assert created.email == "checkfail@example.vn"

    with Session(engine) as final_db:
        rows = final_db.scalars(select(User)).all()
        assert len(rows) == 1
        assert rows[0].email == "checkfail@example.vn"
        assert verify_password(pw, rows[0].hashed_password) is True


# ---------------------------------------------------------------------------
# 11.4 Real PostgreSQL non-IntegrityError SQLAlchemyError (DataError 22001)
# ---------------------------------------------------------------------------


def test_registration_rolls_back_real_postgresql_non_integrity_error(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    cols = {c["name"]: c for c in inspect(engine).get_columns("users", schema="public")}
    assert cols["full_name"]["type"].length == 120

    pw = "SyntheticDataErr-Pass-123!"
    payload = RegisterRequest(
        email="dataerr@example.vn",
        full_name="Valid Full Name",
        role="customer",
        password=pw,
    )

    target_conn_holder: list[Connection] = []
    injected = False

    def overflow_full_name(
        conn: Connection,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal injected
        if (
            target_conn_holder
            and conn is target_conn_holder[0]
            and statement.lower().startswith("insert into users ")
            and not executemany
            and isinstance(parameters, dict)
            and "full_name" in parameters
        ):
            injected = True
            mutated = dict(parameters)
            mutated["full_name"] = "X" * 150  # Exceeds VARCHAR(120) -> real PG 22001 DataError
            return statement, mutated
        return statement, parameters

    with engine.connect() as conn:
        _configure_worker_connection(conn)
        target_conn_holder.append(conn)
        with Session(bind=conn) as db:
            rollbacks = 0
            original_rollback = db.rollback

            def spy_rollback() -> None:
                nonlocal rollbacks
                rollbacks += 1
                original_rollback()

            db.rollback = spy_rollback  # type: ignore[method-assign]

            event.listen(engine, "before_cursor_execute", overflow_full_name, retval=True)
            try:
                with pytest.raises(DataError) as exc_info:
                    auth_service.register(db, payload)
                assert not isinstance(exc_info.value, IntegrityError)
                assert getattr(exc_info.value.orig, "pgcode", None) == "22001"
                assert rollbacks >= 1
                # Same Session must recover cleanly after rollback
                assert db.execute(text("SELECT 1")).scalar_one() == 1
            finally:
                event.remove(engine, "before_cursor_execute", overflow_full_name)

            assert injected is True

            # Independent Session confirms zero persisted rows
            with Session(engine) as verify_db:
                assert verify_db.scalars(select(User)).all() == []

            # Deliberate retry in the recovered Session succeeds cleanly
            created = auth_service.register(db, payload)
            assert created.email == "dataerr@example.vn"

    with Session(engine) as final_db:
        rows = final_db.scalars(select(User)).all()
        assert len(rows) == 1
        assert rows[0].email == "dataerr@example.vn"
        assert rows[0].full_name == "Valid Full Name"
        assert verify_password(pw, rows[0].hashed_password) is True
