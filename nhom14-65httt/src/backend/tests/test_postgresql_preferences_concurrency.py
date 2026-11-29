"""Opt-in integration tests for Preferences concurrency on PostgreSQL 16."""

from __future__ import annotations

import threading
import time as time_mod
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.preferences import service as preference_service
from app.preferences.models import Preference
from app.preferences.schemas import PreferenceInput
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
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL preference concurrency tests.",
    ),
]

# Coordinated timeout hierarchy:
# OBSERVER_STATEMENT_TIMEOUT_MS (3s) < LOCK_POLL_TIMEOUT_SECONDS (5s)
# < WORKER_LOCK_TIMEOUT_MS (10s) < WORKER_STATEMENT_TIMEOUT_MS (12s)
# == SYNC_TIMEOUT_SECONDS (12s) < FUTURE_TIMEOUT_SECONDS (20s)
OBSERVER_STATEMENT_TIMEOUT_MS = 3_000
LOCK_POLL_TIMEOUT_SECONDS = 5.0
LOCK_POLL_INTERVAL_SECONDS = 0.05
WORKER_LOCK_TIMEOUT_MS = 10_000
WORKER_STATEMENT_TIMEOUT_MS = 12_000
SYNC_TIMEOUT_SECONDS = 12.0
FUTURE_TIMEOUT_SECONDS = 20.0


@dataclass(frozen=True)
class PreferencePayloadData:
    """Immutable 5-field preference payload (safe to pass across worker threads)."""

    regions: tuple[str, ...]
    spice_level: int
    liked_ingredients: tuple[str, ...]
    avoided_ingredients: tuple[str, ...]
    exploration_level: int

    def to_schema(self) -> PreferenceInput:
        return PreferenceInput(
            regions=list(self.regions),
            spice_level=self.spice_level,
            liked_ingredients=list(self.liked_ingredients),
            avoided_ingredients=list(self.avoided_ingredients),
            exploration_level=self.exploration_level,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "regions": list(self.regions),
            "spice_level": self.spice_level,
            "liked_ingredients": list(self.liked_ingredients),
            "avoided_ingredients": list(self.avoided_ingredients),
            "exploration_level": self.exploration_level,
        }


@dataclass(frozen=True)
class PreferenceWorkerResult:
    """Immutable primitive result returned by a preference worker."""

    worker_name: str
    user_id: int
    backend_pid: int
    saved: dict[str, Any]


PAYLOAD_INITIAL = PreferencePayloadData(
    regions=("Bắc",),
    spice_level=0,
    liked_ingredients=("gà",),
    avoided_ingredients=("tôm",),
    exploration_level=0,
)
PAYLOAD_A = PreferencePayloadData(
    regions=("Bắc", "Trung"),
    spice_level=1,
    liked_ingredients=("bò", "hành"),
    avoided_ingredients=("mắm tôm",),
    exploration_level=1,
)
PAYLOAD_B = PreferencePayloadData(
    regions=("Nam",),
    spice_level=3,
    liked_ingredients=("cá", "sả"),
    avoided_ingredients=("đậu phộng", "ngò"),
    exploration_level=2,
)


def _seed_customers(
    engine: Engine,
    *,
    count: int = 1,
    initial_preference_for_first: PreferencePayloadData | None = None,
) -> list[int]:
    """Commit customer users and optional initial preference for the first user."""
    with Session(engine) as session:
        users = [
            User(
                email=f"pref-customer-{idx}@example.vn",
                full_name=f"Khách Khẩu Vị {idx}",
                hashed_password=f"test-password-hash-{idx}",
                role=UserRole.CUSTOMER,
            )
            for idx in range(1, count + 1)
        ]
        session.add_all(users)
        session.flush()
        user_ids = [u.id for u in users]

        if initial_preference_for_first is not None:
            session.add(Preference(user_id=user_ids[0], **initial_preference_for_first.as_dict()))
        session.commit()
        return user_ids


