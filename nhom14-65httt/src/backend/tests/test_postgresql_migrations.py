"""Opt-in integration tests verifying Alembic migrations on real PostgreSQL 16."""

from __future__ import annotations

from hashlib import sha256
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

import app.database as app_database
from alembic import command
from app.ai.evaluation_models import BlindEvaluation  # noqa: F401
from app.config import settings
from app.database import Base
from app.main import app
from app.menu.models import CanonicalDish, Ingredient, MenuItem, MenuItemIngredient
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.preferences.models import Preference
from app.recipes.models import Recipe, RecipeAIUsage, RecipeSearchDaily  # noqa: F401
from app.restaurants.models import Restaurant, RestaurantMembership
from app.reviews.models import Review
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
from app.users.models import User, UserRole
from tests.conftest import ALEMBIC_INI_PATH, run_alembic_on_postgres_test_db
from tests.postgres_test_support import (
    EXPECTED_MAJOR_VERSION,
    OPT_IN_ENV_VAR,
    PostgresTestDatabase,
    is_postgres_tests_enabled,
)

pytestmark = [
    pytest.mark.postgresql,
    pytest.mark.skipif(
        not is_postgres_tests_enabled(),
        reason=f"Set {OPT_IN_ENV_VAR}=1 to run PostgreSQL migration integration tests.",
    ),
]

EXPECTED_OLTP_TABLES = frozenset(
    {
        "blind_evaluations",
        "cooking_recipes",
        "recipe_search_daily",
        "recipe_ai_usage",
        "users",
        "preferences",
        "restaurants",
        "restaurant_memberships",
        "canonical_dishes",
        "ingredients",
        "menu_items",
        "menu_item_ingredients",
        "orders",
        "order_items",
        "order_status_history",
        "reviews",
        "review_analyses",
        "review_aspects",
        "recommendation_requests",
        "recommendation_impressions",
        "interaction_events",
    }
)
EXPECTED_HEAD_REVISION = "010"
EXPECTED_REVISION_003_VIEWS = frozenset(
    {
        "fact_order_item",
        "fact_rec_impression",
        "fact_session",
    }
)
EXPECTED_BI_DIMENSION_VIEWS = frozenset(
    {
        "dim_date",
        "dim_user",
        "dim_restaurant",
        "dim_dish",
    }
)
EXPECTED_BI_FACT_VIEWS = frozenset(
    {
        "fact_order_item",
        "fact_rec_impression",
        "fact_session",
        "fact_review",
        "fact_review_aspect",
    }
)
EXPECTED_BI_VIEWS = EXPECTED_BI_DIMENSION_VIEWS | EXPECTED_BI_FACT_VIEWS
EXPECTED_BI_VIEW_REQUIRED_COLUMNS: dict[str, frozenset[str]] = {
    "dim_date": frozenset(
        {
            "date_key",
            "full_date",
            "day_of_month",
            "month",
            "quarter",
            "year",
            "iso_weekday",
            "is_weekend",
        }
    ),
    "dim_user": frozenset({"user_id", "role", "signup_date_key", "has_preference", "is_simulated"}),
    "dim_restaurant": frozenset(
        {
            "restaurant_id",
            "restaurant_name",
            "status",
            "accepting_orders",
            "delivery_radius_km",
            "is_simulated",
        }
    ),
    "dim_dish": frozenset(
        {
            "menu_item_id",
            "restaurant_id",
            "menu_item_name",
            "current_price",
            "canonical_dish_id",
            "region",
            "is_simulated",
        }
    ),
    "fact_order_item": frozenset(
        {
            "fact_id",
            "order_id",
            "menu_item_id",
            "user_id",
            "restaurant_id",
            "order_date_key",
            "line_total",
            "is_valid_order",
            "is_completed",
            "is_rec_attributed",
            "attributed_impression_id",
            "is_attribution_simulated",
            "is_completion_eligible",
            "is_simulated",
        }
    ),
    "fact_rec_impression": frozenset(
        {
            "fact_id",
            "request_id",
            "menu_item_id",
            "user_id",
            "rank",
            "displayed_at",
            "request_date_key",
            "was_clicked",
            "was_added_to_cart",
            "is_simulated",
        }
    ),
    "fact_session": frozenset(
        {
            "session_id",
            "user_id",
            "has_rec_impression",
            "has_rec_click",
            "has_add_to_cart",
            "has_valid_order",
            "has_attributed_order",
            "is_observation_complete",
            "order_count",
            "is_simulated",
        }
    ),
    "fact_review_aspect": frozenset(
        {
            "review_id",
            "aspect",
            "sentiment",
            "source",
            "menu_item_id",
            "restaurant_id",
            "rating",
            "review_date_key",
            "is_simulated",
        }
    ),
    "fact_review": frozenset(
        {
            "fact_id",
            "order_id",
            "menu_item_id",
            "restaurant_id",
            "user_id",
            "rating",
            "review_date_key",
            "is_simulated",
        }
    ),
}
BI_VIEW_SAMPLE_QUERIES: dict[str, str] = {
    "dim_date": "SELECT * FROM dim_date LIMIT 5",
    "dim_user": "SELECT * FROM dim_user LIMIT 5",
    "dim_restaurant": "SELECT * FROM dim_restaurant LIMIT 5",
    "dim_dish": "SELECT * FROM dim_dish LIMIT 5",
    "fact_order_item": "SELECT * FROM fact_order_item LIMIT 5",
    "fact_rec_impression": "SELECT * FROM fact_rec_impression LIMIT 5",
    "fact_session": "SELECT * FROM fact_session LIMIT 5",
    "fact_review": "SELECT * FROM fact_review LIMIT 5",
    "fact_review_aspect": "SELECT * FROM fact_review_aspect LIMIT 5",
}
BIGINT_ORDER_TOTAL = 3_000_000_000  # Exceeds 32-bit signed INTEGER max (2_147_483_647)


