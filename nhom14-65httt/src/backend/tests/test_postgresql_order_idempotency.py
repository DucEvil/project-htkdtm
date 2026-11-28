"""Opt-in integration tests for Order Idempotency and concurrency on PostgreSQL 16."""

from __future__ import annotations

import threading
import time as time_mod
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import ConflictError
from app.menu.models import CanonicalDish, MenuItem
from app.orders import service as order_service
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.orders.schemas import OrderCreate, OrderLineInput
from app.restaurants import service as restaurant_service
from app.restaurants.models import Restaurant, RestaurantStatus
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
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL order concurrency tests.",
    ),
]

FIXED_NOW = datetime(2026, 11, 29, 5, 0, tzinfo=UTC)  # 12:00 Asia/Ho_Chi_Minh

# Coordinated timeout hierarchy:
# LOCK_POLL_TIMEOUT_SECONDS (5s) < WORKER_LOCK_TIMEOUT_MS (10s)
# < WORKER_STATEMENT_TIMEOUT_MS (12s) == SYNC_TIMEOUT_SECONDS (12s)
# < FUTURE_TIMEOUT_SECONDS (20s)
LOCK_POLL_TIMEOUT_SECONDS = 5.0
LOCK_POLL_INTERVAL_SECONDS = 0.05
WORKER_LOCK_TIMEOUT_MS = 10_000
WORKER_STATEMENT_TIMEOUT_MS = 12_000
SYNC_TIMEOUT_SECONDS = 12.0
FUTURE_TIMEOUT_SECONDS = 20.0

ITEM_A_PRICE = 55_000
ITEM_B_PRICE = 65_000


@dataclass(frozen=True)
class OrderTestSeed:
    """Primitive IDs for committed baseline data (safe to pass across worker threads)."""

    customer_1_id: int
    customer_2_id: int
    restaurant_id: int
    item_a_id: int
    item_b_id: int


@dataclass(frozen=True)
class WorkerOutcome:
    """Immutable primitive result returned by a concurrent worker."""

    worker_name: str
    user_id: int
    backend_pid: int
    order_id: int | None
    created: bool | None
    conflict_code: str | None
    payload_total: int
    payload_address: str


