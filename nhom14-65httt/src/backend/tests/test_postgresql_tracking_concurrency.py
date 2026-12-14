"""Opt-in integration tests for Tracking transaction & concurrency on PostgreSQL 16."""

from __future__ import annotations

import threading
import time as time_mod
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, inspect, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.exceptions import AppError, ConflictError, NotFoundError
from app.menu.models import CanonicalDish, MenuItem
from app.restaurants.models import Restaurant, RestaurantStatus
from app.tracking import service as tracking_service
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
from app.tracking.schemas import EventBatch, EventInput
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
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL tracking concurrency tests.",
    ),
]

FIXED_NOW = datetime(2026, 11, 29, 5, 0, tzinfo=UTC)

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
class TrackingSeed:
    """Primitive IDs for committed tracking baseline (safe across threads)."""

    customer_1_id: int
    customer_2_id: int
    item_1_id: int
    item_2_id: int
    session_1_id: UUID
    session_2_id: UUID
    request_1_id: UUID
    request_2_id: UUID
    impression_1_id: int
    impression_2_id: int


@dataclass(frozen=True)
class BatchWorkerOutcome:
    """Immutable primitive result returned by a tracking ingestion worker."""

    worker_name: str
    user_id: int
    backend_pid: int
    accepted: int | None
    duplicates: int | None
    error_type: str | None
    error_code: str | None