def _normalize_ondelete(value: str | None) -> str:
    return (value or "NO ACTION").upper()


def _insert_representative_records(session: Session) -> dict[str, object]:
    """Insert minimal FK-linked records using PostgreSQL-generated PKs and defaults."""
    customer = User(
        email="customer-pg@example.vn",
        full_name="Khách Hàng PG",
        hashed_password="not-a-real-password-hash",
    )
    vendor = User(
        email="vendor-pg@example.vn",
        full_name="Chủ Quán PG",
        hashed_password="not-a-real-password-hash",
        role=UserRole.VENDOR,
    )
    restaurant = Restaurant(
        name="Quán Vị Việt PG",
        address="Số 10 Đường Láng, Hà Nội",
        latitude=21.0285,
        longitude=105.8542,
    )
    dish = CanonicalDish(
        name="Phở Bò Tái PG",
        region="Bắc",
        method="nước",
        ingredients=["thịt bò", "bánh phở"],
        labels=["Truyền thống"],
    )
    ingredient = Ingredient(name="thịt bò")
    session.add_all([customer, vendor, restaurant, dish, ingredient])
    session.flush()

    menu_item = MenuItem(
        restaurant_id=restaurant.id,
        canonical_dish_id=dish.id,
        name="Phở Bò Đặc Biệt",
        price=65000,
    )
    membership = RestaurantMembership(user_id=vendor.id, restaurant_id=restaurant.id)
    preference = Preference(
        user_id=customer.id,
        regions=["Bắc", "Trung"],
        liked_ingredients=["thịt bò"],
    )
    session.add_all([menu_item, membership, preference])
    session.flush()

    link = MenuItemIngredient(menu_item_id=menu_item.id, ingredient_id=ingredient.id)
    session_uuid = uuid4()
    idempotency_uuid = uuid4()
    payload_hash = sha256(b"pg-migration-order-payload").hexdigest()
    order = Order(
        user_id=customer.id,
        restaurant_id=restaurant.id,
        status=OrderStatus.COMPLETED,
        total=BIGINT_ORDER_TOTAL,
        delivery_address="Số 25 Xuân Thủy, Cầu Giấy, Hà Nội",
        latitude=21.0369,
        longitude=105.7826,
        session_id=session_uuid,
        idempotency_key=idempotency_uuid,
        payload_hash=payload_hash,
        items=[
            OrderItem(
                menu_item_id=menu_item.id,
                quantity=2,
                snapshot_name="Phở Bò Đặc Biệt",
                snapshot_price=65000,
            )
        ],
    )
    session.add_all([link, order])
    session.flush()

    history = OrderStatusHistory(
        order_id=order.id,
        status=OrderStatus.COMPLETED,
        actor_id=vendor.id,
    )
    rec_request = RecommendationRequest(
        user_id=customer.id,
        session_id=session_uuid,
        algorithm_version="content_v1",
    )
    session.add_all([history, rec_request])
    session.flush()

    impression = RecommendationImpression(
        request_id=rec_request.id,
        menu_item_id=menu_item.id,
        rank=1,
    )
    session.add(impression)
    session.flush()

    review = Review(
        order_id=order.id,
        menu_item_id=menu_item.id,
        user_id=customer.id,
        rating=5,
    )
    event_uuid = uuid4()
    interaction = InteractionEvent(
        event_id=event_uuid,
        user_id=customer.id,
        session_id=session_uuid,
        request_id=rec_request.id,
        menu_item_id=menu_item.id,
        event_type=EventType.IMPRESSION,
        occurred_at=rec_request.created_at,
    )
    session.add_all([review, interaction])
    session.commit()

    return {
        "customer_id": customer.id,
        "vendor_id": vendor.id,
        "order_id": order.id,
        "review_id": review.id,
        "session_id": session_uuid,
        "idempotency_key": idempotency_uuid,
        "rec_request_id": rec_request.id,
        "event_id": event_uuid,
    }