def _pin_clocks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fix wall-clock source only (does not mock business validation or is_open())."""
    monkeypatch.setattr(order_service, "utcnow", lambda: FIXED_NOW)
    monkeypatch.setattr(restaurant_service, "utcnow", lambda: FIXED_NOW)


def _seed_order_baseline(engine: Engine) -> OrderTestSeed:
    """Commit minimal valid customers, approved open restaurant, and two available items."""
    with Session(engine) as session:
        c1 = User(
            email="order-c1@example.vn",
            full_name="Khách Hàng 1",
            hashed_password="test-password-hash-1",
            role=UserRole.CUSTOMER,
        )
        c2 = User(
            email="order-c2@example.vn",
            full_name="Khách Hàng 2",
            hashed_password="test-password-hash-2",
            role=UserRole.CUSTOMER,
        )
        restaurant = Restaurant(
            name="Quán Vị Việt Đồng Thời",
            address="Số 15 Trần Hưng Đạo, Hà Nội",
            latitude=21.0245,
            longitude=105.8512,
            delivery_radius_km=10.0,
            opens_at=time(8, 0),
            closes_at=time(22, 0),
            accepting_orders=True,
            status=RestaurantStatus.APPROVED,
        )
        dish_a = CanonicalDish(name="Phở Bò Tái", region="Bắc", method="nước")
        dish_b = CanonicalDish(name="Bún Chả Hà Nội", region="Bắc", method="nướng")
        session.add_all([c1, c2, restaurant, dish_a, dish_b])
        session.flush()

        item_a = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish_a.id,
            name="Phở Bò Tái Đặc Biệt",
            price=ITEM_A_PRICE,
            is_available=True,
        )
        item_b = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish_b.id,
            name="Bún Chả Quạt",
            price=ITEM_B_PRICE,
            is_available=True,
        )
        session.add_all([item_a, item_b])
        session.commit()

        return OrderTestSeed(
            customer_1_id=c1.id,
            customer_2_id=c2.id,
            restaurant_id=restaurant.id,
            item_a_id=item_a.id,
            item_b_id=item_b.id,
        )


def _build_payload(
    seed: OrderTestSeed,
    *,
    session_id: UUID,
    idempotency_key: UUID,
    items: list[tuple[int, int, int]],
    delivery_address: str = "Số 25 Lý Thường Kiệt, Hoàn Kiếm, Hà Nội",
) -> OrderCreate:
    return OrderCreate(
        restaurant_id=seed.restaurant_id,
        items=[
            OrderLineInput(menu_item_id=mid, quantity=qty, expected_price=price)
            for mid, qty, price in items
        ],
        delivery_address=delivery_address,
        latitude=21.0260,
        longitude=105.8520,
        session_id=session_id,
        idempotency_key=idempotency_key,
    )


def _configure_worker_connection(conn: Connection) -> int:
    """Apply bounded per-connection timeouts and return its persistent PostgreSQL backend PID.

    Binding `Session(bind=conn)` on an explicit `engine.connect()` connection guarantees
    `NullPool` keeps the exact same physical PostgreSQL backend (PID + session timeouts)
    alive across `conn.commit()`, `create_order()`, and rollback/replay paths.
    """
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
    futures: tuple[Future[WorkerOutcome], ...] = (),
    timeout: float = LOCK_POLL_TIMEOUT_SECONDS,
) -> list[int]:
    """Poll read-only `pg_blocking_pids()` until lock contention is observed or a worker exits."""
    deadline = time_mod.monotonic() + timeout
    last_blockers: list[int] = []
    with engine.connect() as observer:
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
    fut1: Future[WorkerOutcome],
    fut2: Future[WorkerOutcome],
    blockers: list[int],
) -> str:
    """Gather safe read-only pg_stat_activity diagnostics for the two test worker PIDs only."""
    activity_rows: list[dict[str, Any]] = []
    target_pids = [p for p in (w1_pid, w2_pid) if p is not None]
    if target_pids:
        with engine.connect() as observer:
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

    def _fut_state(fut: Future[WorkerOutcome]) -> str:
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


def _run_create_order_worker(
    engine: Engine,
    *,
    worker_name: str,
    user_id: int,
    payload: OrderCreate,
    pid_sink: dict[str, int] | None = None,
    conn_sink: dict[str, Connection] | None = None,
    pid_ready: threading.Event | None = None,
    start_barrier: threading.Barrier | None = None,
) -> WorkerOutcome:
    """Execute production `create_order` in an isolated thread-local Connection + Session."""
    payload_total = sum(line.quantity * line.expected_price for line in payload.items)
    with engine.connect() as conn:
        backend_pid = _configure_worker_connection(conn)
        if pid_sink is not None:
            pid_sink[worker_name] = backend_pid
        if conn_sink is not None:
            conn_sink[worker_name] = conn
        if pid_ready is not None:
            pid_ready.set()
        if start_barrier is not None:
            start_barrier.wait(timeout=SYNC_TIMEOUT_SECONDS)

        with Session(bind=conn) as session:
            try:
                order, created = order_service.create_order(session, user_id, payload)
                return WorkerOutcome(
                    worker_name=worker_name,
                    user_id=user_id,
                    backend_pid=backend_pid,
                    order_id=order.id,
                    created=created,
                    conflict_code=None,
                    payload_total=payload_total,
                    payload_address=payload.delivery_address,
                )
            except ConflictError as exc:
                return WorkerOutcome(
                    worker_name=worker_name,
                    user_id=user_id,
                    backend_pid=backend_pid,
                    order_id=None,
                    created=None,
                    conflict_code=exc.code,
                    payload_total=payload_total,
                    payload_address=payload.delivery_address,
                )


# ---------------------------------------------------------------------------
# 10.1 Same customer, same key, same payload (with proven User row-lock wait)
# ---------------------------------------------------------------------------


def test_same_customer_same_key_same_payload_creates_once_and_replays(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clocks(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_order_baseline(engine)

    shared_session = uuid4()
    shared_key = uuid4()
    items = [(seed.item_a_id, 2, ITEM_A_PRICE), (seed.item_b_id, 1, ITEM_B_PRICE)]
    expected_total = 2 * ITEM_A_PRICE + ITEM_B_PRICE

    w1_locked_user = threading.Event()
    release_w1 = threading.Event()
    w2_entering_user_lock = threading.Event()
    pids: dict[str, int] = {}
    conns: dict[str, Connection] = {}

    def signal_w2_entering_user_lock(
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

    def pause_w1_after_user_lock(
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

    event.listen(engine, "before_cursor_execute", signal_w2_entering_user_lock)
    event.listen(engine, "after_cursor_execute", pause_w1_after_user_lock)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="w1",
            user_id=seed.customer_1_id,
            payload=_build_payload(
                seed, session_id=shared_session, idempotency_key=shared_key, items=items
            ),
            pid_sink=pids,
            conn_sink=conns,
        )
        assert w1_locked_user.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            "Worker 1 did not acquire User FOR UPDATE lock in time"
        )

        fut2 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="w2",
            user_id=seed.customer_1_id,
            payload=_build_payload(
                seed, session_id=shared_session, idempotency_key=shared_key, items=items
            ),
            pid_sink=pids,
            conn_sink=conns,
        )
        assert w2_entering_user_lock.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            "Worker 2 did not reach User FOR UPDATE lock statement in time"
        )

        # Prove real PostgreSQL row-lock contention: w1's persistent PID blocks w2's persistent PID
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
        event.remove(engine, "before_cursor_execute", signal_w2_entering_user_lock)
        event.remove(engine, "after_cursor_execute", pause_w1_after_user_lock)
        executor.shutdown(wait=True)

    assert r1.backend_pid != r2.backend_pid
    assert r1.conflict_code is None and r2.conflict_code is None
    assert sorted([bool(r1.created), bool(r2.created)]) == [False, True]
    assert r1.order_id is not None and r1.order_id == r2.order_id

    # Verify persisted state via a brand-new Session
    with Session(engine) as verify_db:
        orders = verify_db.scalars(select(Order)).all()
        assert len(orders) == 1
        persisted = orders[0]
        assert persisted.id == r1.order_id
        assert persisted.user_id == seed.customer_1_id
        assert persisted.idempotency_key == shared_key
        assert persisted.status == OrderStatus.PENDING
        assert persisted.total == expected_total

        order_items = verify_db.scalars(select(OrderItem).order_by(OrderItem.menu_item_id)).all()
        assert len(order_items) == 2
        assert [(oi.menu_item_id, oi.quantity, oi.snapshot_price) for oi in order_items] == [
            (seed.item_a_id, 2, ITEM_A_PRICE),
            (seed.item_b_id, 1, ITEM_B_PRICE),
        ]

        histories = verify_db.scalars(select(OrderStatusHistory)).all()
        assert len(histories) == 1
        assert histories[0].status == OrderStatus.PENDING
        assert histories[0].actor_id == seed.customer_1_id


# ---------------------------------------------------------------------------
# 10.2 Same customer, same key, different payload -> 1 create + 1 conflict
# ---------------------------------------------------------------------------


def test_same_customer_same_key_different_payload_conflicts(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clocks(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_order_baseline(engine)

    shared_session = uuid4()
    shared_key = uuid4()
    payload_a = _build_payload(
        seed,
        session_id=shared_session,
        idempotency_key=shared_key,
        items=[(seed.item_a_id, 1, ITEM_A_PRICE)],
        delivery_address="Số 10 Phố Huế, Hai Bà Trưng, Hà Nội",
    )
    payload_b = _build_payload(
        seed,
        session_id=shared_session,
        idempotency_key=shared_key,
        items=[(seed.item_a_id, 3, ITEM_A_PRICE)],
        delivery_address="Số 99 Bà Triệu, Hai Bà Trưng, Hà Nội",
    )

    barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="w1",
            user_id=seed.customer_1_id,
            payload=payload_a,
            start_barrier=barrier,
        )
        fut2 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="w2",
            user_id=seed.customer_1_id,
            payload=payload_b,
            start_barrier=barrier,
        )
        outcomes = [
            fut1.result(timeout=FUTURE_TIMEOUT_SECONDS),
            fut2.result(timeout=FUTURE_TIMEOUT_SECONDS),
        ]
    finally:
        barrier.abort()
        executor.shutdown(wait=True)

    assert outcomes[0].backend_pid != outcomes[1].backend_pid
    winners = [o for o in outcomes if o.created is True]
    conflicts = [o for o in outcomes if o.conflict_code == "IDEMPOTENCY_CONFLICT"]
    assert len(winners) == 1
    assert len(conflicts) == 1
    winner = winners[0]

    with Session(engine) as verify_db:
        orders = verify_db.scalars(select(Order)).all()
        assert len(orders) == 1
        persisted = orders[0]
        assert persisted.id == winner.order_id
        assert persisted.user_id == seed.customer_1_id
        assert persisted.idempotency_key == shared_key
        assert persisted.total == winner.payload_total
        assert persisted.delivery_address == winner.payload_address
        assert persisted.status == OrderStatus.PENDING
        assert len(verify_db.scalars(select(OrderItem)).all()) == 1
        assert len(verify_db.scalars(select(OrderStatusHistory)).all()) == 1


# ---------------------------------------------------------------------------
# 10.3 Different customers, same key -> proves IntegrityError recovery path
# ---------------------------------------------------------------------------


def test_different_customers_same_key_triggers_unique_violation_and_conflicts(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clocks(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_order_baseline(engine)

    shared_key = uuid4()
    payload_c1 = _build_payload(
        seed,
        session_id=uuid4(),
        idempotency_key=shared_key,
        items=[(seed.item_a_id, 1, ITEM_A_PRICE)],
    )
    payload_c2 = _build_payload(
        seed,
        session_id=uuid4(),
        idempotency_key=shared_key,
        items=[(seed.item_b_id, 1, ITEM_B_PRICE)],
    )

    # Synchronize BOTH workers right after their initial `_replay()` SELECT returns None,
    # guaranteeing both proceed to INSERT and the second hits PostgreSQL 23505 recovery.
    after_replay_barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)
    passed_replay_threads: set[int] = set()
    passed_lock = threading.Lock()
    unique_violation_constraints: list[str] = []

    def sync_after_initial_replay(
        _conn: Any, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if "from orders" in sql_lower and "idempotency_key" in sql_lower:
            tid = threading.get_ident()
            with passed_lock:
                if tid in passed_replay_threads:
                    return
                passed_replay_threads.add(tid)
            after_replay_barrier.wait(timeout=SYNC_TIMEOUT_SECONDS)

    def record_unique_violation(exception_context: Any) -> None:
        orig = exception_context.original_exception
        if getattr(orig, "pgcode", None) == "23505":
            diag = getattr(orig, "diag", None)
            constraint = getattr(diag, "constraint_name", None)
            if constraint:
                unique_violation_constraints.append(str(constraint))

    event.listen(engine, "after_cursor_execute", sync_after_initial_replay)
    event.listen(engine, "handle_error", record_unique_violation)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="c1",
            user_id=seed.customer_1_id,
            payload=payload_c1,
        )
        fut2 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="c2",
            user_id=seed.customer_2_id,
            payload=payload_c2,
        )
        outcomes = [
            fut1.result(timeout=FUTURE_TIMEOUT_SECONDS),
            fut2.result(timeout=FUTURE_TIMEOUT_SECONDS),
        ]
    finally:
        after_replay_barrier.abort()
        event.remove(engine, "after_cursor_execute", sync_after_initial_replay)
        event.remove(engine, "handle_error", record_unique_violation)
        executor.shutdown(wait=True)

    assert outcomes[0].backend_pid != outcomes[1].backend_pid
    # Prove the real PostgreSQL UNIQUE constraint & IntegrityError recovery path executed
    assert unique_violation_constraints == ["uq_orders_idempotency_key"]

    winners = [o for o in outcomes if o.created is True]
    conflicts = [o for o in outcomes if o.conflict_code == "IDEMPOTENCY_CONFLICT"]
    assert len(winners) == 1
    assert len(conflicts) == 1
    winner = winners[0]
    loser = conflicts[0]
    assert loser.order_id is None

    with Session(engine) as verify_db:
        orders = verify_db.scalars(select(Order)).all()
        assert len(orders) == 1
        persisted = orders[0]
        assert persisted.id == winner.order_id
        assert persisted.user_id == winner.user_id
        assert persisted.idempotency_key == shared_key
        assert persisted.total == winner.payload_total
        assert len(verify_db.scalars(select(OrderItem)).all()) == 1
        histories = verify_db.scalars(select(OrderStatusHistory)).all()
        assert len(histories) == 1
        assert histories[0].actor_id == winner.user_id


# ---------------------------------------------------------------------------
# 10.4 Different customers, different keys, same menu items (reversed order)
# ---------------------------------------------------------------------------


def test_different_customers_different_keys_reversed_items_both_succeed(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clocks(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_order_baseline(engine)

    key_1 = uuid4()
    key_2 = uuid4()
    payload_1 = _build_payload(
        seed,
        session_id=uuid4(),
        idempotency_key=key_1,
        items=[(seed.item_a_id, 1, ITEM_A_PRICE), (seed.item_b_id, 2, ITEM_B_PRICE)],
    )
    payload_2 = _build_payload(
        seed,
        session_id=uuid4(),
        idempotency_key=key_2,
        items=[(seed.item_b_id, 1, ITEM_B_PRICE), (seed.item_a_id, 3, ITEM_A_PRICE)],
    )

    barrier = threading.Barrier(2, timeout=SYNC_TIMEOUT_SECONDS)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="c1",
            user_id=seed.customer_1_id,
            payload=payload_1,
            start_barrier=barrier,
        )
        fut2 = executor.submit(
            _run_create_order_worker,
            engine,
            worker_name="c2",
            user_id=seed.customer_2_id,
            payload=payload_2,
            start_barrier=barrier,
        )
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        barrier.abort()
        executor.shutdown(wait=True)

    assert r1.backend_pid != r2.backend_pid
    assert r1.created is True and r2.created is True
    assert r1.conflict_code is None and r2.conflict_code is None
    assert r1.order_id is not None and r2.order_id is not None
    assert r1.order_id != r2.order_id

    with Session(engine) as verify_db:
        orders = verify_db.scalars(select(Order).order_by(Order.id)).all()
        assert len(orders) == 2
        by_key = {o.idempotency_key: o for o in orders}
        assert set(by_key) == {key_1, key_2}
        assert by_key[key_1].user_id == seed.customer_1_id
        assert by_key[key_1].total == ITEM_A_PRICE + 2 * ITEM_B_PRICE
        assert by_key[key_2].user_id == seed.customer_2_id
        assert by_key[key_2].total == ITEM_B_PRICE + 3 * ITEM_A_PRICE

        assert len(verify_db.scalars(select(OrderItem)).all()) == 4
        histories = verify_db.scalars(select(OrderStatusHistory)).all()
        assert len(histories) == 2
        assert {h.order_id for h in histories} == {r1.order_id, r2.order_id}
        assert all(h.status == OrderStatus.PENDING for h in histories)


# ---------------------------------------------------------------------------
# 10.5 Order creation transaction atomicity (real PostgreSQL FK failure on history)
# ---------------------------------------------------------------------------


def test_order_creation_rolls_back_atomically_when_history_insert_fails(
    postgres_migrated_db: PostgresTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _pin_clocks(monkeypatch)
    engine = postgres_migrated_db.engine
    seed = _seed_order_baseline(engine)

    order_key = uuid4()
    session_uuid = uuid4()
    payload = _build_payload(
        seed,
        session_id=session_uuid,
        idempotency_key=order_key,
        items=[(seed.item_a_id, 1, ITEM_A_PRICE), (seed.item_b_id, 1, ITEM_B_PRICE)],
    )

    flushed_tables: list[str] = []
    injected_fault = False

    def corrupt_history_actor_fk(
        _conn: Any,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal injected_fault
        sql_lower = statement.lower()
        if sql_lower.startswith("insert into orders "):
            flushed_tables.append("orders")
        elif sql_lower.startswith("insert into order_items "):
            flushed_tables.append("order_items")
        elif (
            sql_lower.startswith("insert into order_status_history ")
            and not executemany
            and not injected_fault
            and isinstance(parameters, dict)
            and "actor_id" in parameters
        ):
            injected_fault = True
            mutated = dict(parameters)
            mutated["actor_id"] = 999_999  # Nonexistent user -> real PG 23503 FK violation
            return statement, mutated
        return statement, parameters

    event.listen(engine, "before_cursor_execute", corrupt_history_actor_fk, retval=True)
    try:
        with engine.connect() as conn:
            _configure_worker_connection(conn)
            with Session(bind=conn) as session:
                with pytest.raises(IntegrityError) as exc_info:
                    order_service.create_order(session, seed.customer_1_id, payload)
                assert getattr(exc_info.value.orig, "pgcode", None) == "23503"
                # Session must recover cleanly after create_order rolls back
                assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "before_cursor_execute", corrupt_history_actor_fk)

    # Confirm Order and OrderItem were actually flushed before history insert failed
    assert "orders" in flushed_tables
    assert "order_items" in flushed_tables
    assert injected_fault is True

    # Verify atomic rollback left zero partial records while preserving baseline data
    with Session(engine) as verify_db:
        assert verify_db.scalars(select(Order)).all() == []
        assert verify_db.scalars(select(OrderItem)).all() == []
        assert verify_db.scalars(select(OrderStatusHistory)).all() == []
        assert len(verify_db.scalars(select(User)).all()) == 2
        assert len(verify_db.scalars(select(MenuItem)).all()) == 2

    # After removing fault injection, retrying with the same idempotency_key succeeds cleanly
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            order, created = order_service.create_order(retry_session, seed.customer_1_id, payload)
            assert created is True
            assert order.idempotency_key == order_key
            assert order.total == ITEM_A_PRICE + ITEM_B_PRICE

    with Session(engine) as final_db:
        assert len(final_db.scalars(select(Order)).all()) == 1
        assert len(final_db.scalars(select(OrderItem)).all()) == 2
        assert len(final_db.scalars(select(OrderStatusHistory)).all()) == 1