def _configure_worker_connection(conn: Connection) -> int:
    """Apply bounded per-connection timeouts and return persistent PostgreSQL backend PID."""
    conn.execute(text(f"SET SESSION statement_timeout = '{WORKER_STATEMENT_TIMEOUT_MS}'"))
    conn.execute(text(f"SET SESSION lock_timeout = '{WORKER_LOCK_TIMEOUT_MS}'"))
    pid = int(conn.execute(text("SELECT pg_backend_pid()")).scalar_one())
    conn.commit()
    return pid


def _wait_for_blocking_pid(
    engine: Engine,
    *,
    blocked_pid: int,
    expected_blocker_pid: int,
    futures: tuple[Future[PreferenceWorkerResult], ...] = (),
    timeout: float = LOCK_POLL_TIMEOUT_SECONDS,
) -> list[int]:
    """Poll read-only `pg_blocking_pids()` on an independent observer connection."""
    deadline = time_mod.monotonic() + timeout
    last_blockers: list[int] = []
    with engine.connect() as observer:
        observer.execute(text(f"SET SESSION statement_timeout = '{OBSERVER_STATEMENT_TIMEOUT_MS}'"))
        observer.commit()
        while time_mod.monotonic() < deadline:
            raw = observer.execute(
                text("SELECT pg_blocking_pids(:pid)"),
                {"pid": blocked_pid},
            ).scalar_one()
            last_blockers = [int(p) for p in (raw or [])]
            if expected_blocker_pid in last_blockers:
                return last_blockers
            if any(fut.done() for fut in futures):
                return last_blockers
            time_mod.sleep(LOCK_POLL_INTERVAL_SECONDS)
    return last_blockers


def _collect_lock_diagnostics(
    engine: Engine,
    *,
    w1_pid: int | None,
    w2_pid: int | None,
    w1_locked: bool,
    w2_entering_lock: bool,
    fut1: Future[PreferenceWorkerResult],
    fut2: Future[PreferenceWorkerResult],
    blockers: list[int],
) -> str:
    """Collect safe read-only pg_stat_activity diagnostics for the two test PIDs only."""
    activity_rows: list[dict[str, Any]] = []
    target_pids = [p for p in (w1_pid, w2_pid) if p is not None]
    if target_pids:
        with engine.connect() as observer:
            observer.execute(
                text(f"SET SESSION statement_timeout = '{OBSERVER_STATEMENT_TIMEOUT_MS}'")
            )
            observer.commit()
            rows = observer.execute(
                text(
                    """
                    SELECT pid, state, wait_event_type, wait_event,
                           pg_blocking_pids(pid) AS blocked_by
                    FROM pg_stat_activity
                    WHERE datname = current_database() AND pid = ANY(:pids)
                    ORDER BY pid
                    """
                ),
                {"pids": target_pids},
            ).mappings()
            activity_rows = [dict(row) for row in rows]

    def _fut_state(fut: Future[PreferenceWorkerResult]) -> str:
        if not fut.done():
            return "running"
        exc = fut.exception()
        return f"failed({type(exc).__name__}: {exc})" if exc is not None else "completed"

    return (
        f"w1_pid={w1_pid}, w2_pid={w2_pid}, "
        f"w1_locked_user={w1_locked}, w2_entering_user_lock={w2_entering_lock}, "
        f"fut1={_fut_state(fut1)}, fut2={_fut_state(fut2)}, "
        f"observed_blockers={blockers}, pg_stat_activity={activity_rows}"
    )