def test_postgresql_upgrade_creates_all_fifteen_tables_and_revision(
    postgres_test_db: PostgresTestDatabase,
) -> None:
    with postgres_test_db.engine.connect() as conn:
        assert conn.execute(text("SELECT current_database()")).scalar_one() == postgres_test_db.name
        version_num = int(str(conn.execute(text("SHOW server_version_num")).scalar_one()))
        assert version_num // 10000 == EXPECTED_MAJOR_VERSION

    assert inspect(postgres_test_db.engine).get_table_names(schema="public") == []

    script = ScriptDirectory.from_config(Config(str(ALEMBIC_INI_PATH)))
    assert script.get_heads() == [EXPECTED_HEAD_REVISION]

    run_alembic_on_postgres_test_db(
        postgres_test_db,
        lambda cfg: command.upgrade(cfg, "head"),
    )

    inspector = inspect(postgres_test_db.engine)
    actual_tables = set(inspector.get_table_names(schema="public"))
    assert actual_tables == EXPECTED_OLTP_TABLES | {"alembic_version"}
    assert set(Base.metadata.tables) == EXPECTED_OLTP_TABLES
    assert set(inspector.get_view_names(schema="public")) == EXPECTED_BI_VIEWS
    assert inspector.get_materialized_view_names(schema="public") == []

    with postgres_test_db.engine.connect() as conn:
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == EXPECTED_HEAD_REVISION


