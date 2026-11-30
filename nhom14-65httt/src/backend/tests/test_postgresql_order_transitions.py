"""Opt-in integration tests for Order State Transition concurrency on PostgreSQL 16."""

from __future__ import annotations

import threading
import time as time_mod
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, time
from hashlib import sha256
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import AppError, InvalidStateTransitionError
from app.menu.models import CanonicalDish, MenuItem
from app.orders import service as order_service
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.restaurants.models import Restaurant, RestaurantMembership, RestaurantStatus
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
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL order transition concurrency tests.",
    ),
]

# Coordinated timeout hierarchy (reusing the proven Commit 30 hierarchy):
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

ITEM_PRICE = 55_000
ITEM_QUANTITY = 2
ORDER_TOTAL = ITEM_PRICE * ITEM_QUANTITY


@dataclass(frozen=True)
class TransitionSeed:
    """Primitive IDs for committed PENDING order baseline (safe across threads)."""

    customer_id: int
    vendor_1_id: int
    vendor_2_id: int
    restaurant_id: int
    menu_item_id: int
    order_id: int


@dataclass(frozen=True)
class TransitionRequest:
    """Immutable instruction for a single transition worker."""

    worker_name: str
    actor_id: int
    target: OrderStatus
    reason: str | None = None


@dataclass(frozen=True)
class TransitionOutcome:
    """Immutable primitive result returned by a concurrent transition worker."""

    worker_name: str
    actor_id: int
    target: OrderStatus
    backend_pid: int
    resulting_status: OrderStatus | None
    error_type: str | None
    error_code: str | None


def _seed_pending_order(engine: Engine) -> TransitionSeed:
    """Commit 1 customer, 2 vendors (same restaurant), 1 menu item, and 1 PENDING order."""
    with Session(engine) as session:
        customer = User(
            email="trans-customer@example.vn",
            full_name="Khách Chuyển Trạng Thái",
            hashed_password="test-password-hash-c",
            role=UserRole.CUSTOMER,
        )
        vendor_1 = User(
            email="trans-vendor1@example.vn",
            full_name="Chủ Quán Một",
            hashed_password="test-password-hash-v1",
            role=UserRole.VENDOR,
        )
        vendor_2 = User(
            email="trans-vendor2@example.vn",
            full_name="Chủ Quán Hai",
            hashed_password="test-password-hash-v2",
            role=UserRole.VENDOR,
        )
        restaurant = Restaurant(
            name="Quán Trạng Thái",
            address="Số 8 Tràng Tiền, Hà Nội",
            latitude=21.0245,
            longitude=105.8542,
            delivery_radius_km=10.0,
            opens_at=time(8, 0),
            closes_at=time(22, 0),
            accepting_orders=True,
            status=RestaurantStatus.APPROVED,
        )
        dish = CanonicalDish(name="Phở Gà Ta", region="Bắc", method="nước")
        session.add_all([customer, vendor_1, vendor_2, restaurant, dish])
        session.flush()

        menu_item = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish.id,
            name="Phở Gà Đùi",
            price=ITEM_PRICE,
            is_available=True,
        )
        session.add_all(
            [
                menu_item,
                RestaurantMembership(user_id=vendor_1.id, restaurant_id=restaurant.id),
                RestaurantMembership(user_id=vendor_2.id, restaurant_id=restaurant.id),
            ]
        )
        session.flush()

        order = Order(
            user_id=customer.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PENDING,
            total=ORDER_TOTAL,
            delivery_address="Số 20 Phan Chu Trinh, Hoàn Kiếm, Hà Nội",
            latitude=21.0240,
            longitude=105.8560,
            session_id=uuid4(),
            idempotency_key=uuid4(),
            payload_hash=sha256(b"transition-seed-payload").hexdigest(),
            created_at=datetime.now(UTC),
            items=[
                OrderItem(
                    menu_item_id=menu_item.id,
                    quantity=ITEM_QUANTITY,
                    snapshot_price=ITEM_PRICE,
                    snapshot_name="Phở Gà Đùi",
                )
            ],
        )
        session.add(order)
        session.flush()
        session.add(
            OrderStatusHistory(
                order_id=order.id,
                status=OrderStatus.PENDING,
                actor_id=customer.id,
            )
        )
        session.commit()

        return TransitionSeed(
            customer_id=customer.id,
            vendor_1_id=vendor_1.id,
            vendor_2_id=vendor_2.id,
            restaurant_id=restaurant.id,
            menu_item_id=menu_item.id,
            order_id=order.id,
        )


