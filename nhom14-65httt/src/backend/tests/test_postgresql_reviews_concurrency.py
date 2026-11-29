"""Opt-in integration tests for Reviews concurrency on PostgreSQL 16."""

from __future__ import annotations

import threading
import time as time_mod
from collections.abc import Callable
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

from app.exceptions import AppError
from app.menu.models import CanonicalDish, MenuItem
from app.orders import service as order_service
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.restaurants.models import Restaurant, RestaurantMembership, RestaurantStatus
from app.reviews import service as review_service
from app.reviews.models import Review
from app.reviews.schemas import ReviewCreate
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
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL review concurrency tests.",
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

ITEM_A_PRICE = 50_000
ITEM_B_PRICE = 65_000


@dataclass(frozen=True)
class ReviewSeed:
    """Primitive IDs for committed baseline order and items (safe across threads)."""

    customer_id: int
    vendor_id: int
    restaurant_id: int
    item_a_id: int
    item_b_id: int
    order_id: int


@dataclass(frozen=True)
class WorkerResult:
    """Immutable primitive result returned by a review or completion worker."""

    worker_name: str
    backend_pid: int
    review_id: int | None = None
    menu_item_id: int | None = None
    snapshot_name: str | None = None
    snapshot_price: int | None = None
    rating: int | None = None
    comment: str | None = None
    order_status: OrderStatus | None = None
    error_type: str | None = None
    error_code: str | None = None