def _run_contended_preference_saves(
    engine: Engine,
    *,
    user_id: int,
    first_payload: PreferencePayloadData,
    second_payload: PreferencePayloadData,
) -> tuple[PreferenceWorkerResult, PreferenceWorkerResult]:
    """Run two `save_preference` calls on the same customer with proven User row-lock wait."""
    w1_locked_user = threading.Event()
    release_w1 = threading.Event()
    w2_entering_user_lock = threading.Event()
    pids: dict[str, int] = {}
    conns: dict[str, Connection] = {}

    def signal_w2_entering(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get("w2") is conn
            and "from users" in sql_lower
            and "for update" in sql_lower
            and not w2_entering_user_lock.is_set()
        ):
            w2_entering_user_lock.set()

    def pause_w1_after_lock(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get("w1") is conn
            and "from users" in sql_lower
            and "for update" in sql_lower
            and not w1_locked_user.is_set()
        ):
            w1_locked_user.set()
            assert release_w1.wait(timeout=SYNC_TIMEOUT_SECONDS), "Timed out releasing worker 1"

    def run_worker(name: str, data: PreferencePayloadData) -> PreferenceWorkerResult:
        with engine.connect() as conn:
            pid = _configure_worker_connection(conn)
            pids[name] = pid
            conns[name] = conn
            with Session(bind=conn) as session:
                out = preference_service.save_preference(session, user_id, data.to_schema())
                return PreferenceWorkerResult(
                    worker_name=name,
                    user_id=user_id,
                    backend_pid=pid,
                    saved=out.model_dump(),
                )

    event.listen(engine, "before_cursor_execute", signal_w2_entering)
    event.listen(engine, "after_cursor_execute", pause_w1_after_lock)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(run_worker, "w1", first_payload)
        assert w1_locked_user.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            "Worker 1 did not acquire User FOR UPDATE lock in time"
        )

        fut2 = executor.submit(run_worker, "w2", second_payload)
        assert w2_entering_user_lock.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            "Worker 2 did not reach User FOR UPDATE lock in time"
        )

        blockers = _wait_for_blocking_pid(
            engine,
            blocked_pid=pids["w2"],
            expected_blocker_pid=pids["w1"],
            futures=(fut1, fut2),
        )
        if pids["w1"] not in blockers:
            diag = _collect_lock_diagnostics(
                engine,
                w1_pid=pids.get("w1"),
                w2_pid=pids.get("w2"),
                w1_locked=w1_locked_user.is_set(),
                w2_entering_lock=w2_entering_user_lock.is_set(),
                fut1=fut1,
                fut2=fut2,
                blockers=blockers,
            )
            pytest.fail(
                f"Expected w1 PID {pids['w1']} to block w2 PID {pids['w2']}; diagnostics: {diag}"
            )

        release_w1.set()
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        release_w1.set()
        executor.shutdown(wait=True)
        event.remove(engine, "before_cursor_execute", signal_w2_entering)
        event.remove(engine, "after_cursor_execute", pause_w1_after_lock)

    assert r1.backend_pid != r2.backend_pid
    return r1, r2


# ---------------------------------------------------------------------------
# 9.2 Concurrent first-time preference creation
# ---------------------------------------------------------------------------


def test_concurrent_first_time_preference_creation_replaces_cleanly(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    (user_id,) = _seed_customers(engine, count=1, initial_preference_for_first=None)

    r1, r2 = _run_contended_preference_saves(
        engine,
        user_id=user_id,
        first_payload=PAYLOAD_A,
        second_payload=PAYLOAD_B,
    )

    assert r1.saved == PAYLOAD_A.as_dict()
    assert r2.saved == PAYLOAD_B.as_dict()

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(Preference)).all()
        assert len(rows) == 1
        assert rows[0].user_id == user_id
        fetched = preference_service.get_preference(verify_db, user_id)
        assert fetched.model_dump() == PAYLOAD_B.as_dict()


# ---------------------------------------------------------------------------
# 9.3 Concurrent existing preference updates (full replacement semantics)
# ---------------------------------------------------------------------------


def test_concurrent_existing_preference_updates_preserve_full_replacement(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    (user_id,) = _seed_customers(engine, count=1, initial_preference_for_first=PAYLOAD_INITIAL)

    r1, r2 = _run_contended_preference_saves(
        engine,
        user_id=user_id,
        first_payload=PAYLOAD_A,
        second_payload=PAYLOAD_B,
    )

    assert r1.saved == PAYLOAD_A.as_dict()
    assert r2.saved == PAYLOAD_B.as_dict()

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(Preference)).all()
        assert len(rows) == 1
        fetched = preference_service.get_preference(verify_db, user_id)
        assert fetched.model_dump() == PAYLOAD_B.as_dict()


