"""Opt-in integration tests verifying PostgreSQL 16 database constraint enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.orders.models import Order, OrderItem, OrderStatus
from app.preferences.models import Preference
from app.restaurants.models import Restaurant, RestaurantMembership
from app.reviews.models import Review
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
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
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL constraint integration tests.",
    ),
]

SQLSTATE_NOT_NULL = "23502"
SQLSTATE_FOREIGN_KEY = "23503"
SQLSTATE_UNIQUE = "23505"
SQLSTATE_CHECK = "23514"

VALID_PAYLOAD_HASH = sha256(b"pg-constraints-valid-payload").hexdigest()


@dataclass(frozen=True)
class BaselineData:
    """Committed baseline records satisfying all schema constraints."""

    customer_1_id: int
    customer_2_id: int
    vendor_id: int
    restaurant_id: int
    dish_id: int
    ingredient_id: int
    item_a_id: int
    item_b_id: int
    order_1_id: int
    order_2_id: int
    order_item_1_id: int
    review_1_id: int
    session_1_id: UUID
    idempotency_1_key: UUID
    rec_request_1_id: UUID
    impression_1_id: int
    event_1_id: UUID


def _seed_baseline(engine: Engine) -> BaselineData:
    """Insert minimal valid baseline records via ORM on the isolated test engine."""
    with Session(engine) as session:
        customer_1 = User(
            email="customer1@example.vn",
            full_name="Khách Hàng Một",
            hashed_password="test-password-hash-1",
            role=UserRole.CUSTOMER,
        )
        customer_2 = User(
            email="customer2@example.vn",
            full_name="Khách Hàng Hai",
            hashed_password="test-password-hash-2",
            role=UserRole.CUSTOMER,
        )
        vendor = User(
            email="vendor1@example.vn",
            full_name="Chủ Quán Một",
            hashed_password="test-password-hash-3",
            role=UserRole.VENDOR,
        )
        restaurant = Restaurant(
            name="Quán Phở Hà Nội",
            address="Số 12 Phố Huế, Hà Nội",
            latitude=21.0285,
            longitude=105.8542,
        )
        dish = CanonicalDish(
            name="Phở Bò Chín",
            region="Bắc",
            method="nước",
            source_id="src-pho-bo-1",
        )
        ingredient = Ingredient(name="thịt bò")
        session.add_all([customer_1, customer_2, vendor, restaurant, dish, ingredient])
        session.flush()

        item_a = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish.id,
            name="Phở Bò Tái",
            price=55000,
        )
        item_b = MenuItem(
            restaurant_id=restaurant.id,
            canonical_dish_id=dish.id,
            name="Phở Bò Nạm",
            price=60000,
        )
        membership = RestaurantMembership(user_id=vendor.id, restaurant_id=restaurant.id)
        preference = Preference(user_id=customer_1.id, regions=["Bắc"])
        session.add_all([item_a, item_b, membership, preference])
        session.flush()

        session.add(MenuItemIngredient(menu_item_id=item_a.id, ingredient_id=ingredient.id))

        session_1_id = uuid4()
        idempotency_1_key = uuid4()
        order_1 = Order(
            user_id=customer_1.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.COMPLETED,
            total=55000,
            delivery_address="Số 10 Cầu Giấy, Hà Nội",
            latitude=21.0369,
            longitude=105.7826,
            session_id=session_1_id,
            idempotency_key=idempotency_1_key,
            payload_hash=VALID_PAYLOAD_HASH,
        )
        order_2 = Order(
            user_id=customer_2.id,
            restaurant_id=restaurant.id,
            status=OrderStatus.PENDING,
            total=60000,
            delivery_address="Số 20 Đống Đa, Hà Nội",
            latitude=21.0180,
            longitude=105.8290,
            session_id=uuid4(),
            idempotency_key=uuid4(),
            payload_hash=VALID_PAYLOAD_HASH,
        )
        session.add_all([order_1, order_2])
        session.flush()

        order_item_1 = OrderItem(
            order_id=order_1.id,
            menu_item_id=item_a.id,
            quantity=1,
            snapshot_price=55000,
            snapshot_name="Phở Bò Tái",
        )
        session.add(order_item_1)
        session.flush()

        review_1 = Review(
            order_id=order_1.id,
            menu_item_id=item_a.id,
            user_id=customer_1.id,
            rating=5,
        )
        rec_request_1 = RecommendationRequest(
            user_id=customer_1.id,
            session_id=session_1_id,
            algorithm_version="content_v1",
        )
        session.add_all([review_1, rec_request_1])
        session.flush()

        impression_1 = RecommendationImpression(
            request_id=rec_request_1.id,
            menu_item_id=item_a.id,
            rank=1,
        )
        session.add(impression_1)
        session.flush()

        event_1_id = uuid4()
        event_1 = InteractionEvent(
            event_id=event_1_id,
            user_id=customer_1.id,
            session_id=session_1_id,
            request_id=rec_request_1.id,
            menu_item_id=item_a.id,
            event_type=EventType.IMPRESSION,
            occurred_at=datetime.now(UTC),
        )
        session.add(event_1)
        session.commit()

        return BaselineData(
            customer_1_id=customer_1.id,
            customer_2_id=customer_2.id,
            vendor_id=vendor.id,
            restaurant_id=restaurant.id,
            dish_id=dish.id,
            ingredient_id=ingredient.id,
            item_a_id=item_a.id,
            item_b_id=item_b.id,
            order_1_id=order_1.id,
            order_2_id=order_2.id,
            order_item_1_id=order_item_1.id,
            review_1_id=review_1.id,
            session_1_id=session_1_id,
            idempotency_1_key=idempotency_1_key,
            rec_request_1_id=rec_request_1.id,
            impression_1_id=impression_1.id,
            event_1_id=event_1_id,
        )


def _assert_pg_integrity_error(
    engine: Engine,
    sql: str,
    params: dict[str, Any],
    *,
    expected_sqlstate: str,
    expected_constraint: str | set[str] | None = None,
    expected_column: str | None = None,
) -> None:
    """Execute raw parameterized SQL bypassing ORM validators and verify PostgreSQL error."""
    with engine.connect() as conn:
        tx = conn.begin()
        try:
            with pytest.raises(IntegrityError) as exc_info:
                conn.execute(text(sql), params)
        finally:
            tx.rollback()

        # Connection must be healthy after rollback (not in InFailedSqlTransaction state)
        assert conn.execute(text("SELECT 1")).scalar_one() == 1

    orig = exc_info.value.orig
    assert orig is not None
    assert getattr(orig, "pgcode", None) == expected_sqlstate

    diag = getattr(orig, "diag", None)
    if expected_constraint is not None:
        actual_constraint = getattr(diag, "constraint_name", None)
        if isinstance(expected_constraint, set):
            assert actual_constraint in expected_constraint
        else:
            assert actual_constraint == expected_constraint

    if expected_column is not None:
        assert getattr(diag, "column_name", None) == expected_column


def _count_rows(engine: Engine, table_name: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one())


# ---------------------------------------------------------------------------
# 9.1 Primary Key and Unique Constraints
# ---------------------------------------------------------------------------


def test_primary_key_and_unique_constraints(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)
    inspector = inspect(engine)

    # A. Users: duplicate email & duplicate primary key
    _assert_pg_integrity_error(
        engine,
        "INSERT INTO users (email, full_name, hashed_password) VALUES (:email, :name, :pw)",
        {"email": "customer1@example.vn", "name": "Dup Email", "pw": "hash"},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_users_email",
    )
    users_pk = inspector.get_pk_constraint("users", schema="public")["name"]
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO users (id, email, full_name, hashed_password)
        VALUES (:id, :email, :name, :pw)
        """,
        {"id": base.customer_1_id, "email": "unique-pk@example.vn", "name": "Dup PK", "pw": "hash"},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint=users_pk,
    )
    assert _count_rows(engine, "users") == 3

    # B. Preferences & restaurant_memberships: 1 record per user (PK uniqueness)
    prefs_pk = inspector.get_pk_constraint("preferences", schema="public")["name"]
    _assert_pg_integrity_error(
        engine,
        "INSERT INTO preferences (user_id) VALUES (:uid)",
        {"uid": base.customer_1_id},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint=prefs_pk,
    )
    memberships_pk = inspector.get_pk_constraint("restaurant_memberships", schema="public")["name"]
    _assert_pg_integrity_error(
        engine,
        "INSERT INTO restaurant_memberships (user_id, restaurant_id) VALUES (:uid, :rid)",
        {"uid": base.vendor_id, "rid": base.restaurant_id},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint=memberships_pk,
    )

    # C. Orders: duplicate idempotency_key
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO orders (
            user_id, restaurant_id, total, delivery_address,
            latitude, longitude, session_id, idempotency_key, payload_hash
        ) VALUES (
            :uid, :rid, 50000, 'Số 30 Hai Bà Trưng, Hà Nội',
            21.02, 105.85, :sid, :ikey, :phash
        )
        """,
        {
            "uid": base.customer_1_id,
            "rid": base.restaurant_id,
            "sid": uuid4(),
            "ikey": base.idempotency_1_key,
            "phash": VALID_PAYLOAD_HASH,
        },
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_orders_idempotency_key",
    )
    assert _count_rows(engine, "orders") == 2

    # D. Order items: duplicate (order_id, menu_item_id) rejected; same item on order_2 allowed
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO order_items (order_id, menu_item_id, quantity, snapshot_price, snapshot_name)
        VALUES (:oid, :mid, 1, 55000, 'Phở Bò Tái')
        """,
        {"oid": base.order_1_id, "mid": base.item_a_id},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_order_items_order_menu_item",
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO order_items (
                    order_id, menu_item_id, quantity, snapshot_price, snapshot_name
                ) VALUES (:oid, :mid, 1, 55000, 'Phở Bò Tái')
                """
            ),
            {"oid": base.order_2_id, "mid": base.item_a_id},
        )
    assert _count_rows(engine, "order_items") == 2

    # E. Reviews: duplicate (order_id, menu_item_id)
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO reviews (order_id, menu_item_id, user_id, rating)
        VALUES (:oid, :mid, :uid, 4)
        """,
        {"oid": base.order_1_id, "mid": base.item_a_id, "uid": base.customer_1_id},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_reviews_order_menu_item",
    )

    # F. Recommendation impressions: isolate (request_id, menu_item_id) vs (request_id, rank)
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO recommendation_impressions (request_id, menu_item_id, rank)
        VALUES (:req_id, :mid, 2)
        """,
        {"req_id": base.rec_request_1_id, "mid": base.item_a_id},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_rec_impressions_request_item",
    )
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO recommendation_impressions (request_id, menu_item_id, rank)
        VALUES (:req_id, :mid, 1)
        """,
        {"req_id": base.rec_request_1_id, "mid": base.item_b_id},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_rec_impressions_request_rank",
    )

    # G. Canonical dishes: duplicate non-NULL source_id rejected; multiple NULL source_id allowed
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO canonical_dishes (name, region, method, source_id)
        VALUES ('Bún Chả', 'Bắc', 'nướng', 'src-pho-bo-1')
        """,
        {},
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint="uq_canonical_dishes_source_id",
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO canonical_dishes (name, region, method, source_id)
                VALUES
                    ('Bún Riêu', 'Bắc', 'nước', NULL),
                    ('Cơm Tấm', 'Nam', 'nướng', NULL)
                """
            )
        )
    assert _count_rows(engine, "canonical_dishes") == 3

    # H. Interaction events: duplicate event_id PK
    events_pk = inspector.get_pk_constraint("interaction_events", schema="public")["name"]
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO interaction_events (
            event_id, user_id, session_id, event_type, occurred_at
        ) VALUES (:eid, :uid, :sid, 'session_start', :ts)
        """,
        {
            "eid": base.event_1_id,
            "uid": base.customer_1_id,
            "sid": base.session_1_id,
            "ts": datetime.now(UTC),
        },
        expected_sqlstate=SQLSTATE_UNIQUE,
        expected_constraint=events_pk,
    )


# ---------------------------------------------------------------------------
# 9.2 Single-column Foreign Key Constraints
# ---------------------------------------------------------------------------


def test_single_column_foreign_key_constraints(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)
    missing_id = 999_999

    # Order -> missing user / missing restaurant
    for uid, rid in [(missing_id, base.restaurant_id), (base.customer_1_id, missing_id)]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO orders (
                user_id, restaurant_id, total, delivery_address,
                latitude, longitude, session_id, idempotency_key, payload_hash
            ) VALUES (
                :uid, :rid, 50000, 'Số 10 Hoàn Kiếm, Hà Nội',
                21.02, 105.85, :sid, :ikey, :phash
            )
            """,
            {
                "uid": uid,
                "rid": rid,
                "sid": uuid4(),
                "ikey": uuid4(),
                "phash": VALID_PAYLOAD_HASH,
            },
            expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        )

    # Menu item -> missing canonical_dish / missing restaurant
    for rid, did in [(base.restaurant_id, missing_id), (missing_id, base.dish_id)]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO menu_items (restaurant_id, canonical_dish_id, name, price)
            VALUES (:rid, :did, 'Món Không Hợp Lệ', 45000)
            """,
            {"rid": rid, "did": did},
            expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        )

    # Order item -> missing order / missing menu_item
    for oid, mid in [(missing_id, base.item_b_id), (base.order_1_id, missing_id)]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO order_items (
                order_id, menu_item_id, quantity, snapshot_price, snapshot_name
            ) VALUES (:oid, :mid, 1, 45000, 'Món FK')
            """,
            {"oid": oid, "mid": mid},
            expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        )

    # Menu item ingredient -> missing ingredient
    _assert_pg_integrity_error(
        engine,
        "INSERT INTO menu_item_ingredients (menu_item_id, ingredient_id) VALUES (:mid, :iid)",
        {"mid": base.item_b_id, "iid": missing_id},
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
    )