def _pin_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fix wall-clock source only (does not mock event time-window validation)."""
    monkeypatch.setattr(tracking_service, "utcnow", lambda: FIXED_NOW)


def _seed_tracking_baseline(engine: Engine) -> TrackingSeed:
    """Commit 2 customers, 1 restaurant, 2 items, and 2 recommendation requests/impressions."""
    with Session(engine) as session:
        c1 = User(
            email="track-c1@example.vn",
            full_name="Khách Tracking 1",
            hashed_password="test-password-hash-1",
            role=UserRole.CUSTOMER,
        )
        c2 = User(
            email="track-c2@example.vn",
            full_name="Khách Tracking 2",
            hashed_password="test-password-hash-2",
            role=UserRole.CUSTOMER,
        )
        restaurant = Restaurant(
            name="Quán Tracking",
            address="Số 30 Nguyễn Du, Hà Nội",
            latitude=21.0185,
            longitude=105.8475,
            delivery_radius_km=10.0,
            opens_at=time(8, 0),
            closes_at=time(22, 0),
            accepting_orders=True,
            status=RestaurantStatus.APPROVED,
        )
        dish_1 = CanonicalDish(name="Phở Bò Tái", region="Bắc", method="nước")
        dish_2 = CanonicalDish(name="Bún Thang", region="Bắc", method="nước")
        session.add_all([c1, c2, restaurant, dish_1, dish_2])
        session.flush()

        item_1 = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish_1.id,
            name="Phở Bò Tái",
            price=55_000,
            is_available=True,
        )
        item_2 = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish_2.id,
            name="Bún Thang Hà Nội",
            price=60_000,
            is_available=True,
        )
        session.add_all([item_1, item_2])
        session.flush()

        session_1_id = uuid4()
        session_2_id = uuid4()
        req_1 = RecommendationRequest(
            id=uuid4(),
            user_id=c1.id,
            session_id=session_1_id,
            algorithm_version="content_v1",
            created_at=FIXED_NOW - timedelta(minutes=10),
        )
        req_2 = RecommendationRequest(
            id=uuid4(),
            user_id=c2.id,
            session_id=session_2_id,
            algorithm_version="content_v1",
            created_at=FIXED_NOW - timedelta(minutes=10),
        )
        session.add_all([req_1, req_2])
        session.flush()

        imp_1 = RecommendationImpression(
            request_id=req_1.id,
            menu_item_id=item_1.id,
            rank=1,
            displayed_at=None,
        )
        imp_2 = RecommendationImpression(
            request_id=req_2.id,
            menu_item_id=item_2.id,
            rank=1,
            displayed_at=None,
        )
        session.add_all([imp_1, imp_2])
        session.commit()

        return TrackingSeed(
            customer_1_id=c1.id,
            customer_2_id=c2.id,
            item_1_id=item_1.id,
            item_2_id=item_2.id,
            session_1_id=session_1_id,
            session_2_id=session_2_id,
            request_1_id=req_1.id,
            request_2_id=req_2.id,
            impression_1_id=imp_1.id,
            impression_2_id=imp_2.id,
        )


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
    futures: tuple[Future[BatchWorkerOutcome], ...] = (),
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
    fut1: Future[BatchWorkerOutcome],
    fut2: Future[BatchWorkerOutcome],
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

    def _fut_state(fut: Future[BatchWorkerOutcome]) -> str:
        if not fut.done():
            return "running"
        exc = fut.exception()
        return f"failed({type(exc).__name__}: {exc})" if exc is not None else "completed"

    return (
        f"w1_pid={w1_pid}, w2_pid={w2_pid}, "
        f"w1_locked_impression={w1_locked}, w2_entering_impression_lock={w2_entering_lock}, "
        f"fut1={_fut_state(fut1)}, fut2={_fut_state(fut2)}, "
        f"observed_blockers={blockers}, pg_stat_activity={activity_rows}"
    )


def _run_ingest_worker(
    engine: Engine,
    *,
    worker_name: str,
    user_id: int,
    batch: EventBatch,
    pid_sink: dict[str, int] | None = None,
    conn_sink: dict[str, Connection] | None = None,
    start_barrier: threading.Barrier | None = None,
) -> BatchWorkerOutcome:
    """Execute production `ingest_events` on an isolated Connection + Session."""
    with engine.connect() as conn:
        pid = _configure_worker_connection(conn)
        if pid_sink is not None:
            pid_sink[worker_name] = pid
        if conn_sink is not None:
            conn_sink[worker_name] = conn
        if start_barrier is not None:
            start_barrier.wait(timeout=SYNC_TIMEOUT_SECONDS)

        with Session(bind=conn) as session:
            try:
                res = tracking_service.ingest_events(session, user_id, batch)
                return BatchWorkerOutcome(
                    worker_name=worker_name,
                    user_id=user_id,
                    backend_pid=pid,
                    accepted=res.accepted,
                    duplicates=res.duplicates,
                    error_type=None,
                    error_code=None,
                )
            except AppError as exc:
                return BatchWorkerOutcome(
                    worker_name=worker_name,
                    user_id=user_id,
                    backend_pid=pid,
                    accepted=None,
                    duplicates=None,
                    error_type=type(exc).__name__,
                    error_code=exc.code,
                )


def _run_duplicate_insert_race(
    engine: Engine,
    *,
    user_1_id: int,
    batch_1: EventBatch,
    user_2_id: int,
    batch_2: EventBatch,
) -> tuple[BatchWorkerOutcome, BatchWorkerOutcome, list[tuple[str, str | None]]]:
    """Synchronize two workers right before INSERT INTO interaction_events to force 23505."""
    insert_barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)
    synced_threads: set[int] = set()
    sync_lock = threading.Lock()
    observed_pg_errors: list[tuple[str, str | None]] = []

    def barrier_before_insert(
        _conn: Connection,
        _cursor: Any,
        statement: str,
        _params: Any,
        _ctx: Any,
        _many: bool,
    ) -> None:
        if statement.lower().startswith("insert into interaction_events "):
            tid = threading.get_ident()
            with sync_lock:
                if tid in synced_threads:
                    return
                synced_threads.add(tid)
            insert_barrier.wait(timeout=SYNC_TIMEOUT_SECONDS)

    def record_pg_error(exception_context: Any) -> None:
        orig = exception_context.original_exception
        pgcode = getattr(orig, "pgcode", None)
        if pgcode is not None:
            diag = getattr(orig, "diag", None)
            observed_pg_errors.append((str(pgcode), getattr(diag, "constraint_name", None)))

    event.listen(engine, "before_cursor_execute", barrier_before_insert)
    event.listen(engine, "handle_error", record_pg_error)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name="w1",
            user_id=user_1_id,
            batch=batch_1,
        )
        fut2 = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name="w2",
            user_id=user_2_id,
            batch=batch_2,
        )
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        insert_barrier.abort()
        executor.shutdown(wait=True)
        event.remove(engine, "before_cursor_execute", barrier_before_insert)
        event.remove(engine, "handle_error", record_pg_error)

    assert r1.backend_pid != r2.backend_pid
    return r1, r2, observed_pg_errors


def _run_contended_impression_batches(
    engine: Engine,
    *,
    first_name: str,
    first_user_id: int,
    first_batch: EventBatch,
    second_name: str,
    second_user_id: int,
    second_batch: EventBatch,
) -> tuple[BatchWorkerOutcome, BatchWorkerOutcome]:
    """Run two batches contending on `SELECT ... FROM recommendation_impressions ... FOR UPDATE`."""
    w1_locked = threading.Event()
    release_w1 = threading.Event()
    w2_entering = threading.Event()
    pids: dict[str, int] = {}
    conns: dict[str, Connection] = {}

    def signal_w2_entering(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get(second_name) is conn
            and "from recommendation_impressions" in sql_lower
            and "for update" in sql_lower
            and not w2_entering.is_set()
        ):
            w2_entering.set()

    def pause_w1_after_lock(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get(first_name) is conn
            and "from recommendation_impressions" in sql_lower
            and "for update" in sql_lower
            and not w1_locked.is_set()
        ):
            w1_locked.set()
            assert release_w1.wait(timeout=SYNC_TIMEOUT_SECONDS), "Timed out releasing worker 1"

    event.listen(engine, "before_cursor_execute", signal_w2_entering)
    event.listen(engine, "after_cursor_execute", pause_w1_after_lock)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name=first_name,
            user_id=first_user_id,
            batch=first_batch,
            pid_sink=pids,
            conn_sink=conns,
        )
        assert w1_locked.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            f"Worker {first_name} did not acquire RecommendationImpression FOR UPDATE lock"
        )

        fut2 = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name=second_name,
            user_id=second_user_id,
            batch=second_batch,
            pid_sink=pids,
            conn_sink=conns,
        )
        assert w2_entering.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            f"Worker {second_name} did not reach RecommendationImpression FOR UPDATE lock"
        )

        blockers = _wait_for_blocking_pid(
            engine,
            blocked_pid=pids[second_name],
            expected_blocker_pid=pids[first_name],
            futures=(fut1, fut2),
        )
        if pids[first_name] not in blockers:
            diag = _collect_lock_diagnostics(
                engine,
                w1_pid=pids.get(first_name),
                w2_pid=pids.get(second_name),
                w1_locked=w1_locked.is_set(),
                w2_entering_lock=w2_entering.is_set(),
                fut1=fut1,
                fut2=fut2,
                blockers=blockers,
            )
            pytest.fail(
                f"Expected {first_name} PID {pids[first_name]} to block "
                f"{second_name} PID {pids[second_name]}; diagnostics: {diag}"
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
# 10.1 Concurrent identical batches -> proves 23505 + full-batch recovery
# ---------------------------------------------------------------------------


def test_concurrent_identical_batches_recover_via_postgresql_23505(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)
    events_pk = inspect(engine).get_pk_constraint("interaction_events", schema="public")["name"]

    e1_id, e2_id = uuid4(), uuid4()
    t1 = FIXED_NOW - timedelta(seconds=30)
    t2 = FIXED_NOW - timedelta(seconds=10)

    def _make_batch() -> EventBatch:
        return EventBatch(
            events=[
                EventInput(
                    event_id=e1_id,
                    session_id=seed.session_1_id,
                    event_type=EventType.SESSION_START,
                    occurred_at=t1,
                ),
                EventInput(
                    event_id=e2_id,
                    session_id=seed.session_1_id,
                    event_type=EventType.SESSION_END,
                    occurred_at=t2,
                ),
            ]
        )

    r1, r2, pg_errors = _run_duplicate_insert_race(
        engine,
        user_1_id=seed.customer_1_id,
        batch_1=_make_batch(),
        user_2_id=seed.customer_1_id,
        batch_2=_make_batch(),
    )

    assert ("23505", events_pk) in pg_errors
    assert r1.error_code is None and r2.error_code is None
    assert sorted([(r1.accepted, r1.duplicates), (r2.accepted, r2.duplicates)]) == [
        (0, 2),
        (2, 0),
    ]

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 2
        by_id = {row.event_id: row for row in rows}
        assert set(by_id) == {e1_id, e2_id}
        assert by_id[e1_id].event_type == EventType.SESSION_START
        assert by_id[e2_id].event_type == EventType.SESSION_END
        assert all(row.user_id == seed.customer_1_id for row in rows)
        assert all(row.is_simulated is False for row in rows)


# ---------------------------------------------------------------------------
# 10.2 Concurrent same event_id, different payload -> EVENT_ID_CONFLICT
# ---------------------------------------------------------------------------


def test_concurrent_same_event_id_different_payload_conflicts(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)
    events_pk = inspect(engine).get_pk_constraint("interaction_events", schema="public")["name"]

    shared_event_id = uuid4()
    batch_start = EventBatch(
        events=[
            EventInput(
                event_id=shared_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=FIXED_NOW - timedelta(seconds=20),
            )
        ]
    )
    batch_end = EventBatch(
        events=[
            EventInput(
                event_id=shared_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_END,
                occurred_at=FIXED_NOW - timedelta(seconds=5),
            )
        ]
    )

    r1, r2, pg_errors = _run_duplicate_insert_race(
        engine,
        user_1_id=seed.customer_1_id,
        batch_1=batch_start,
        user_2_id=seed.customer_1_id,
        batch_2=batch_end,
    )

    assert ("23505", events_pk) in pg_errors
    outcomes = [r1, r2]
    winners = [o for o in outcomes if o.accepted == 1 and o.duplicates == 0]
    conflicts = [o for o in outcomes if o.error_code == "EVENT_ID_CONFLICT"]
    assert len(winners) == 1
    assert len(conflicts) == 1
    assert conflicts[0].error_type == "ConflictError"

    expected_type = (
        EventType.SESSION_START if winners[0].worker_name == "w1" else EventType.SESSION_END
    )
    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 1
        assert rows[0].event_id == shared_event_id
        assert rows[0].event_type == expected_type
        assert rows[0].user_id == seed.customer_1_id


# ---------------------------------------------------------------------------
# 10.3 Cross-customer event_id collision -> EVENT_ID_CONFLICT, no leakage
# ---------------------------------------------------------------------------


def test_cross_customer_event_id_collision_conflicts_without_leakage(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)
    events_pk = inspect(engine).get_pk_constraint("interaction_events", schema="public")["name"]

    shared_event_id = uuid4()
    ts = FIXED_NOW - timedelta(seconds=15)
    batch_c1 = EventBatch(
        events=[
            EventInput(
                event_id=shared_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=ts,
            )
        ]
    )
    batch_c2 = EventBatch(
        events=[
            EventInput(
                event_id=shared_event_id,
                session_id=seed.session_2_id,
                event_type=EventType.SESSION_START,
                occurred_at=ts,
            )
        ]
    )

    r1, r2, pg_errors = _run_duplicate_insert_race(
        engine,
        user_1_id=seed.customer_1_id,
        batch_1=batch_c1,
        user_2_id=seed.customer_2_id,
        batch_2=batch_c2,
    )

    assert ("23505", events_pk) in pg_errors
    outcomes = [r1, r2]
    winners = [o for o in outcomes if o.accepted == 1 and o.duplicates == 0]
    conflicts = [o for o in outcomes if o.error_code == "EVENT_ID_CONFLICT"]
    assert len(winners) == 1
    assert len(conflicts) == 1
    assert conflicts[0].error_type == "ConflictError"
    assert conflicts[0].accepted is None and conflicts[0].duplicates is None

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 1
        assert rows[0].event_id == shared_event_id
        assert rows[0].user_id == winners[0].user_id


# ---------------------------------------------------------------------------
# 10.4 Partially overlapping batches -> losing batch rolls back completely
# ---------------------------------------------------------------------------


def test_partially_overlapping_batches_roll_back_losing_batch_and_allow_retry(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)
    events_pk = inspect(engine).get_pk_constraint("interaction_events", schema="public")["name"]

    shared_x = uuid4()
    unique_a = uuid4()
    unique_b = uuid4()
    t_unique = FIXED_NOW - timedelta(seconds=30)
    t_shared = FIXED_NOW - timedelta(seconds=10)

    batch_a = EventBatch(
        events=[
            EventInput(
                event_id=unique_a,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=t_unique,
            ),
            EventInput(
                event_id=shared_x,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_END,
                occurred_at=t_shared,
            ),
        ]
    )
    batch_b = EventBatch(
        events=[
            EventInput(
                event_id=unique_b,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=t_unique,
            ),
            EventInput(
                event_id=shared_x,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_END,
                occurred_at=t_shared,
            ),
        ]
    )

    r1, r2, pg_errors = _run_duplicate_insert_race(
        engine,
        user_1_id=seed.customer_1_id,
        batch_1=batch_a,
        user_2_id=seed.customer_1_id,
        batch_2=batch_b,
    )

    assert ("23505", events_pk) in pg_errors
    outcomes = [r1, r2]
    winners = [o for o in outcomes if o.accepted == 2 and o.duplicates == 0]
    conflicts = [o for o in outcomes if o.error_code == "EVENT_ID_CONFLICT"]
    assert len(winners) == 1
    assert len(conflicts) == 1

    winner_unique = unique_a if winners[0].worker_name == "w1" else unique_b
    loser_unique = unique_b if winners[0].worker_name == "w1" else unique_a
    losing_batch = batch_b if winners[0].worker_name == "w1" else batch_a

    # Zero partial persistence from losing batch
    with Session(engine) as verify_db:
        persisted_ids = {row.event_id for row in verify_db.scalars(select(InteractionEvent)).all()}
        assert persisted_ids == {winner_unique, shared_x}
        assert loser_unique not in persisted_ids

    # Sequential retry of losing batch counts shared_x as duplicate and accepts loser_unique
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            retry_res = tracking_service.ingest_events(
                retry_session, seed.customer_1_id, losing_batch
            )
            assert retry_res.accepted == 1
            assert retry_res.duplicates == 1

    with Session(engine) as final_db:
        persisted_ids = {row.event_id for row in final_db.scalars(select(InteractionEvent)).all()}
        assert persisted_ids == {unique_a, unique_b, shared_x}


# ---------------------------------------------------------------------------
# 10.5 Concurrent impression and click (both lock-acquisition orders)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("first_actor", ["impression", "click"])
def test_concurrent_impression_and_click_contended(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
    first_actor: str,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)

    t_imp = FIXED_NOW - timedelta(seconds=20)
    t_click = FIXED_NOW - timedelta(seconds=10)
    imp_event_id = uuid4()
    click_event_id = uuid4()

    imp_batch = EventBatch(
        events=[
            EventInput(
                event_id=imp_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_imp,
            )
        ]
    )
    click_batch = EventBatch(
        events=[
            EventInput(
                event_id=click_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.CLICK,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_click,
            )
        ]
    )

    if first_actor == "impression":
        r_imp, r_click = _run_contended_impression_batches(
            engine,
            first_name="impression",
            first_user_id=seed.customer_1_id,
            first_batch=imp_batch,
            second_name="click",
            second_user_id=seed.customer_1_id,
            second_batch=click_batch,
        )
        assert (r_imp.accepted, r_imp.duplicates, r_imp.error_code) == (1, 0, None)
        assert (r_click.accepted, r_click.duplicates, r_click.error_code) == (1, 0, None)
    else:
        r_click, r_imp = _run_contended_impression_batches(
            engine,
            first_name="click",
            first_user_id=seed.customer_1_id,
            first_batch=click_batch,
            second_name="impression",
            second_user_id=seed.customer_1_id,
            second_batch=imp_batch,
        )
        assert r_click.error_type == "ConflictError"
        assert r_click.error_code == "IMPRESSION_NOT_DISPLAYED"
        assert (r_imp.accepted, r_imp.duplicates, r_imp.error_code) == (1, 0, None)

    with Session(engine) as verify_db:
        imp = verify_db.get(RecommendationImpression, seed.impression_1_id)
        assert imp is not None
        assert imp.displayed_at == t_imp

        rows = verify_db.scalars(select(InteractionEvent)).all()
        if first_actor == "impression":
            assert {r.event_id for r in rows} == {imp_event_id, click_event_id}
        else:
            assert {r.event_id for r in rows} == {imp_event_id}


# ---------------------------------------------------------------------------
# 10.6 Impression timestamp consistency (first committed impression wins)
# ---------------------------------------------------------------------------


def test_concurrent_impressions_preserve_first_displayed_at(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)

    t_first = FIXED_NOW - timedelta(minutes=1)
    t_second_earlier = FIXED_NOW - timedelta(minutes=5)
    e1_id, e2_id = uuid4(), uuid4()

    batch_1 = EventBatch(
        events=[
            EventInput(
                event_id=e1_id,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_first,
            )
        ]
    )
    batch_2 = EventBatch(
        events=[
            EventInput(
                event_id=e2_id,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_second_earlier,
            )
        ]
    )

    r1, r2 = _run_contended_impression_batches(
        engine,
        first_name="imp_1",
        first_user_id=seed.customer_1_id,
        first_batch=batch_1,
        second_name="imp_2",
        second_user_id=seed.customer_1_id,
        second_batch=batch_2,
    )

    assert (r1.accepted, r1.duplicates, r1.error_code) == (1, 0, None)
    assert (r2.accepted, r2.duplicates, r2.error_code) == (1, 0, None)

    with Session(engine) as verify_db:
        imp = verify_db.get(RecommendationImpression, seed.impression_1_id)
        assert imp is not None
        # Second worker must NOT overwrite non-NULL displayed_at set by first committed worker
        assert imp.displayed_at == t_first
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert {r.event_id for r in rows} == {e1_id, e2_id}


# ---------------------------------------------------------------------------
# 10.7 Atomic rollback – invalid event at end of batch after flush
# ---------------------------------------------------------------------------


def test_batch_rolls_back_atomically_on_invalid_second_event(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)

    e1_id, e2_id = uuid4(), uuid4()
    invalid_batch = EventBatch(
        events=[
            EventInput(
                event_id=e1_id,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=FIXED_NOW - timedelta(seconds=20),
            ),
            EventInput(
                event_id=e2_id,
                session_id=seed.session_1_id,
                event_type=EventType.ADD_TO_CART,
                menu_item_id=999_999,  # Nonexistent menu item -> triggers NotFoundError
                occurred_at=FIXED_NOW - timedelta(seconds=10),
            ),
        ]
    )

    observed_event_insert = False

    def track_event_insert(
        _conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        nonlocal observed_event_insert
        if statement.lower().startswith("insert into interaction_events "):
            observed_event_insert = True

    event.listen(engine, "after_cursor_execute", track_event_insert)
    try:
        with engine.connect() as conn:
            _configure_worker_connection(conn)
            with Session(bind=conn) as session:
                with pytest.raises(NotFoundError) as exc_info:
                    tracking_service.ingest_events(session, seed.customer_1_id, invalid_batch)
                assert exc_info.value.code == "NOT_FOUND"
                assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "after_cursor_execute", track_event_insert)

    # Confirm autoflush actually executed INSERT INTO interaction_events before NotFoundError
    assert observed_event_insert is True

    with Session(engine) as verify_db:
        assert verify_db.scalars(select(InteractionEvent)).all() == []
        assert verify_db.get(RecommendationImpression, seed.impression_1_id) is not None

    # Valid retry batch succeeds cleanly
    valid_batch = EventBatch(
        events=[
            EventInput(
                event_id=e1_id,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=FIXED_NOW - timedelta(seconds=20),
            ),
            EventInput(
                event_id=e2_id,
                session_id=seed.session_1_id,
                event_type=EventType.ADD_TO_CART,
                menu_item_id=seed.item_1_id,
                occurred_at=FIXED_NOW - timedelta(seconds=10),
            ),
        ]
    )
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            res = tracking_service.ingest_events(retry_session, seed.customer_1_id, valid_batch)
            assert (res.accepted, res.duplicates) == (2, 0)

    with Session(engine) as final_db:
        assert {r.event_id for r in final_db.scalars(select(InteractionEvent)).all()} == {
            e1_id,
            e2_id,
        }


# ---------------------------------------------------------------------------
# 10.8 Atomic rollback – impression displayed_at side effect on PG CHECK error
# ---------------------------------------------------------------------------


def test_batch_rolls_back_impression_displayed_at_on_pg_check_violation(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)

    t_imp = FIXED_NOW - timedelta(seconds=20)
    t_end = FIXED_NOW - timedelta(seconds=5)
    imp_event_id, end_event_id = uuid4(), uuid4()
    batch = EventBatch(
        events=[
            EventInput(
                event_id=imp_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_imp,
            ),
            EventInput(
                event_id=end_event_id,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_END,
                occurred_at=t_end,
            ),
        ]
    )

    observed_imp_update = False
    observed_check_errors: list[tuple[str, str | None]] = []

    def corrupt_session_end_value(
        _conn: Connection,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        sql_lower = statement.lower()
        if sql_lower.startswith("insert into interaction_events "):
            if executemany and isinstance(parameters, (list, tuple)):
                mutated_list = []
                for row in parameters:
                    if isinstance(row, dict) and row.get("event_type") == "session_end":
                        copy = dict(row)
                        copy["value"] = 1  # Violates ck_interaction_events_feedback in PG
                        mutated_list.append(copy)
                    else:
                        mutated_list.append(row)
                return statement, mutated_list
            if isinstance(parameters, dict) and parameters.get("event_type") == "session_end":
                copy = dict(parameters)
                copy["value"] = 1
                return statement, copy
        return statement, parameters

    def observe_imp_update(
        _conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        nonlocal observed_imp_update
        if statement.lower().startswith("update recommendation_impressions "):
            observed_imp_update = True

    def record_pg_error(exception_context: Any) -> None:
        orig = exception_context.original_exception
        pgcode = getattr(orig, "pgcode", None)
        if pgcode is not None:
            diag = getattr(orig, "diag", None)
            observed_check_errors.append((str(pgcode), getattr(diag, "constraint_name", None)))

    event.listen(engine, "before_cursor_execute", corrupt_session_end_value, retval=True)
    event.listen(engine, "after_cursor_execute", observe_imp_update)
    event.listen(engine, "handle_error", record_pg_error)
    try:
        with engine.connect() as conn:
            _configure_worker_connection(conn)
            with Session(bind=conn) as session:
                # Production ingest_events maps unrecoverable IntegrityError -> EVENT_ID_CONFLICT
                with pytest.raises(AppError) as exc_info:
                    tracking_service.ingest_events(session, seed.customer_1_id, batch)
                assert exc_info.value.code == "EVENT_ID_CONFLICT"
                assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "before_cursor_execute", corrupt_session_end_value)
        event.remove(engine, "after_cursor_execute", observe_imp_update)
        event.remove(engine, "handle_error", record_pg_error)

    assert observed_imp_update is True
    assert ("23514", "ck_interaction_events_feedback") in observed_check_errors

    # Verify both events AND displayed_at side effect rolled back completely
    with Session(engine) as verify_db:
        assert verify_db.scalars(select(InteractionEvent)).all() == []
        imp = verify_db.get(RecommendationImpression, seed.impression_1_id)
        assert imp is not None
        assert imp.displayed_at is None

    # After removing fault injection, valid batch commits both events and displayed_at
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            res = tracking_service.ingest_events(retry_session, seed.customer_1_id, batch)
            assert (res.accepted, res.duplicates) == (2, 0)

    with Session(engine) as final_db:
        assert {r.event_id for r in final_db.scalars(select(InteractionEvent)).all()} == {
            imp_event_id,
            end_event_id,
        }
        imp = final_db.get(RecommendationImpression, seed.impression_1_id)
        assert imp is not None and imp.displayed_at == t_imp


# ---------------------------------------------------------------------------
# 10.9 Independent concurrent batches for two customers
# ---------------------------------------------------------------------------


def test_independent_concurrent_batches_for_two_customers(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)

    t1 = FIXED_NOW - timedelta(seconds=30)
    t2 = FIXED_NOW - timedelta(seconds=10)
    c1_imp_id, c1_click_id = uuid4(), uuid4()
    c2_imp_id, c2_click_id = uuid4(), uuid4()

    batch_c1 = EventBatch(
        events=[
            EventInput(
                event_id=c1_imp_id,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t1,
            ),
            EventInput(
                event_id=c1_click_id,
                session_id=seed.session_1_id,
                event_type=EventType.CLICK,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t2,
            ),
        ]
    )
    batch_c2 = EventBatch(
        events=[
            EventInput(
                event_id=c2_imp_id,
                session_id=seed.session_2_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_2_id,
                menu_item_id=seed.item_2_id,
                occurred_at=t1,
            ),
            EventInput(
                event_id=c2_click_id,
                session_id=seed.session_2_id,
                event_type=EventType.CLICK,
                request_id=seed.request_2_id,
                menu_item_id=seed.item_2_id,
                occurred_at=t2,
            ),
        ]
    )

    barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name="c1",
            user_id=seed.customer_1_id,
            batch=batch_c1,
            start_barrier=barrier,
        )
        fut2 = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name="c2",
            user_id=seed.customer_2_id,
            batch=batch_c2,
            start_barrier=barrier,
        )
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        barrier.abort()
        executor.shutdown(wait=True)

    assert r1.backend_pid != r2.backend_pid
    assert (r1.accepted, r1.duplicates, r1.error_code) == (2, 0, None)
    assert (r2.accepted, r2.duplicates, r2.error_code) == (2, 0, None)

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 4
        by_id = {r.event_id: r for r in rows}
        assert by_id[c1_imp_id].user_id == seed.customer_1_id
        assert by_id[c1_click_id].user_id == seed.customer_1_id
        assert by_id[c2_imp_id].user_id == seed.customer_2_id
        assert by_id[c2_click_id].user_id == seed.customer_2_id
        assert all(r.is_simulated is False for r in rows)
        assert all(r.received_at == FIXED_NOW for r in rows)
        assert verify_db.get(RecommendationImpression, seed.impression_1_id).displayed_at == t1
        assert verify_db.get(RecommendationImpression, seed.impression_2_id).displayed_at == t1


# ---------------------------------------------------------------------------
# Commit 50: Stable Lock-Order Contention, NOWAIT Probe & Event-Order Tests
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MultiImpressionSeed:
    """Two impressions owned by one customer ordered by canonical (request_id, menu_item_id)."""

    customer_id: int
    session_id: UUID
    lower_request_id: UUID
    lower_menu_item_id: int
    lower_impression_id: int
    higher_request_id: UUID
    higher_menu_item_id: int
    higher_impression_id: int


def _seed_multi_impression_scenario(engine: Engine, scenario: str) -> MultiImpressionSeed:
    """Seed two un-displayed impressions for the same customer under same- or cross-request."""
    base = _seed_tracking_baseline(engine)
    with Session(engine) as session:
        if scenario == "same_request":
            imp_b = RecommendationImpression(
                request_id=base.request_1_id,
                menu_item_id=base.item_2_id,
                rank=2,
                displayed_at=None,
            )
            session.add(imp_b)
            session.commit()
            entries = [
                (base.request_1_id, base.item_1_id, base.impression_1_id),
                (base.request_1_id, base.item_2_id, imp_b.id),
            ]
        elif scenario == "cross_request":
            req_b_id = uuid4()
            while req_b_id == base.request_1_id:
                req_b_id = uuid4()
            req_b = RecommendationRequest(
                id=req_b_id,
                user_id=base.customer_1_id,
                session_id=base.session_1_id,
                algorithm_version="content_v1",
                created_at=FIXED_NOW - timedelta(minutes=10),
            )
            session.add(req_b)
            session.flush()
            imp_b = RecommendationImpression(
                request_id=req_b.id,
                menu_item_id=base.item_1_id,
                rank=1,
                displayed_at=None,
            )
            session.add(imp_b)
            session.commit()
            entries = [
                (base.request_1_id, base.item_1_id, base.impression_1_id),
                (req_b.id, base.item_1_id, imp_b.id),
            ]
        else:
            raise ValueError(f"Unsupported scenario: {scenario}")

    entries.sort(key=lambda row: (str(row[0]), row[1]))
    (low_req, low_item, low_imp), (high_req, high_item, high_imp) = entries
    return MultiImpressionSeed(
        customer_id=base.customer_1_id,
        session_id=base.session_1_id,
        lower_request_id=low_req,
        lower_menu_item_id=low_item,
        lower_impression_id=low_imp,
        higher_request_id=high_req,
        higher_menu_item_id=high_item,
        higher_impression_id=high_imp,
    )


def _make_two_impression_batch(
    seed: MultiImpressionSeed,
    *,
    reverse: bool,
    imp_time: datetime,
    click_time: datetime,
) -> tuple[EventBatch, list[UUID]]:
    """Build a 4-event batch (IMPRESSION then CLICK for each impression) in chosen key order."""
    pairs = [
        (seed.lower_request_id, seed.lower_menu_item_id),
        (seed.higher_request_id, seed.higher_menu_item_id),
    ]
    if reverse:
        pairs.reverse()

    events: list[EventInput] = []
    event_ids: list[UUID] = []
    for req_id, item_id in pairs:
        imp_eid = uuid4()
        click_eid = uuid4()
        event_ids.extend([imp_eid, click_eid])
        events.extend(
            [
                EventInput(
                    event_id=imp_eid,
                    session_id=seed.session_id,
                    event_type=EventType.IMPRESSION,
                    request_id=req_id,
                    menu_item_id=item_id,
                    occurred_at=imp_time,
                ),
                EventInput(
                    event_id=click_eid,
                    session_id=seed.session_id,
                    event_type=EventType.CLICK,
                    request_id=req_id,
                    menu_item_id=item_id,
                    occurred_at=click_time,
                ),
            ]
        )
    return EventBatch(events=events), event_ids


@pytest.mark.parametrize("first_order", ["canonical", "reverse"])
def test_concurrent_reverse_order_batches_use_stable_impression_locks(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
    first_order: str,
) -> None:
    """Two reverse-order batches contending on the same impressions succeed without deadlock."""
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_multi_impression_scenario(engine, "same_request")

    first_imp_time = FIXED_NOW - timedelta(seconds=30)
    first_click_time = FIXED_NOW - timedelta(seconds=20)
    second_imp_time = FIXED_NOW - timedelta(seconds=40)
    second_click_time = FIXED_NOW - timedelta(seconds=10)

    first_is_reverse = first_order == "reverse"
    first_batch, first_ids = _make_two_impression_batch(
        seed, reverse=first_is_reverse, imp_time=first_imp_time, click_time=first_click_time
    )
    second_batch, second_ids = _make_two_impression_batch(
        seed, reverse=not first_is_reverse, imp_time=second_imp_time, click_time=second_click_time
    )

    r1, r2 = _run_contended_impression_batches(
        engine,
        first_name="first_holder",
        first_user_id=seed.customer_id,
        first_batch=first_batch,
        second_name="second_contender",
        second_user_id=seed.customer_id,
        second_batch=second_batch,
    )

    assert r1.backend_pid != r2.backend_pid
    assert (r1.accepted, r1.duplicates, r1.error_type, r1.error_code) == (4, 0, None, None)
    assert (r2.accepted, r2.duplicates, r2.error_type, r2.error_code) == (4, 0, None, None)

    expected_ids = set(first_ids) | set(second_ids)
    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 8
        assert {r.event_id for r in rows} == expected_ids
        assert all(r.user_id == seed.customer_id for r in rows)
        assert all(r.session_id == seed.session_id for r in rows)
        assert all(r.received_at == FIXED_NOW for r in rows)
        assert all(r.is_simulated is False for r in rows)

        low_imp = verify_db.get(RecommendationImpression, seed.lower_impression_id)
        high_imp = verify_db.get(RecommendationImpression, seed.higher_impression_id)
        assert low_imp is not None and high_imp is not None
        assert low_imp.displayed_at == first_imp_time
        assert high_imp.displayed_at == first_imp_time
        assert (low_imp.rank, high_imp.rank) == (1, 2)

    # Sequential idempotent replay of both exact batches
    with Session(engine) as replay_db_1:
        rep1 = tracking_service.ingest_events(replay_db_1, seed.customer_id, first_batch)
        assert (rep1.accepted, rep1.duplicates) == (0, 4)
    with Session(engine) as replay_db_2:
        rep2 = tracking_service.ingest_events(replay_db_2, seed.customer_id, second_batch)
        assert (rep2.accepted, rep2.duplicates) == (0, 4)

    with Session(engine) as post_replay_db:
        post_rows = post_replay_db.scalars(select(InteractionEvent)).all()
        assert len(post_rows) == 8
        assert {r.event_id for r in post_rows} == expected_ids
        assert (
            post_replay_db.get(RecommendationImpression, seed.lower_impression_id).displayed_at
            == first_imp_time
        )
        assert (
            post_replay_db.get(RecommendationImpression, seed.higher_impression_id).displayed_at
            == first_imp_time
        )


@pytest.mark.parametrize("scenario", ["same_request", "cross_request"])
def test_reverse_input_locks_lower_key_before_blocked_higher_key(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
) -> None:
    """NOWAIT probe proves reverse-order batch locks lower (request_id, menu_item_id) first."""
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_multi_impression_scenario(engine, scenario)

    high_imp_time = FIXED_NOW - timedelta(seconds=30)
    high_click_time = FIXED_NOW - timedelta(seconds=20)
    low_imp_time = FIXED_NOW - timedelta(seconds=25)
    low_click_time = FIXED_NOW - timedelta(seconds=15)

    e_high_imp, e_high_click, e_low_imp, e_low_click = uuid4(), uuid4(), uuid4(), uuid4()
    reverse_batch = EventBatch(
        events=[
            EventInput(
                event_id=e_high_imp,
                session_id=seed.session_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.higher_request_id,
                menu_item_id=seed.higher_menu_item_id,
                occurred_at=high_imp_time,
            ),
            EventInput(
                event_id=e_high_click,
                session_id=seed.session_id,
                event_type=EventType.CLICK,
                request_id=seed.higher_request_id,
                menu_item_id=seed.higher_menu_item_id,
                occurred_at=high_click_time,
            ),
            EventInput(
                event_id=e_low_imp,
                session_id=seed.session_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.lower_request_id,
                menu_item_id=seed.lower_menu_item_id,
                occurred_at=low_imp_time,
            ),
            EventInput(
                event_id=e_low_click,
                session_id=seed.session_id,
                event_type=EventType.CLICK,
                request_id=seed.lower_request_id,
                menu_item_id=seed.lower_menu_item_id,
                occurred_at=low_click_time,
            ),
        ]
    )

    pids: dict[str, int] = {}
    conns: dict[str, Connection] = {}
    worker_lock_sqls: list[str] = []

    def capture_worker_lock_sql(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get("probe_worker") is conn
            and "from recommendation_impressions" in sql_lower
            and "for update" in sql_lower
        ):
            worker_lock_sqls.append(statement)

    event.listen(engine, "before_cursor_execute", capture_worker_lock_sql)
    executor = ThreadPoolExecutor(max_workers=1)
    blocker_released = False
    blocker_conn = engine.connect()
    try:
        blocker_pid = _configure_worker_connection(blocker_conn)
        # Blocker locks ONLY the higher-key impression row
        locked_id = blocker_conn.execute(
            select(RecommendationImpression.id)
            .where(RecommendationImpression.id == seed.higher_impression_id)
            .with_for_update()
        ).scalar_one()
        assert locked_id == seed.higher_impression_id

        fut = executor.submit(
            _run_ingest_worker,
            engine,
            worker_name="probe_worker",
            user_id=seed.customer_id,
            batch=reverse_batch,
            pid_sink=pids,
            conn_sink=conns,
        )

        # Wait for worker PID then verify PostgreSQL reports blocker_pid blocking worker
        deadline = time_mod.monotonic() + LOCK_POLL_TIMEOUT_SECONDS
        while "probe_worker" not in pids and time_mod.monotonic() < deadline and not fut.done():
            time_mod.sleep(LOCK_POLL_INTERVAL_SECONDS)
        assert "probe_worker" in pids, "Worker did not register backend PID before timeout"
        worker_pid = pids["probe_worker"]
        assert worker_pid != blocker_pid

        blockers = _wait_for_blocking_pid(
            engine,
            blocked_pid=worker_pid,
            expected_blocker_pid=blocker_pid,
            futures=(fut,),
        )
        assert blocker_pid in blockers, (
            f"Expected blocker_pid={blocker_pid} to block worker_pid={worker_pid}; "
            f"observed_blockers={blockers}"
        )

        # Independent Probe attempts FOR UPDATE NOWAIT on ONLY the lower-key impression
        with engine.connect() as probe_conn:
            probe_pid = _configure_worker_connection(probe_conn)
            assert len({blocker_pid, worker_pid, probe_pid}) == 3
            with pytest.raises(OperationalError) as probe_exc:
                probe_conn.execute(
                    select(RecommendationImpression.id)
                    .where(RecommendationImpression.id == seed.lower_impression_id)
                    .with_for_update(nowait=True)
                ).all()
            assert getattr(probe_exc.value.orig, "pgcode", None) == "55P03"
            probe_conn.rollback()

        # Release Blocker so Worker finishes cleanly
        blocker_conn.rollback()
        blocker_released = True
        outcome = fut.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        if not blocker_released:
            blocker_conn.rollback()
        blocker_conn.close()
        executor.shutdown(wait=True)
        event.remove(engine, "before_cursor_execute", capture_worker_lock_sql)

    assert (outcome.accepted, outcome.duplicates, outcome.error_type, outcome.error_code) == (
        4,
        0,
        None,
        None,
    )
    assert len(worker_lock_sqls) == 1
    lock_sql = worker_lock_sqls[0].lower()
    assert "for update of recommendation_impressions" in lock_sql
    assert "order by" in lock_sql
    order_clause = lock_sql.split("order by", 1)[1]
    assert order_clause.index("request_id") < order_clause.index("menu_item_id")

    with Session(engine) as verify_db:
        rows = verify_db.scalars(select(InteractionEvent)).all()
        assert len(rows) == 4
        assert {r.event_id for r in rows} == {e_high_imp, e_high_click, e_low_imp, e_low_click}
        assert (
            verify_db.get(RecommendationImpression, seed.higher_impression_id).displayed_at
            == high_imp_time
        )
        assert (
            verify_db.get(RecommendationImpression, seed.lower_impression_id).displayed_at
            == low_imp_time
        )


def test_reverse_order_batch_preserves_event_processing_order_and_atomicity(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stable lock order must not reorder event checks; CLICK before IMPRESSION rolls back."""
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_multi_impression_scenario(engine, "same_request")

    bad_batch = EventBatch(
        events=[
            # Valid preceding IMPRESSION on higher-key impression
            EventInput(
                event_id=uuid4(),
                session_id=seed.session_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.higher_request_id,
                menu_item_id=seed.higher_menu_item_id,
                occurred_at=FIXED_NOW - timedelta(seconds=30),
            ),
            # Invalid CLICK on un-displayed lower-key impression BEFORE its IMPRESSION
            EventInput(
                event_id=uuid4(),
                session_id=seed.session_id,
                event_type=EventType.CLICK,
                request_id=seed.lower_request_id,
                menu_item_id=seed.lower_menu_item_id,
                occurred_at=FIXED_NOW - timedelta(seconds=20),
            ),
            EventInput(
                event_id=uuid4(),
                session_id=seed.session_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.lower_request_id,
                menu_item_id=seed.lower_menu_item_id,
                occurred_at=FIXED_NOW - timedelta(seconds=25),
            ),
        ]
    )

    with Session(engine) as db:
        with pytest.raises(ConflictError) as exc_info:
            tracking_service.ingest_events(db, seed.customer_id, bad_batch)
        assert exc_info.value.code == "IMPRESSION_NOT_DISPLAYED"

    with Session(engine) as verify_db:
        assert verify_db.scalars(select(InteractionEvent)).all() == []
        assert (
            verify_db.get(RecommendationImpression, seed.higher_impression_id).displayed_at is None
        )
        assert (
            verify_db.get(RecommendationImpression, seed.lower_impression_id).displayed_at is None
        )