# ---------------------------------------------------------------------------
# 9.4 Different customers concurrent preferences
# ---------------------------------------------------------------------------


def test_different_customers_concurrent_preferences_isolated(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    user_1_id, user_2_id = _seed_customers(engine, count=2)

    barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)

    def run_worker(name: str, uid: int, data: PreferencePayloadData) -> PreferenceWorkerResult:
        with engine.connect() as conn:
            pid = _configure_worker_connection(conn)
            barrier.wait(timeout=SYNC_TIMEOUT_SECONDS)
            with Session(bind=conn) as session:
                out = preference_service.save_preference(session, uid, data.to_schema())
                return PreferenceWorkerResult(
                    worker_name=name,
                    user_id=uid,
                    backend_pid=pid,
                    saved=out.model_dump(),
                )

    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(run_worker, "c1", user_1_id, PAYLOAD_A)
        fut2 = executor.submit(run_worker, "c2", user_2_id, PAYLOAD_B)
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        barrier.abort()
        executor.shutdown(wait=True)

    assert r1.backend_pid != r2.backend_pid
    assert r1.saved == PAYLOAD_A.as_dict()
    assert r2.saved == PAYLOAD_B.as_dict()

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(Preference).order_by(Preference.user_id)).all()
        assert len(rows) == 2
        assert preference_service.get_preference(verify_db, user_1_id).model_dump() == (
            PAYLOAD_A.as_dict()
        )
        assert preference_service.get_preference(verify_db, user_2_id).model_dump() == (
            PAYLOAD_B.as_dict()
        )


# ---------------------------------------------------------------------------
# 9.5 Preference update rollback (real PostgreSQL CHECK violation on UPDATE)
# ---------------------------------------------------------------------------


def test_preference_update_rolls_back_on_postgresql_check_violation(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    (user_id,) = _seed_customers(engine, count=1, initial_preference_for_first=PAYLOAD_INITIAL)

    injected_count = 0

    def corrupt_preference_spice_level(
        _conn: Connection,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal injected_count
        if (
            statement.lower().startswith("update preferences ")
            and not executemany
            and isinstance(parameters, dict)
            and "spice_level" in parameters
        ):
            injected_count += 1
            mutated = dict(parameters)
            mutated["spice_level"] = 9  # Violates ck_preferences_spice_level (0..3) in PostgreSQL
            return statement, mutated
        return statement, parameters

    event.listen(engine, "before_cursor_execute", corrupt_preference_spice_level, retval=True)
    try:
        with engine.connect() as conn:
            _configure_worker_connection(conn)
            with Session(bind=conn) as session:
                with pytest.raises(IntegrityError) as exc_info:
                    preference_service.save_preference(session, user_id, PAYLOAD_B.to_schema())
                orig = exc_info.value.orig
                assert getattr(orig, "pgcode", None) == "23514"
                assert (
                    getattr(getattr(orig, "diag", None), "constraint_name", None)
                    == "ck_preferences_spice_level"
                )
                assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "before_cursor_execute", corrupt_preference_spice_level)

    assert injected_count >= 1

    # Verify ALL 5 original fields remain completely intact (zero mixed-field state)
    with Session(engine) as verify_db:
        assert len(verify_db.scalars(select(Preference)).all()) == 1
        fetched = preference_service.get_preference(verify_db, user_id)
        assert fetched.model_dump() == PAYLOAD_INITIAL.as_dict()

    # After removing fault injection, valid save_preference succeeds cleanly
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            out = preference_service.save_preference(retry_session, user_id, PAYLOAD_B.to_schema())
            assert out.model_dump() == PAYLOAD_B.as_dict()

    with Session(engine) as final_db:
        assert preference_service.get_preference(final_db, user_id).model_dump() == (
            PAYLOAD_B.as_dict()
        )