# ---------------------------------------------------------------------------
# 9.3 Composite Foreign Key Constraints (all 3 mandatory)
# ---------------------------------------------------------------------------


def test_composite_foreign_key_constraints(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    # A. fk_reviews_purchased_item: item_a is purchased in order_2 -> allowed;
    #    item_b exists in menu_items but NOT in order_1 -> rejected by composite FK.
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO order_items (
                    order_id, menu_item_id, quantity, snapshot_price, snapshot_name
                ) VALUES (:oid, :mid, 1, 55000, 'Phở Bò Tái')
                """
            ),
            {"oid": base.order_2_id, "mid": base.item_a_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO reviews (order_id, menu_item_id, user_id, rating)
                VALUES (:oid, :mid, :uid, 5)
                """
            ),
            {"oid": base.order_2_id, "mid": base.item_a_id, "uid": base.customer_2_id},
        )
    assert _count_rows(engine, "reviews") == 2

    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO reviews (order_id, menu_item_id, user_id, rating)
        VALUES (:oid, :mid, :uid, 4)
        """,
        {"oid": base.order_1_id, "mid": base.item_b_id, "uid": base.customer_1_id},
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        expected_constraint="fk_reviews_purchased_item",
    )
    assert _count_rows(engine, "reviews") == 2

    # B. fk_interaction_events_request_owner:
    #    positive control (matching request_id, user_id, session_id, item_a) -> allowed
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO interaction_events (
                    event_id, user_id, session_id, request_id, menu_item_id,
                    event_type, occurred_at
                ) VALUES (:eid, :uid, :sid, :req_id, :mid, 'click', :ts)
                """
            ),
            {
                "eid": uuid4(),
                "uid": base.customer_1_id,
                "sid": base.session_1_id,
                "req_id": base.rec_request_1_id,
                "mid": base.item_a_id,
                "ts": datetime.now(UTC),
            },
        )
    assert _count_rows(engine, "interaction_events") == 2

    #    negative 1: valid request_id + session_id + impression, wrong existing user_id
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO interaction_events (
            event_id, user_id, session_id, request_id, menu_item_id,
            event_type, occurred_at
        ) VALUES (:eid, :uid, :sid, :req_id, :mid, 'click', :ts)
        """,
        {
            "eid": uuid4(),
            "uid": base.customer_2_id,
            "sid": base.session_1_id,
            "req_id": base.rec_request_1_id,
            "mid": base.item_a_id,
            "ts": datetime.now(UTC),
        },
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        expected_constraint="fk_interaction_events_request_owner",
    )

    #    negative 2: valid request_id + user_id + impression, wrong session_id
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO interaction_events (
            event_id, user_id, session_id, request_id, menu_item_id,
            event_type, occurred_at
        ) VALUES (:eid, :uid, :sid, :req_id, :mid, 'click', :ts)
        """,
        {
            "eid": uuid4(),
            "uid": base.customer_1_id,
            "sid": uuid4(),
            "req_id": base.rec_request_1_id,
            "mid": base.item_a_id,
            "ts": datetime.now(UTC),
        },
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        expected_constraint="fk_interaction_events_request_owner",
    )

    # C. fk_interaction_events_impression:
    #    valid request owner/session, existing item_b NOT in recommendation_impressions
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO interaction_events (
            event_id, user_id, session_id, request_id, menu_item_id,
            event_type, occurred_at
        ) VALUES (:eid, :uid, :sid, :req_id, :mid, 'click', :ts)
        """,
        {
            "eid": uuid4(),
            "uid": base.customer_1_id,
            "sid": base.session_1_id,
            "req_id": base.rec_request_1_id,
            "mid": base.item_b_id,
            "ts": datetime.now(UTC),
        },
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        expected_constraint="fk_interaction_events_impression",
    )
    assert _count_rows(engine, "interaction_events") == 2


# ---------------------------------------------------------------------------
# 9.4 CHECK Constraints (Core Business Rules)
# ---------------------------------------------------------------------------


def test_check_constraints_core_entities(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    # A. User role
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO users (email, full_name, hashed_password, role)
        VALUES ('badrole@example.vn', 'Bad Role', 'hash', 'owner')
        """,
        {},
        expected_sqlstate=SQLSTATE_CHECK,
        expected_constraint="ck_users_role",
    )

    # B. Preferences: spice_level (0..3) and exploration_level (0..2)
    for bad_spice in (-1, 4):
        _assert_pg_integrity_error(
            engine,
            "INSERT INTO preferences (user_id, spice_level) VALUES (:uid, :val)",
            {"uid": base.customer_2_id, "val": bad_spice},
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_preferences_spice_level",
        )
    for bad_explore in (-1, 3):
        _assert_pg_integrity_error(
            engine,
            "INSERT INTO preferences (user_id, exploration_level) VALUES (:uid, :val)",
            {"uid": base.customer_2_id, "val": bad_explore},
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_preferences_exploration_level",
        )

    # C. Restaurants: latitude, longitude, delivery_radius_km
    for lat, lon, radius, constraint in [
        (91.0, 105.0, 5.0, "ck_restaurants_latitude"),
        (-91.0, 105.0, 5.0, "ck_restaurants_latitude"),
        (21.0, 181.0, 5.0, "ck_restaurants_longitude"),
        (21.0, 105.0, 0.0, "ck_restaurants_delivery_radius"),
        (21.0, 105.0, 50.1, "ck_restaurants_delivery_radius"),
    ]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO restaurants (name, address, latitude, longitude, delivery_radius_km)
            VALUES ('Quán Test', 'Hà Nội', :lat, :lon, :rad)
            """,
            {"lat": lat, "lon": lon, "rad": radius},
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint=constraint,
        )

    # D. Menu items: price <= 0 or price > 10_000_000
    for bad_price in (0, -100, 10_000_001):
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO menu_items (restaurant_id, canonical_dish_id, name, price)
            VALUES (:rid, :did, 'Món Sai Giá', :price)
            """,
            {"rid": base.restaurant_id, "did": base.dish_id, "price": bad_price},
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_menu_items_price",
        )

    # E. Orders: total <= 0, invalid status, invalid payload_hash length
    for total, status, phash, constraint in [
        (0, "pending", VALID_PAYLOAD_HASH, "ck_orders_total"),
        (-1000, "pending", VALID_PAYLOAD_HASH, "ck_orders_total"),
        (50000, "shipped", VALID_PAYLOAD_HASH, "ck_orders_status"),
        (50000, "pending", "too-short", "ck_orders_payload_hash"),
    ]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO orders (
                user_id, restaurant_id, status, total, delivery_address,
                latitude, longitude, session_id, idempotency_key, payload_hash
            ) VALUES (
                :uid, :rid, :status, :total, 'Số 10 Ba Đình, Hà Nội',
                21.03, 105.82, :sid, :ikey, :phash
            )
            """,
            {
                "uid": base.customer_1_id,
                "rid": base.restaurant_id,
                "status": status,
                "total": total,
                "sid": uuid4(),
                "ikey": uuid4(),
                "phash": phash,
            },
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint=constraint,
        )

    # F. Order items: quantity (1..99) and snapshot_price (1..10_000_000)
    for qty, price, constraint in [
        (0, 50000, "ck_order_items_quantity"),
        (100, 50000, "ck_order_items_quantity"),
        (1, 0, "ck_order_items_snapshot_price"),
        (1, 10_000_001, "ck_order_items_snapshot_price"),
    ]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO order_items (
                order_id, menu_item_id, quantity, snapshot_price, snapshot_name
            ) VALUES (:oid, :mid, :qty, :price, 'Món Check')
            """,
            {"oid": base.order_2_id, "mid": base.item_b_id, "qty": qty, "price": price},
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint=constraint,
        )