def test_postgresql_simulated_provenance_or_semantics_replay_and_concurrent_23505(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify User OR Request provenance, replay preservation, and concurrent 23505 on PG 16."""
    _pin_clock(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_tracking_baseline(engine)

    # Add a simulated RecommendationRequest for real customer_1 in the same session
    sim_req_id = uuid4()
    with Session(engine) as setup_db:
        setup_db.get(User, seed.customer_1_id).is_simulated = False
        setup_db.get(RecommendationRequest, seed.request_1_id).is_simulated = False
        setup_db.add(
            RecommendationRequest(
                id=sim_req_id,
                user_id=seed.customer_1_id,
                session_id=seed.session_1_id,
                algorithm_version="content_v1",
                created_at=FIXED_NOW - timedelta(minutes=10),
                is_simulated=True,
            )
        )
        setup_db.flush()
        setup_db.add(
            RecommendationImpression(
                request_id=sim_req_id,
                menu_item_id=seed.item_1_id,
                rank=1,
                displayed_at=None,
                is_simulated=True,
            )
        )
        setup_db.commit()

    t_imp = FIXED_NOW - timedelta(seconds=30)
    t_click = FIXED_NOW - timedelta(seconds=15)
    e_start, e_real_imp, e_real_click, e_sim_imp, e_sim_click = (
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
    )
    mixed_batch = EventBatch(
        events=[
            EventInput(
                event_id=e_start,
                session_id=seed.session_1_id,
                event_type=EventType.SESSION_START,
                occurred_at=t_imp,
            ),
            EventInput(
                event_id=e_real_imp,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_imp,
            ),
            EventInput(
                event_id=e_real_click,
                session_id=seed.session_1_id,
                event_type=EventType.CLICK,
                request_id=seed.request_1_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_click,
            ),
            EventInput(
                event_id=e_sim_imp,
                session_id=seed.session_1_id,
                event_type=EventType.IMPRESSION,
                request_id=sim_req_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_imp,
            ),
            EventInput(
                event_id=e_sim_click,
                session_id=seed.session_1_id,
                event_type=EventType.CLICK,
                request_id=sim_req_id,
                menu_item_id=seed.item_1_id,
                occurred_at=t_click,
            ),
        ]
    )

    with Session(engine) as db:
        res = tracking_service.ingest_events(db, seed.customer_1_id, mixed_batch)
        assert (res.accepted, res.duplicates) == (5, 0)

    # Flip User.is_simulated to True -> replay must keep original flags; new event gets True
    with Session(engine) as flip_db:
        flip_db.get(User, seed.customer_1_id).is_simulated = True
        flip_db.commit()

    with Session(engine) as replay_db:
        rep = tracking_service.ingest_events(replay_db, seed.customer_1_id, mixed_batch)
        assert (rep.accepted, rep.duplicates) == (0, 5)

    e_end = uuid4()
    with Session(engine) as new_db:
        new_res = tracking_service.ingest_events(
            new_db,
            seed.customer_1_id,
            EventBatch(
                events=[
                    EventInput(
                        event_id=e_end,
                        session_id=seed.session_1_id,
                        event_type=EventType.SESSION_END,
                        occurred_at=t_click,
                    )
                ]
            ),
        )
        assert (new_res.accepted, new_res.duplicates) == (1, 0)

    # Concurrent duplicate batch for simulated user -> 23505 recovery with is_simulated=True
    e_race_1, e_race_2 = uuid4(), uuid4()
    race_batch = EventBatch(
        events=[
            EventInput(
                event_id=e_race_1,
                session_id=seed.session_1_id,
                event_type=EventType.ADD_TO_CART,
                menu_item_id=seed.item_1_id,
                occurred_at=t_click,
            ),
            EventInput(
                event_id=e_race_2,
                session_id=seed.session_1_id,
                event_type=EventType.ADD_TO_CART,
                menu_item_id=seed.item_2_id,
                occurred_at=t_click,
            ),
        ]
    )
    r1, r2, pg_errors = _run_duplicate_insert_race(
        engine,
        user_1_id=seed.customer_1_id,
        batch_1=race_batch,
        user_2_id=seed.customer_1_id,
        batch_2=race_batch,
    )
    assert sorted([(r1.accepted, r1.duplicates), (r2.accepted, r2.duplicates)]) == [(0, 2), (2, 0)]
    assert any(code == "23505" for code, _constraint in pg_errors)

    with Session(engine) as verify_db:
        by_id = {r.event_id: r for r in verify_db.scalars(select(InteractionEvent)).all()}
        assert len(by_id) == 8
        assert by_id[e_start].is_simulated is False
        assert by_id[e_real_imp].is_simulated is False
        assert by_id[e_real_click].is_simulated is False
        assert by_id[e_sim_imp].is_simulated is True
        assert by_id[e_sim_click].is_simulated is True
        assert by_id[e_end].is_simulated is True
        assert by_id[e_race_1].is_simulated is True
        assert by_id[e_race_2].is_simulated is True