def _seed_order_for_review(engine: Engine, *, status: OrderStatus) -> ReviewSeed:
    """Commit customer, vendor, restaurant, 2 items, and an order in the requested status."""
    with Session(engine) as session:
        customer = User(
            email="review-customer@example.vn",
            full_name="Khách Đánh Giá",
            hashed_password="test-password-hash-c",
            role=UserRole.CUSTOMER,
        )
        vendor = User(
            email="review-vendor@example.vn",
            full_name="Chủ Quán Đánh Giá",
            hashed_password="test-password-hash-v",
            role=UserRole.VENDOR,
        )
        restaurant = Restaurant(
            name="Quán Phở Đánh Giá",
            address="Số 18 Hàng Bông, Hà Nội",
            latitude=21.0290,
            longitude=105.8490,
            delivery_radius_km=10.0,
            opens_at=time(8, 0),
            closes_at=time(22, 0),
            accepting_orders=True,
            status=RestaurantStatus.APPROVED,
        )
        dish_a = CanonicalDish(name="Phở Bò Chín", region="Bắc", method="nước")
        dish_b = CanonicalDish(name="Bún Bò Huế", region="Trung", method="nước")
        session.add_all([customer, vendor, restaurant, dish_a, dish_b])
        session.flush()

        item_a = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish_a.id,
            name="Phở Bò Chín Đặc Biệt",
            price=ITEM_A_PRICE,
            is_available=True,
        )
        item_b = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish_b.id,
            name="Bún Bò Huế Giò Heo",
            price=ITEM_B_PRICE,
            is_available=True,
        )
        session.add_all(
            [
                item_a,
                item_b,
                RestaurantMembership(user_id=vendor.id, restaurant_id=restaurant.id),
            ]
        )
        session.flush()

        order = Order(
            user_id=customer.id,
            restaurant_id=restaurant.id,
            status=status,
            total=ITEM_A_PRICE + ITEM_B_PRICE,
            delivery_address="Số 55 Quang Trung, Hai Bà Trưng, Hà Nội",
            latitude=21.0210,
            longitude=105.8470,
            session_id=uuid4(),
            idempotency_key=uuid4(),
            payload_hash=sha256(b"review-seed-payload").hexdigest(),
            created_at=datetime.now(UTC),
            items=[
                OrderItem(
                    menu_item_id=item_a.id,
                    quantity=1,
                    snapshot_price=ITEM_A_PRICE,
                    snapshot_name="Phở Bò Chín Đặc Biệt",
                ),
                OrderItem(
                    menu_item_id=item_b.id,
                    quantity=1,
                    snapshot_price=ITEM_B_PRICE,
                    snapshot_name="Bún Bò Huế Giò Heo",
                ),
            ],
        )
        session.add(order)
        session.flush()
        session.add(
            OrderStatusHistory(
                order_id=order.id,
                status=status,
                actor_id=vendor.id if status != OrderStatus.PENDING else customer.id,
            )
        )
        session.commit()

        return ReviewSeed(
            customer_id=customer.id,
            vendor_id=vendor.id,
            restaurant_id=restaurant.id,
            item_a_id=item_a.id,
            item_b_id=item_b.id,
            order_id=order.id,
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
    futures: tuple[Future[WorkerResult], ...] = (),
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
    fut1: Future[WorkerResult],
    fut2: Future[WorkerResult],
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

    def _fut_state(fut: Future[WorkerResult]) -> str:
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


def _run_contended_order_ops(
    engine: Engine,
    *,
    first_name: str,
    first_op: Callable[[Session, int], WorkerResult],
    second_name: str,
    second_op: Callable[[Session, int], WorkerResult],
) -> tuple[WorkerResult, WorkerResult]:
    """Run two operations contending on `SELECT ... FROM orders ... FOR UPDATE`."""
    w1_locked_order = threading.Event()
    release_w1 = threading.Event()
    w2_entering_order_lock = threading.Event()
    pids: dict[str, int] = {}
    conns: dict[str, Connection] = {}

    def signal_w2_entering(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get(second_name) is conn
            and "from orders" in sql_lower
            and "for update" in sql_lower
            and not w2_entering_order_lock.is_set()
        ):
            w2_entering_order_lock.set()

    def pause_w1_after_lock(
        conn: Connection, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        sql_lower = statement.lower()
        if (
            conns.get(first_name) is conn
            and "from orders" in sql_lower
            and "for update" in sql_lower
            and not w1_locked_order.is_set()
        ):
            w1_locked_order.set()
            assert release_w1.wait(timeout=SYNC_TIMEOUT_SECONDS), "Timed out releasing worker 1"

    def run_worker(name: str, op: Callable[[Session, int], WorkerResult]) -> WorkerResult:
        with engine.connect() as conn:
            pid = _configure_worker_connection(conn)
            pids[name] = pid
            conns[name] = conn
            with Session(bind=conn) as session:
                return op(session, pid)

    event.listen(engine, "before_cursor_execute", signal_w2_entering)
    event.listen(engine, "after_cursor_execute", pause_w1_after_lock)
    executor = ThreadPoolExecutor(max_workers=2)
    try:
        fut1 = executor.submit(run_worker, first_name, first_op)
        assert w1_locked_order.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            f"Worker {first_name} did not acquire Order FOR UPDATE lock in time"
        )

        fut2 = executor.submit(run_worker, second_name, second_op)
        assert w2_entering_order_lock.wait(timeout=SYNC_TIMEOUT_SECONDS), (
            f"Worker {second_name} did not reach Order FOR UPDATE lock in time"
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
                w1_locked=w1_locked_order.is_set(),
                w2_entering_lock=w2_entering_order_lock.is_set(),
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


def _make_review_op(
    worker_name: str,
    *,
    actor_id: int,
    order_id: int,
    menu_item_id: int,
    rating: int,
    comment: str,
) -> Callable[[Session, int], WorkerResult]:
    def _op(session: Session, pid: int) -> WorkerResult:
        payload = ReviewCreate(menu_item_id=menu_item_id, rating=rating, comment=comment)
        try:
            out = review_service.create_review(session, actor_id, order_id, payload)
            return WorkerResult(
                worker_name=worker_name,
                backend_pid=pid,
                review_id=out.id,
                menu_item_id=out.menu_item_id,
                snapshot_name=out.snapshot_name,
                snapshot_price=out.snapshot_price,
                rating=out.rating,
                comment=out.comment,
            )
        except AppError as exc:
            return WorkerResult(
                worker_name=worker_name,
                backend_pid=pid,
                error_type=type(exc).__name__,
                error_code=exc.code,
            )

    return _op


def _make_complete_op(
    worker_name: str,
    *,
    vendor_id: int,
    order_id: int,
) -> Callable[[Session, int], WorkerResult]:
    def _op(session: Session, pid: int) -> WorkerResult:
        try:
            updated = order_service.transition_order(
                session, order_id, vendor_id, OrderStatus.COMPLETED
            )
            return WorkerResult(
                worker_name=worker_name,
                backend_pid=pid,
                order_status=updated.status,
            )
        except AppError as exc:
            return WorkerResult(
                worker_name=worker_name,
                backend_pid=pid,
                error_type=type(exc).__name__,
                error_code=exc.code,
            )

    return _op


# ---------------------------------------------------------------------------
# 8.3 Duplicate review concurrency
# ---------------------------------------------------------------------------


def test_duplicate_review_concurrency_rejects_second_worker(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_order_for_review(engine, status=OrderStatus.COMPLETED)

    r1, r2 = _run_contended_order_ops(
        engine,
        first_name="review_1",
        first_op=_make_review_op(
            "review_1",
            actor_id=seed.customer_id,
            order_id=seed.order_id,
            menu_item_id=seed.item_a_id,
            rating=5,
            comment="  Phở rất đậm đà  ",
        ),
        second_name="review_2",
        second_op=_make_review_op(
            "review_2",
            actor_id=seed.customer_id,
            order_id=seed.order_id,
            menu_item_id=seed.item_a_id,
            rating=2,
            comment="Bình thường",
        ),
    )

    assert r1.error_code is None
    assert r1.review_id is not None
    assert r1.snapshot_name == "Phở Bò Chín Đặc Biệt"
    assert r1.snapshot_price == ITEM_A_PRICE
    assert r1.rating == 5
    assert r1.comment == "Phở rất đậm đà"

    assert r2.review_id is None
    assert r2.error_type == "ConflictError"
    assert r2.error_code == "REVIEW_ALREADY_EXISTS"

    with Session(engine) as verify_db:
        reviews = verify_db.scalars(select(Review)).all()
        assert len(reviews) == 1
        persisted = reviews[0]
        assert persisted.id == r1.review_id
        assert persisted.order_id == seed.order_id
        assert persisted.menu_item_id == seed.item_a_id
        assert persisted.user_id == seed.customer_id
        assert persisted.rating == 5
        assert persisted.comment == "Phở rất đậm đà"


# ---------------------------------------------------------------------------
# 8.4 Different items in the same order
# ---------------------------------------------------------------------------


def test_different_items_same_order_reviews_both_succeed(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_order_for_review(engine, status=OrderStatus.COMPLETED)

    r1, r2 = _run_contended_order_ops(
        engine,
        first_name="item_a",
        first_op=_make_review_op(
            "item_a",
            actor_id=seed.customer_id,
            order_id=seed.order_id,
            menu_item_id=seed.item_a_id,
            rating=5,
            comment="Phở ngon",
        ),
        second_name="item_b",
        second_op=_make_review_op(
            "item_b",
            actor_id=seed.customer_id,
            order_id=seed.order_id,
            menu_item_id=seed.item_b_id,
            rating=4,
            comment="Bún bò thơm",
        ),
    )

    assert r1.error_code is None and r2.error_code is None
    assert r1.review_id is not None and r2.review_id is not None
    assert r1.review_id != r2.review_id
    assert (r1.snapshot_name, r1.snapshot_price) == ("Phở Bò Chín Đặc Biệt", ITEM_A_PRICE)
    assert (r2.snapshot_name, r2.snapshot_price) == ("Bún Bò Huế Giò Heo", ITEM_B_PRICE)

    with Session(engine) as verify_db:
        reviews = verify_db.scalars(select(Review).order_by(Review.menu_item_id)).all()
        assert len(reviews) == 2
        assert [(rv.menu_item_id, rv.rating, rv.comment) for rv in reviews] == [
            (seed.item_a_id, 5, "Phở ngon"),
            (seed.item_b_id, 4, "Bún bò thơm"),
        ]


# ---------------------------------------------------------------------------
# 8.5 Review vs order completion (both lock-acquisition orders)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("first_actor", ["vendor_complete", "customer_review"])
def test_review_vs_order_completion_contended(
    postgres_migrated_db: PostgresTestDatabase,
    first_actor: str,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_order_for_review(engine, status=OrderStatus.DELIVERING)

    complete_op = _make_complete_op(
        "vendor_complete", vendor_id=seed.vendor_id, order_id=seed.order_id
    )
    review_op = _make_review_op(
        "customer_review",
        actor_id=seed.customer_id,
        order_id=seed.order_id,
        menu_item_id=seed.item_a_id,
        rating=5,
        comment="Giao nhanh",
    )

    if first_actor == "vendor_complete":
        r_complete, r_review = _run_contended_order_ops(
            engine,
            first_name="vendor_complete",
            first_op=complete_op,
            second_name="customer_review",
            second_op=review_op,
        )
        assert r_complete.order_status == OrderStatus.COMPLETED
        assert r_complete.error_code is None
        assert r_review.error_code is None
        assert r_review.review_id is not None
    else:
        r_review, r_complete = _run_contended_order_ops(
            engine,
            first_name="customer_review",
            first_op=review_op,
            second_name="vendor_complete",
            second_op=complete_op,
        )
        assert r_review.review_id is None
        assert r_review.error_type == "ConflictError"
        assert r_review.error_code == "ORDER_NOT_COMPLETED"
        assert r_complete.order_status == OrderStatus.COMPLETED
        assert r_complete.error_code is None

    with Session(engine) as verify_db:
        order = verify_db.get(Order, seed.order_id)
        assert order is not None
        assert order.status == OrderStatus.COMPLETED

        history_statuses = [
            h.status
            for h in verify_db.scalars(
                select(OrderStatusHistory)
                .where(OrderStatusHistory.order_id == seed.order_id)
                .order_by(OrderStatusHistory.created_at, OrderStatusHistory.id)
            ).all()
        ]
        assert history_statuses == [OrderStatus.DELIVERING, OrderStatus.COMPLETED]

        reviews = verify_db.scalars(select(Review)).all()
        if first_actor == "vendor_complete":
            assert len(reviews) == 1
            assert reviews[0].rating == 5
        else:
            assert reviews == []


# ---------------------------------------------------------------------------
# 8.6 Review rollback (real PostgreSQL CHECK violation on INSERT)
# ---------------------------------------------------------------------------


def test_review_insert_rolls_back_on_postgresql_check_violation(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    seed = _seed_order_for_review(engine, status=OrderStatus.COMPLETED)
    payload = ReviewCreate(menu_item_id=seed.item_a_id, rating=5, comment="Đánh giá hợp lệ")

    injected_fault = False

    def corrupt_review_rating(
        _conn: Connection,
        _cursor: Any,
        statement: str,
        parameters: Any,
        _ctx: Any,
        executemany: bool,
    ) -> tuple[str, Any]:
        nonlocal injected_fault
        if (
            statement.lower().startswith("insert into reviews ")
            and not executemany
            and isinstance(parameters, dict)
            and "rating" in parameters
        ):
            injected_fault = True
            mutated = dict(parameters)
            mutated["rating"] = 9  # Violates ck_reviews_rating (1..5) in PostgreSQL
            return statement, mutated
        return statement, parameters

    event.listen(engine, "before_cursor_execute", corrupt_review_rating, retval=True)
    try:
        with engine.connect() as conn:
            _configure_worker_connection(conn)
            with Session(bind=conn) as session:
                with pytest.raises(IntegrityError) as exc_info:
                    review_service.create_review(session, seed.customer_id, seed.order_id, payload)
                orig = exc_info.value.orig
                assert getattr(orig, "pgcode", None) == "23514"
                assert (
                    getattr(getattr(orig, "diag", None), "constraint_name", None)
                    == "ck_reviews_rating"
                )
                assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        event.remove(engine, "before_cursor_execute", corrupt_review_rating)

    assert injected_fault is True

    with Session(engine) as verify_db:
        assert verify_db.scalars(select(Review)).all() == []
        assert verify_db.get(Order, seed.order_id).status == OrderStatus.COMPLETED
        assert len(verify_db.scalars(select(OrderItem)).all()) == 2

    # After removing fault injection, valid review succeeds cleanly
    with engine.connect() as retry_conn:
        _configure_worker_connection(retry_conn)
        with Session(bind=retry_conn) as retry_session:
            out = review_service.create_review(
                retry_session, seed.customer_id, seed.order_id, payload
            )
            assert out.rating == 5
            assert out.comment == "Đánh giá hợp lệ"

    with Session(engine) as final_db:
        assert len(final_db.scalars(select(Review)).all()) == 1