def test_check_constraints_history_reviews_and_tracking(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    # G. Order status history: rejected with NULL reason / whitespace reason rejected;
    #    rejected with valid reason allowed.
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO order_status_history (order_id, status, actor_id, reason)
        VALUES (:oid, 'rejected', :actor_id, NULL)
        """,
        {"oid": base.order_2_id, "actor_id": base.vendor_id},
        expected_sqlstate=SQLSTATE_CHECK,
        expected_constraint="ck_order_history_rejection_reason",
    )
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO order_status_history (order_id, status, actor_id, reason)
        VALUES (:oid, 'rejected', :actor_id, '   ')
        """,
        {"oid": base.order_2_id, "actor_id": base.vendor_id},
        expected_sqlstate=SQLSTATE_CHECK,
        expected_constraint="ck_order_history_reason",
    )
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO order_status_history (order_id, status, actor_id, reason)
                VALUES (:oid, 'rejected', :actor_id, 'Quán đã hết món')
                """
            ),
            {"oid": base.order_2_id, "actor_id": base.vendor_id},
        )
    assert _count_rows(engine, "order_status_history") == 1

    # H. Reviews: rating outside 1..5 (use purchased pair on order_2 to isolate CHECK)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO order_items (
                    order_id, menu_item_id, quantity, snapshot_price, snapshot_name
                ) VALUES (:oid, :mid, 1, 60000, 'Phở Bò Nạm')
                """
            ),
            {"oid": base.order_2_id, "mid": base.item_b_id},
        )
    for bad_rating in (0, 6):
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO reviews (order_id, menu_item_id, user_id, rating)
            VALUES (:oid, :mid, :uid, :rating)
            """,
            {
                "oid": base.order_2_id,
                "mid": base.item_b_id,
                "uid": base.customer_2_id,
                "rating": bad_rating,
            },
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_reviews_rating",
        )

    # I. Recommendation impressions: rank outside 1..5
    for bad_rank in (0, 6):
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO recommendation_impressions (request_id, menu_item_id, rank)
            VALUES (:req_id, :mid, :rank)
            """,
            {"req_id": base.rec_request_1_id, "mid": base.item_b_id, "rank": bad_rank},
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_rec_impressions_rank",
        )

    # J. Interaction events: type, feedback value rules, context rules
    now = datetime.now(UTC)

    # Invalid event_type (PostgreSQL may evaluate context or type CHECK first)
    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO interaction_events (
            event_id, user_id, session_id, event_type, occurred_at
        ) VALUES (:eid, :uid, :sid, 'purchase', :ts)
        """,
        {"eid": uuid4(), "uid": base.customer_1_id, "sid": base.session_1_id, "ts": now},
        expected_sqlstate=SQLSTATE_CHECK,
        expected_constraint={"ck_interaction_events_type", "ck_interaction_events_context"},
    )

    # Feedback value rules
    for event_type, value in [("feedback", 2), ("feedback", None), ("click", 1)]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO interaction_events (
                event_id, user_id, session_id, request_id, menu_item_id,
                event_type, value, occurred_at
            ) VALUES (:eid, :uid, :sid, :req_id, :mid, :etype, :val, :ts)
            """,
            {
                "eid": uuid4(),
                "uid": base.customer_1_id,
                "sid": base.session_1_id,
                "req_id": base.rec_request_1_id,
                "mid": base.item_a_id,
                "etype": event_type,
                "val": value,
                "ts": now,
            },
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_interaction_events_feedback",
        )

    # Context rules: missing request_id/menu_item_id or session event with request/item
    for event_type, req_id, mid in [
        ("impression", None, base.item_a_id),
        ("click", base.rec_request_1_id, None),
        ("session_start", base.rec_request_1_id, base.item_a_id),
    ]:
        _assert_pg_integrity_error(
            engine,
            """
            INSERT INTO interaction_events (
                event_id, user_id, session_id, request_id, menu_item_id,
                event_type, value, occurred_at
            ) VALUES (:eid, :uid, :sid, :req_id, :mid, :etype, NULL, :ts)
            """,
            {
                "eid": uuid4(),
                "uid": base.customer_1_id,
                "sid": base.session_1_id,
                "req_id": req_id,
                "mid": mid,
                "etype": event_type,
                "ts": now,
            },
            expected_sqlstate=SQLSTATE_CHECK,
            expected_constraint="ck_interaction_events_context",
        )

    # Positive controls: valid feedback (value=1) and valid session_start (NULL request/item)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO interaction_events (
                    event_id, user_id, session_id, request_id, menu_item_id,
                    event_type, value, occurred_at
                ) VALUES
                    (:eid1, :uid, :sid, :req_id, :mid, 'feedback', 1, :ts),
                    (:eid2, :uid, :sid, NULL, NULL, 'session_start', NULL, :ts)
                """
            ),
            {
                "eid1": uuid4(),
                "eid2": uuid4(),
                "uid": base.customer_1_id,
                "sid": base.session_1_id,
                "req_id": base.rec_request_1_id,
                "mid": base.item_a_id,
                "ts": now,
            },
        )
    assert _count_rows(engine, "interaction_events") == 3


# ---------------------------------------------------------------------------
# 9.5 NOT NULL Constraints
# ---------------------------------------------------------------------------


def test_not_null_constraints(postgres_migrated_db: PostgresTestDatabase) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    _assert_pg_integrity_error(
        engine,
        "INSERT INTO users (email, full_name, hashed_password) VALUES (NULL, 'No Email', 'hash')",
        {},
        expected_sqlstate=SQLSTATE_NOT_NULL,
        expected_column="email",
    )

    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO orders (
            user_id, restaurant_id, total, delivery_address,
            latitude, longitude, session_id, idempotency_key, payload_hash
        ) VALUES (
            :uid, :rid, 50000, 'Số 10 Tây Hồ, Hà Nội',
            21.05, 105.82, NULL, :ikey, :phash
        )
        """,
        {
            "uid": base.customer_1_id,
            "rid": base.restaurant_id,
            "ikey": uuid4(),
            "phash": VALID_PAYLOAD_HASH,
        },
        expected_sqlstate=SQLSTATE_NOT_NULL,
        expected_column="session_id",
    )

    _assert_pg_integrity_error(
        engine,
        """
        INSERT INTO orders (
            user_id, restaurant_id, total, delivery_address,
            latitude, longitude, session_id, idempotency_key, payload_hash
        ) VALUES (
            :uid, :rid, 50000, 'Số 10 Tây Hồ, Hà Nội',
            21.05, 105.82, :sid, NULL, :phash
        )
        """,
        {
            "uid": base.customer_1_id,
            "rid": base.restaurant_id,
            "sid": uuid4(),
            "phash": VALID_PAYLOAD_HASH,
        },
        expected_sqlstate=SQLSTATE_NOT_NULL,
        expected_column="idempotency_key",
    )