def _configure_worker_connection(conn: Connection) -> int:
    """Apply per-connection timeouts and return persistent PostgreSQL backend PID.

    Binding `Session(bind=conn)` on an explicit `engine.connect()` connection keeps the
    same physical PostgreSQL backend alive under `NullPool` across `conn.commit()` and
    production `transition_order()` calls.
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
    futures: tuple[Future[TransitionOutcome], ...] = (),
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
    fut1: Future[TransitionOutcome],
    fut2: Future[TransitionOutcome],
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

    def _fut_state(fut: Future[TransitionOutcome]) -> str:
        if not fut.done():
            return "running"
        exc = fut.exception()
        return f"failed({type(exc).__name__}: {exc})" if exc is not None else "completed"

    return (
        f"w1_pid={w1_pid}, w2_pid={w2_pid}, "
        f"w1_locked_order={w1_locked}, w2_entering_order_lock={w2_entering_lock}, "
        f"fut1={_fut_state(fut1)}, fut2={_fut_state(fut2)}, "
        f"observed_blockers={blockers}, pg_stat_activity={activity_rows}"
    )


def _run_transition_worker(
    engine: Engine,
    *,
    order_id: int,
    req: TransitionRequest,
    pid_sink: dict[str, int],
    conn_sink: dict[str, Connection],
) -> TransitionOutcome:
    """Execute production `transition_order` on a dedicated Connection + Session."""
    with engine.connect() as conn:
        backend_pid = _configure_worker_connection(conn)
        pid_sink[req.worker_name] = backend_pid
        conn_sink[req.worker_name] = conn

        with Session(bind=conn) as session:
            try:
                updated = order_service.transition_order(
                    session,
                    order_id,
                    req.actor_id,
                    req.target,
                    reason=req.reason,
                )
                return TransitionOutcome(
                    worker_name=req.worker_name,
                    actor_id=req.actor_id,
                    target=req.target,
                    backend_pid=backend_pid,
                    resulting_status=updated.status,
                    error_type=None,
                    error_code=None,
                )
            except AppError as exc:
                return TransitionOutcome(
                    worker_name=req.worker_name,
                    actor_id=req.actor_id,
                    target=req.target,
                    backend_pid=backend_pid,
                    resulting_status=None,
                    error_type=type(exc).__name__,
                    error_code=exc.code,
                )


def _run_contended_transitions(
    engine: Engine,
    *,
    order_id: int,
    first: TransitionRequest,
    second: TransitionRequest,
) -> tuple[TransitionOutcome, TransitionOutcome]:
    """Run two `transition_order` calls with proven PostgreSQL `orders` row-lock contention."""
    w1_locked_order = threading.Event()
    release_w1 = threading.Event()
    w2_entering_order_lock = threading.Event()
    pids: dict[str, int] = {}
    conns: dict[str, Connection] = {}

    def signal_w2_entering_order_lock(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get(second.worker_name) is conn
            and "from orders" in sql_lower
            and "for update" in sql_lower
            and not w2_entering_order_lock.is_set()
        ):
            w2_entering_order_lock.set()

    def pause_w1_after_order_lock(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get(first.worker_name) is conn
            and "from orders" in sql_lower
            and "for update" in sql_lower
            and not w1_locked_order.is_set()
        ):
            w1_locked_order.set()
            assert release_w1.wait(timeout=SYNC_TIMEOUT_SECONDS), "Timed out releasing worker 1"

    event.listen(engine, "before_cursor_execute", signal_w2_entering_order_lock)
    event.listen(engine, "after_cursor_execute", pause_w1_after_order_lock)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(
            _run_transition_worker,
            engine,
            order_id=order_id,
            req=first,
            pid_sink=pids,
            conn_sink=conns,
        )
        assert w1_locked_order.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            "Worker 1 did not acquire Order FOR UPDATE lock in time"
        )

        fut2 = executor.submit(
            _run_transition_worker,
            engine,
            order_id=order_id,
            req=second,
            pid_sink=pids,
            conn_sink=conns,
        )
        assert w2_entering_order_lock.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            "Worker 2 did not reach Order FOR UPDATE lock statement in time"
        )

        blockers = _wait_for_blocking_pid(
            engine,
            blocked_pid=pids[second.worker_name],
            expected_blocker_pid=pids[first.worker_name],
            futures=(fut1, fut2),
        )
        if pids[first.worker_name] not in blockers:
            diag = _collect_lock_diagnostics(
                engine,
                w1_pid=pids.get(first.worker_name),
                w2_pid=pids.get(second.worker_name),
                w1_locked=w1_locked_order.is_set(),
                w2_entering_lock=w2_entering_order_lock.is_set(),
                fut1=fut1,
                fut2=fut2,
                blockers=blockers,
            )
            pytest.fail(
                f"Expected {first.worker_name} PID {pids[first.worker_name]} to block "
                f"{second.worker_name} PID {pids[second.worker_name]}; diagnostics: {diag}"
            )

        release_w1.set()
        r1 = fut1.result(timeout=FUTURE_TIMEOUT_SECONDS)
        r2 = fut2.result(timeout=FUTURE_TIMEOUT_SECONDS)
    finally:
        # Release and wait for all workers BEFORE removing SQLAlchemy listeners
        release_w1.set()
        executor.shutdown(wait=True)
        event.remove(engine, "before_cursor_execute", signal_w2_entering_order_lock)
        event.remove(engine, "after_cursor_execute", pause_w1_after_order_lock)

    assert r1.backend_pid != r2.backend_pid
    return r1, r2


def _assert_persisted_order_state(
    engine: Engine,
    seed: TransitionSeed,
    *,
    expected_status: OrderStatus,
    expected_history: list[tuple[OrderStatus, int, str | None]],
) -> None:
    """Verify persisted Order, OrderItem snapshots, and ordered OrderStatusHistory."""
    with Session(engine) as verify_db:
        orders = verify_db.scalars(select(Order)).all()
        assert len(orders) == 1
        order = orders[0]
        assert order.id == seed.order_id
        assert order.status == expected_status
        assert order.total == ORDER_TOTAL

        items = verify_db.scalars(select(OrderItem)).all()
        assert len(items) == 1
        assert items[0].menu_item_id == seed.menu_item_id
        assert items[0].quantity == ITEM_QUANTITY
        assert items[0].snapshot_price == ITEM_PRICE
        assert items[0].snapshot_name == "Phở Gà Đùi"

        history = verify_db.scalars(
            select(OrderStatusHistory)
            .where(OrderStatusHistory.order_id == seed.order_id)
            .order_by(OrderStatusHistory.created_at, OrderStatusHistory.id)
        ).all()
        assert [(h.status, h.actor_id, h.reason) for h in history] == expected_history


# ---------------------------------------------------------------------------
# 10.1 Customer cancel vs Vendor confirm (both lock-acquisition orders)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("first_actor", ["customer", "vendor"])
def test_customer_cancel_vs_vendor_confirm_contended(
    postgres_migrated_db: PostgresTestDatabase,
    first_actor: str,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_pending_order(engine)

    customer_req = TransitionRequest("customer", seed.customer_id, OrderStatus.CANCELLED)
    vendor_req = TransitionRequest("vendor", seed.vendor_1_id, OrderStatus.CONFIRMED)
    first_req, second_req = (
        (customer_req, vendor_req) if first_actor == "customer" else (vendor_req, customer_req)
    )

    r1, r2 = _run_contended_transitions(
        engine,
        order_id=seed.order_id,
        first=first_req,
        second=second_req,
    )

    assert r1.resulting_status == first_req.target
    assert r1.error_code is None
    assert r2.resulting_status is None
    assert r2.error_type == InvalidStateTransitionError.__name__
    assert r2.error_code == "INVALID_STATE_TRANSITION"

    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=first_req.target,
        expected_history=[
            (OrderStatus.PENDING, seed.customer_id, None),
            (first_req.target, first_req.actor_id, None),
        ],
    )


# ---------------------------------------------------------------------------
# 10.2 Vendor confirm vs Vendor reject (both lock-acquisition orders)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("first_action", ["confirm", "reject"])
def test_vendor_confirm_vs_vendor_reject_contended(
    postgres_migrated_db: PostgresTestDatabase,
    first_action: str,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_pending_order(engine)

    confirm_req = TransitionRequest("confirm", seed.vendor_1_id, OrderStatus.CONFIRMED)
    reject_req = TransitionRequest(
        "reject", seed.vendor_2_id, OrderStatus.REJECTED, reason="  Hết phở gà  "
    )
    first_req, second_req = (
        (confirm_req, reject_req) if first_action == "confirm" else (reject_req, confirm_req)
    )

    r1, r2 = _run_contended_transitions(
        engine,
        order_id=seed.order_id,
        first=first_req,
        second=second_req,
    )

    assert r1.resulting_status == first_req.target
    assert r1.error_code is None
    assert r2.resulting_status is None
    assert r2.error_type == InvalidStateTransitionError.__name__
    assert r2.error_code == "INVALID_STATE_TRANSITION"

    expected_reason = "Hết phở gà" if first_action == "reject" else None
    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=first_req.target,
        expected_history=[
            (OrderStatus.PENDING, seed.customer_id, None),
            (first_req.target, first_req.actor_id, expected_reason),
        ],
    )


# ---------------------------------------------------------------------------
# 10.3 Duplicate vendor confirmation
# ---------------------------------------------------------------------------


def test_duplicate_vendor_confirmation_records_only_once(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_pending_order(engine)

    r1, r2 = _run_contended_transitions(
        engine,
        order_id=seed.order_id,
        first=TransitionRequest("v1", seed.vendor_1_id, OrderStatus.CONFIRMED),
        second=TransitionRequest("v2", seed.vendor_2_id, OrderStatus.CONFIRMED),
    )

    assert r1.resulting_status == OrderStatus.CONFIRMED
    assert r1.error_code is None
    assert r2.resulting_status is None
    assert r2.error_type == InvalidStateTransitionError.__name__
    assert r2.error_code == "INVALID_STATE_TRANSITION"

    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=OrderStatus.CONFIRMED,
        expected_history=[
            (OrderStatus.PENDING, seed.customer_id, None),
            (OrderStatus.CONFIRMED, seed.vendor_1_id, None),
        ],
    )


# ---------------------------------------------------------------------------
# 10.4 Ordered compatible transitions (PENDING -> CONFIRMED -> PREPARING)
# ---------------------------------------------------------------------------


def test_ordered_compatible_transitions_both_succeed_in_sequence(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_pending_order(engine)

    r1, r2 = _run_contended_transitions(
        engine,
        order_id=seed.order_id,
        first=TransitionRequest("confirm", seed.vendor_1_id, OrderStatus.CONFIRMED),
        second=TransitionRequest("prepare", seed.vendor_2_id, OrderStatus.PREPARING),
    )

    assert r1.resulting_status == OrderStatus.CONFIRMED
    assert r1.error_code is None
    assert r2.resulting_status == OrderStatus.PREPARING
    assert r2.error_code is None

    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=OrderStatus.PREPARING,
        expected_history=[
            (OrderStatus.PENDING, seed.customer_id, None),
            (OrderStatus.CONFIRMED, seed.vendor_1_id, None),
            (OrderStatus.PREPARING, seed.vendor_2_id, None),
        ],
    )


# ---------------------------------------------------------------------------
# 10.5 Stale ORM state refresh (populate_existing=True under READ COMMITTED)
# ---------------------------------------------------------------------------


def test_stale_orm_state_is_refreshed_before_transition_validation(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_pending_order(engine)

    with engine.connect() as conn_a, engine.connect() as conn_b:
        pid_a = _configure_worker_connection(conn_a)
        pid_b = _configure_worker_connection(conn_b)
        assert pid_a != pid_b

        with Session(bind=conn_a) as session_a:
            # Load PENDING order into Session A's identity map
            stale_order = session_a.get(Order, seed.order_id)
            assert stale_order is not None
            assert stale_order.status == OrderStatus.PENDING

            # Independent Session B transitions the order to CONFIRMED and commits
            with Session(bind=conn_b) as session_b:
                confirmed = order_service.transition_order(
                    session_b,
                    seed.order_id,
                    seed.vendor_1_id,
                    OrderStatus.CONFIRMED,
                )
                assert confirmed.status == OrderStatus.CONFIRMED

            # Precondition: Session A's cached ORM object still holds stale PENDING status
            assert stale_order.status == OrderStatus.PENDING

            # Calling transition_order on Session A MUST refresh via populate_existing=True
            with pytest.raises(InvalidStateTransitionError) as exc_info:
                order_service.transition_order(
                    session_a,
                    seed.order_id,
                    seed.customer_id,
                    OrderStatus.CANCELLED,
                )
            assert exc_info.value.code == "INVALID_STATE_TRANSITION"
            assert exc_info.value.details == {
                "current_status": OrderStatus.CONFIRMED,
                "target_status": OrderStatus.CANCELLED,
            }

    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=OrderStatus.CONFIRMED,
        expected_history=[
            (OrderStatus.PENDING, seed.customer_id, None),
            (OrderStatus.CONFIRMED, seed.vendor_1_id, None),
        ],
    )


# ---------------------------------------------------------------------------
# 10.6 Atomic status and history rollback (real PostgreSQL 23503 FK violation)
# ---------------------------------------------------------------------------


def test_transition_rolls_back_atomically_when_history_insert_fails(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_pending_order(engine)

    observed_order_update = False
    injected_fault = False

    def corrupt_history_actor_fk(
        _conn: Connection,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal observed_order_update, injected_fault
        sql_lower = statement.lower()
        if sql_lower.startswith("update orders "):
            observed_order_update = True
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
                    order_service.transition_order(
                        session,
                        seed.order_id,
                        seed.vendor_1_id,
                        OrderStatus.CONFIRMED,
                    )
                assert getattr(exc_info.value.orig, "pgcode", None) == "23503"
                # Session must recover cleanly after transition_order rolls back
                assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "before_cursor_execute", corrupt_history_actor_fk)

    assert observed_order_update is True
    assert injected_fault is True

    # Order status must remain PENDING with only the initial PENDING history row
    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=OrderStatus.PENDING,
        expected_history=[(OrderStatus.PENDING, seed.customer_id, None)],
    )

    # After removing fault injection, retrying the valid transition succeeds cleanly
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            confirmed = order_service.transition_order(
                retry_session,
                seed.order_id,
                seed.vendor_1_id,
                OrderStatus.CONFIRMED,
            )
            assert confirmed.status == OrderStatus.CONFIRMED

    _assert_persisted_order_state(
        engine,
        seed,
        expected_status=OrderStatus.CONFIRMED,
        expected_history=[
            (OrderStatus.PENDING, seed.customer_id, None),
            (OrderStatus.CONFIRMED, seed.vendor_1_id, None),
        ],
    )