def test_postgresql_bi_views_inventory_columns_and_queryability(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    inspector = inspect(postgres_migrated_db.engine)
    assert set(inspector.get_view_names(schema="public")) == EXPECTED_BI_VIEWS
    assert inspector.get_materialized_view_names(schema="public") == []

    for view_name, required_columns in EXPECTED_BI_VIEW_REQUIRED_COLUMNS.items():
        actual_columns = {col["name"] for col in inspector.get_columns(view_name, schema="public")}
        assert required_columns <= actual_columns, (
            f"Missing required columns on BI view {view_name}: "
            f"{sorted(required_columns - actual_columns)}"
        )

    dim_user_columns = {col["name"] for col in inspector.get_columns("dim_user", schema="public")}
    assert not ({"email", "full_name", "hashed_password"} & dim_user_columns)

    # Empty OLTP DB: all 8 BI views execute cleanly; dim_date is populated via generate_series.
    with postgres_migrated_db.engine.connect() as conn:
        for view_name, query in BI_VIEW_SAMPLE_QUERIES.items():
            rows = conn.execute(text(query)).mappings().all()
            if view_name == "dim_date":
                assert len(rows) == 5
            else:
                assert rows == []

    with Session(postgres_migrated_db.engine) as session:
        _insert_representative_records(session)

    with postgres_migrated_db.engine.connect() as conn:
        for view_name, query in BI_VIEW_SAMPLE_QUERIES.items():
            rows = conn.execute(text(query)).mappings().all()
            assert len(rows) >= 1, f"Expected populated rows from BI view {view_name}"


def test_postgresql_migrated_schema_matches_sqlalchemy_metadata(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    inspector = inspect(postgres_migrated_db.engine)
    assert set(Base.metadata.tables) == EXPECTED_OLTP_TABLES

    for table_name, table in Base.metadata.tables.items():
        # Columns and nullability
        actual_cols = {
            col["name"]: bool(col["nullable"])
            for col in inspector.get_columns(table_name, schema="public")
        }
        expected_cols = {col.name: bool(col.nullable) for col in table.columns}
        assert actual_cols == expected_cols, f"Column mismatch on {table_name}"

        # Primary key columns and order
        actual_pk = inspector.get_pk_constraint(table_name, schema="public")["constrained_columns"]
        expected_pk = list(table.primary_key.columns.keys())
        assert actual_pk == expected_pk, f"Primary key mismatch on {table_name}"

        # Unique constraints (names and column order)
        actual_unique = {
            (c["name"], tuple(c["column_names"]))
            for c in inspector.get_unique_constraints(table_name, schema="public")
        }
        expected_unique = {
            (c.name, tuple(c.columns.keys()))
            for c in table.constraints
            if isinstance(c, sa.UniqueConstraint)
        }
        assert actual_unique == expected_unique, f"Unique constraint mismatch on {table_name}"

        # Explicit indexes (exclude PostgreSQL constraint-backed duplicate indexes only)
        actual_indexes = {
            (idx["name"], tuple(idx["column_names"]), bool(idx["unique"]))
            for idx in inspector.get_indexes(table_name, schema="public")
            if not idx.get("duplicates_constraint")
        }
        expected_indexes = {
            (idx.name, tuple(col.name for col in idx.columns), bool(idx.unique))
            for idx in table.indexes
        }
        assert actual_indexes == expected_indexes, f"Index mismatch on {table_name}"

        # Foreign keys (including composite FKs), referenced columns & order, ON DELETE
        actual_fks = {
            (
                tuple(fk["constrained_columns"]),
                fk["referred_table"],
                tuple(fk["referred_columns"]),
                _normalize_ondelete(fk["options"].get("ondelete")),
            )
            for fk in inspector.get_foreign_keys(table_name, schema="public")
        }
        expected_fks = {
            (
                tuple(fk.columns.keys()),
                fk.referred_table.name,
                tuple(elem.column.name for elem in fk.elements),
                _normalize_ondelete(fk.ondelete),
            )
            for fk in table.foreign_key_constraints
        }
        assert actual_fks == expected_fks, f"Foreign key mismatch on {table_name}"

        # Check constraint names (runtime CHECK semantics tested separately in Commit 29)
        actual_checks = {
            ck["name"] for ck in inspector.get_check_constraints(table_name, schema="public")
        }
        expected_checks = {
            ck.name for ck in table.constraints if isinstance(ck, sa.CheckConstraint)
        }
        assert actual_checks == expected_checks, f"Check constraint mismatch on {table_name}"


def test_alembic_check_reports_no_drift_on_migrated_postgresql(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    run_alembic_on_postgres_test_db(postgres_migrated_db, command.check)


def test_alembic_check_detects_intentional_drift_on_postgresql(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    with postgres_migrated_db.engine.begin() as conn:
        conn.execute(text("ALTER TABLE users ADD COLUMN unexpected_column VARCHAR(40)"))

    with pytest.raises(CommandError) as exc_info:
        run_alembic_on_postgres_test_db(postgres_migrated_db, command.check)

    message = str(exc_info.value)
    assert "unexpected_column" in message
    assert "users" in message


def test_orm_persistence_and_postgresql_types_on_migrated_schema(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    with Session(postgres_migrated_db.engine) as write_session:
        ids = _insert_representative_records(write_session)

    with Session(postgres_migrated_db.engine) as read_session:
        customer = read_session.get(User, ids["customer_id"])
        assert customer is not None
        assert isinstance(customer.id, int) and customer.id >= 1
        assert customer.role == UserRole.CUSTOMER
        assert customer.is_simulated is False
        assert customer.created_at.tzinfo is not None

        preference = read_session.get(Preference, ids["customer_id"])
        assert preference is not None
        assert preference.regions == ["Bắc", "Trung"]
        assert preference.liked_ingredients == ["thịt bò"]
        assert preference.avoided_ingredients == []
        assert preference.spice_level == 0
        assert preference.exploration_level == 1

        order = read_session.get(Order, ids["order_id"])
        assert order is not None
        assert order.total == BIGINT_ORDER_TOTAL
        assert isinstance(order.session_id, UUID)
        assert order.session_id == ids["session_id"]
        assert order.idempotency_key == ids["idempotency_key"]
        assert order.created_at.tzinfo is not None
        assert len(order.items) == 1
        assert len(order.history) == 1

        review = read_session.get(Review, ids["review_id"])
        assert review is not None
        assert review.comment == ""
        assert review.order_item.snapshot_name == "Phở Bò Đặc Biệt"

        rec_request = read_session.get(RecommendationRequest, ids["rec_request_id"])
        assert rec_request is not None
        assert isinstance(rec_request.id, UUID)

        event = read_session.get(InteractionEvent, ids["event_id"])
        assert event is not None
        assert event.request is not None
        assert event.request.user_id == ids["customer_id"]
        assert event.occurred_at.tzinfo is not None
        assert event.received_at.tzinfo is not None


def test_repeated_upgrade_head_preserves_existing_data(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    with Session(postgres_migrated_db.engine) as session:
        ids = _insert_representative_records(session)

    run_alembic_on_postgres_test_db(
        postgres_migrated_db,
        lambda cfg: command.upgrade(cfg, "head"),
    )

    with postgres_migrated_db.engine.connect() as conn:
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == EXPECTED_HEAD_REVISION
    assert set(inspect(postgres_migrated_db.engine).get_view_names(schema="public")) == (
        EXPECTED_BI_VIEWS
    )

    with Session(postgres_migrated_db.engine) as session:
        assert session.query(User).count() == 2
        assert session.query(Preference).count() == 1
        assert session.query(Order).count() == 1
        assert session.query(Review).count() == 1
        assert session.get(Order, ids["order_id"]).total == BIGINT_ORDER_TOTAL

    run_alembic_on_postgres_test_db(postgres_migrated_db, command.check)


def test_downgrade_base_and_reupgrade_round_trip_on_postgresql(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    with Session(postgres_migrated_db.engine) as session:
        _insert_representative_records(session)

    # Step 1: Downgrade head -> 003 restores the three original views.
    run_alembic_on_postgres_test_db(
        postgres_migrated_db,
        lambda cfg: command.downgrade(cfg, "003"),
    )
    inspector = inspect(postgres_migrated_db.engine)
    assert set(inspector.get_view_names(schema="public")) == EXPECTED_REVISION_003_VIEWS
    with postgres_migrated_db.engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "003"

    # Step 2: Downgrade to base drops all OLTP tables and BI views.
    run_alembic_on_postgres_test_db(
        postgres_migrated_db,
        lambda cfg: command.downgrade(cfg, "base"),
    )

    inspector = inspect(postgres_migrated_db.engine)
    assert set(inspector.get_table_names(schema="public")) == {"alembic_version"}
    assert inspector.get_view_names(schema="public") == []

    with postgres_migrated_db.engine.connect() as conn:
        version_rows = conn.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar_one()
        remaining_sequences = (
            conn.execute(
                text(
                    "SELECT sequence_name FROM information_schema.sequences "
                    "WHERE sequence_schema = 'public'"
                )
            )
            .scalars()
            .all()
        )
    assert version_rows == 0
    assert remaining_sequences == []

    # Step 3: Re-upgrade to head restores all tables and 8 queryable BI views.
    run_alembic_on_postgres_test_db(
        postgres_migrated_db,
        lambda cfg: command.upgrade(cfg, "head"),
    )

    inspector = inspect(postgres_migrated_db.engine)
    assert set(inspector.get_table_names(schema="public")) == EXPECTED_OLTP_TABLES | {
        "alembic_version"
    }
    assert set(inspector.get_view_names(schema="public")) == EXPECTED_BI_VIEWS

    with postgres_migrated_db.engine.connect() as conn:
        assert (
            conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == EXPECTED_HEAD_REVISION
        )
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM orders")).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM reviews")).scalar_one() == 0
        assert len(conn.execute(text(BI_VIEW_SAMPLE_QUERIES["dim_date"])).all()) == 5
        assert conn.execute(text(BI_VIEW_SAMPLE_QUERIES["fact_order_item"])).all() == []
        assert conn.execute(text(BI_VIEW_SAMPLE_QUERIES["fact_review"])).all() == []

    run_alembic_on_postgres_test_db(postgres_migrated_db, command.check)


def test_alembic_helper_restores_settings_and_preserves_app_isolation(
    postgres_migrated_db: PostgresTestDatabase,
) -> None:
    original_database_url = settings.DATABASE_URL
    original_engine = app_database.engine
    original_session_local = app_database.SessionLocal
    original_overrides = dict(app.dependency_overrides)

    run_alembic_on_postgres_test_db(postgres_migrated_db, command.check)

    assert settings.DATABASE_URL == original_database_url
    assert app_database.engine is original_engine
    assert app_database.SessionLocal is original_session_local
    assert dict(app.dependency_overrides) == original_overrides

    def failing_action(_cfg: Config) -> None:
        raise RuntimeError("simulated alembic failure")

    with pytest.raises(RuntimeError, match="simulated alembic failure"):
        run_alembic_on_postgres_test_db(postgres_migrated_db, failing_action)

    assert settings.DATABASE_URL == original_database_url
    assert app_database.engine is original_engine
    assert app_database.SessionLocal is original_session_local
    assert dict(app.dependency_overrides) == original_overrides