# ---------------------------------------------------------------------------
# 9.6 ON DELETE RESTRICT
# ---------------------------------------------------------------------------


def test_on_delete_restrict_constraints(postgres_migrated_db: PostgresTestDatabase) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    # User referenced by orders
    _assert_pg_integrity_error(
        engine,
        "DELETE FROM users WHERE id = :id",
        {"id": base.customer_1_id},
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
    )
    assert _count_rows(engine, "users") == 3

    # Restaurant referenced by orders and menu_items
    _assert_pg_integrity_error(
        engine,
        "DELETE FROM restaurants WHERE id = :id",
        {"id": base.restaurant_id},
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
    )
    assert _count_rows(engine, "restaurants") == 1

    # Order item referenced by review via composite FK
    _assert_pg_integrity_error(
        engine,
        "DELETE FROM order_items WHERE id = :id",
        {"id": base.order_item_1_id},
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        expected_constraint="fk_reviews_purchased_item",
    )
    assert _count_rows(engine, "order_items") == 1

    # Recommendation impression referenced by interaction event via composite FK
    _assert_pg_integrity_error(
        engine,
        "DELETE FROM recommendation_impressions WHERE id = :id",
        {"id": base.impression_1_id},
        expected_sqlstate=SQLSTATE_FOREIGN_KEY,
        expected_constraint="fk_interaction_events_impression",
    )
    assert _count_rows(engine, "recommendation_impressions") == 1


# ---------------------------------------------------------------------------
# 9.7 ON DELETE CASCADE (both CASCADE rules in migration 001)
# ---------------------------------------------------------------------------


def test_on_delete_cascade_constraints(postgres_migrated_db: PostgresTestDatabase) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    # A. User -> Preferences CASCADE (standalone user with only a preference)
    with engine.begin() as conn:
        temp_user_id = conn.execute(
            text(
                """
                INSERT INTO users (email, full_name, hashed_password)
                VALUES ('cascade-user@example.vn', 'Cascade User', 'hash')
                RETURNING id
                """
            )
        ).scalar_one()
        conn.execute(
            text("INSERT INTO preferences (user_id, regions) VALUES (:uid, '[\"Nam\"]'::json)"),
            {"uid": temp_user_id},
        )
        assert (
            conn.execute(
                text("SELECT COUNT(*) FROM preferences WHERE user_id = :uid"),
                {"uid": temp_user_id},
            ).scalar_one()
            == 1
        )
        conn.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": temp_user_id})
        assert (
            conn.execute(
                text("SELECT COUNT(*) FROM preferences WHERE user_id = :uid"),
                {"uid": temp_user_id},
            ).scalar_one()
            == 0
        )

    # B. Menu item -> Menu item ingredients CASCADE (ingredient row must remain)
    with engine.begin() as conn:
        temp_item_id = conn.execute(
            text(
                """
                INSERT INTO menu_items (restaurant_id, canonical_dish_id, name, price)
                VALUES (:rid, :did, 'Món Xóa Cascade', 40000)
                RETURNING id
                """
            ),
            {"rid": base.restaurant_id, "did": base.dish_id},
        ).scalar_one()
        conn.execute(
            text(
                """
                INSERT INTO menu_item_ingredients (menu_item_id, ingredient_id)
                VALUES (:mid, :iid)
                """
            ),
            {"mid": temp_item_id, "iid": base.ingredient_id},
        )
        conn.execute(text("DELETE FROM menu_items WHERE id = :mid"), {"mid": temp_item_id})
        assert (
            conn.execute(
                text("SELECT COUNT(*) FROM menu_item_ingredients WHERE menu_item_id = :mid"),
                {"mid": temp_item_id},
            ).scalar_one()
            == 0
        )
        assert (
            conn.execute(
                text("SELECT COUNT(*) FROM ingredients WHERE id = :iid"),
                {"iid": base.ingredient_id},
            ).scalar_one()
            == 1
        )


# ---------------------------------------------------------------------------
# 9.8 Transaction rollback and connection recovery
# ---------------------------------------------------------------------------


def test_transaction_rollback_and_connection_recovery(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    engine = postgres_migrated_db.engine
    base = _seed_baseline(engine)

    with engine.connect() as conn:
        tx = conn.begin()
        try:
            # 1. Valid insert inside transaction
            conn.execute(
                text("INSERT INTO ingredients (name) VALUES (:name)"),
                {"name": "hành lá"},
            )
            # 2. Intentional constraint violation in the same transaction
            with pytest.raises(IntegrityError) as exc_info:
                conn.execute(
                    text(
                        """
                        INSERT INTO users (email, full_name, hashed_password)
                        VALUES (:email, 'Rollback Trigger', 'hash')
                        """
                    ),
                    {"email": "customer1@example.vn"},
                )
            assert getattr(exc_info.value.orig, "pgcode", None) == SQLSTATE_UNIQUE
            assert (
                getattr(getattr(exc_info.value.orig, "diag", None), "constraint_name", None)
                == "uq_users_email"
            )
        finally:
            tx.rollback()

        # Same connection must recover cleanly after rollback
        remaining_ing = conn.execute(
            text("SELECT COUNT(*) FROM ingredients WHERE name = :name"),
            {"name": "hành lá"},
        ).scalar_one()
        assert remaining_ing == 0

    # Fresh connection confirms atomicity and baseline preservation
    with engine.connect() as verify_conn:
        assert (
            verify_conn.execute(
                text("SELECT COUNT(*) FROM ingredients WHERE name = :name"),
                {"name": "hành lá"},
            ).scalar_one()
            == 0
        )
        assert (
            verify_conn.execute(
                text("SELECT COUNT(*) FROM users WHERE id = :id"),
                {"id": base.customer_1_id},
            ).scalar_one()
            == 1
        )
