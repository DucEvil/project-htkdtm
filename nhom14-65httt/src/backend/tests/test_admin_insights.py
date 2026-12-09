"""API admin: danh sách người dùng và báo cáo chất lượng dữ liệu BI."""

import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.admin import service as admin_service
from app.auth.utils import create_token
from app.exceptions import AppError
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory
from app.users.models import User, UserRole

USERS = "/api/v1/admin/users"
QUALITY = "/api/v1/admin/data-quality"


def auth(uid):
    return {"Authorization": "Bearer " + create_token(uid, "access")}


@pytest.mark.parametrize("path", [USERS, QUALITY])
@pytest.mark.parametrize("uid,status", [(None, 401), (1, 403), (2, 403)])
def test_admin_only(restaurant_api, path, uid, status):
    client, _ = restaurant_api
    headers = {} if uid is None else auth(uid)
    assert client.get(path, headers=headers).status_code == status


def test_users_list_counts_filter_and_search(restaurant_api):
    client, _ = restaurant_api
    response = client.get(USERS, headers=auth(3))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["total"] == 7
    assert body["role_counts"] == {"customer": 1, "vendor": 5, "admin": 1}
    assert [u["id"] for u in body["items"]] == [7, 6, 5, 4, 3, 2, 1]
    vendor = next(u for u in body["items"] if u["id"] == 2)
    assert vendor["restaurant_count"] == 1 and vendor["order_count"] == 0
    assert "hashed_password" not in vendor

    vendors = client.get(USERS, params={"role": "vendor", "limit": 2}, headers=auth(3)).json()
    assert vendors["total"] == 5 and len(vendors["items"]) == 2
    assert {u["role"] for u in vendors["items"]} == {"vendor"}

    found = client.get(USERS, params={"q": "CUSTOMER1@"}, headers=auth(3)).json()
    assert [u["id"] for u in found["items"]] == [1]


@pytest.mark.parametrize("params", [{"role": "root"}, {"limit": 0}, {"q": "x" * 101}])
def test_users_rejects_invalid_query(restaurant_api, params):
    client, _ = restaurant_api
    assert client.get(USERS, params=params, headers=auth(3)).status_code == 422


def test_data_quality_report(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        db.add(
            Order(
                id=1,
                user_id=1,
                restaurant_id=1,
                status=OrderStatus.COMPLETED,
                total=99000,  # khác 2 × 40.000 → lỗi chất lượng
                delivery_address="Hà Nội",
                latitude=21,
                longitude=105,
                session_id=uuid4(),
                idempotency_key=uuid4(),
                payload_hash="a" * 64,
            )
        )
        db.flush()
        db.add(
            OrderItem(
                order_id=1, menu_item_id=1, quantity=2, snapshot_price=40000, snapshot_name="Món"
            )
        )
        db.add(OrderStatusHistory(order_id=1, status=OrderStatus.COMPLETED, actor_id=1))
        db.commit()

    response = client.get(QUALITY, headers=auth(3))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["passed"] is False
    checks = {c["name"]: c for c in body["quality_checks"]}
    assert checks["order_total_mismatch"] == {
        "name": "order_total_mismatch",
        "description": checks["order_total_mismatch"]["description"],
        "severity": "error",
        "violations": 1,
        "passed": False,
    }
    assert checks["attribution_consistency"]["passed"] is True
    reconciliation = {c["name"]: c for c in body["reconciliation"]}
    assert reconciliation["order_items"]["passed"] is True
    assert reconciliation["completed_revenue"] == {
        "name": "completed_revenue",
        "description": reconciliation["completed_revenue"]["description"],
        "source": 99000.0,
        "fact": 80000.0,
        "passed": False,
    }
    kpis = {k["name"]: k["value"] for k in body["kpis"]}
    assert kpis["completion_rate"] == 1.0
    assert kpis["rec_ctr"] is None
    assert body["include_simulated"] is False


def test_data_quality_include_simulated(menu_api):
    client, engine = menu_api
    with Session(engine) as db:
        db.add(
            Order(
                id=1,
                user_id=1,
                restaurant_id=1,
                status=OrderStatus.COMPLETED,
                total=80000,
                delivery_address="Địa chỉ mô phỏng",
                latitude=21,
                longitude=105,
                session_id=uuid4(),
                idempotency_key=uuid4(),
                payload_hash="b" * 64,
                is_simulated=True,
            )
        )
        db.flush()
        db.add(
            OrderItem(
                order_id=1, menu_item_id=1, quantity=2, snapshot_price=40000, snapshot_name="Món"
            )
        )
        db.add(OrderStatusHistory(order_id=1, status=OrderStatus.COMPLETED, actor_id=1))
        db.commit()

    default = client.get(QUALITY, headers=auth(3)).json()
    assert default["include_simulated"] is False
    assert {k["name"]: k["value"] for k in default["kpis"]}["completed_revenue"] == 0
    body = client.get(QUALITY, params={"include_simulated": "true"}, headers=auth(3)).json()
    assert body["include_simulated"] is True
    assert {k["name"]: k["value"] for k in body["kpis"]}["completed_revenue"] == 80000


# ---------------------------------------------------------------------------
# BIZ-07: Admin User Search Validation and Literal Matching
# ---------------------------------------------------------------------------

EXPECTED_SEARCH_ROLE_COUNTS = {"customer": 11, "vendor": 7, "admin": 2}
EXPECTED_SEARCH_TOTAL_USERS = 20


@pytest.fixture
def search_users_api(restaurant_api):
    """Extend restaurant_api (7 baseline users) with 13 synthetic users for literal search tests."""
    client, engine = restaurant_api
    synthetic_specs = [
        (101, "user_name@example.vn", "Alpha Control", UserRole.CUSTOMER),
        (102, "userxname@example.vn", "Beta Control", UserRole.CUSTOMER),
        (103, "username@example.vn", "Gamma Control", UserRole.CUSTOMER),
        (104, "demo%test@example.vn", "Delta Name", UserRole.CUSTOMER),
        (105, "demoxxtest@example.vn", "Epsilon Name", UserRole.CUSTOMER),
        (106, "slash@example.vn", "Path A/B 50% Done", UserRole.CUSTOMER),
        (107, "backslash@example.vn", "Dir C\\D_End", UserRole.CUSTOMER),
        (108, "combo@example.vn", "Tag A%_B/C\\D", UserRole.CUSTOMER),
        (109, "nguyen.van@example.vn", "Nguyen Van An", UserRole.CUSTOMER),
        (110, "vendor_shared_tag@example.vn", "Vendor One", UserRole.VENDOR),
        (111, "vendor.two@example.vn", "Vendor shared_tag Name", UserRole.VENDOR),
        (112, "admin.shared@example.vn", "Admin shared_tag Role", UserRole.ADMIN),
        (113, "cust.shared@example.vn", "Customer shared_tag Phở", UserRole.CUSTOMER),
    ]
    with Session(engine) as db:
        db.add_all(
            [
                User(
                    id=uid,
                    email=email,
                    full_name=full_name,
                    role=role,
                    hashed_password="synthetic_fixture_hash",
                    is_simulated=False,
                )
                for uid, email, full_name, role in synthetic_specs
            ]
        )
        db.commit()
    return client, engine


@pytest.mark.parametrize(
    ("query", "expected_ids"),
    [
        ("%", [108, 106, 104]),
        ("_", [113, 112, 111, 110, 108, 107, 101]),
        ("user_name", [101]),
        ("demo%test", [104]),
        ("/", [108, 106]),
        ("\\", [108, 107]),
        ("a/b 50%", [106]),
        ("c\\d_end", [107]),
        ("A%_B", [108]),
        ("no_such_literal_match", []),
        ("' OR 1=1 --", []),
    ],
)
def test_users_search_treats_wildcards_and_escape_chars_as_literals(
    search_users_api, query, expected_ids
):
    client, _ = search_users_api
    response = client.get(USERS, params={"q": query, "limit": 50}, headers=auth(3))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert [u["id"] for u in body["items"]] == expected_ids
    assert body["total"] == len(expected_ids)
    assert body["role_counts"] == EXPECTED_SEARCH_ROLE_COUNTS
    for user in body["items"]:
        assert set(user) == {
            "id",
            "email",
            "full_name",
            "role",
            "is_simulated",
            "created_at",
            "restaurant_count",
            "order_count",
        }
        assert "hashed_password" not in user


@pytest.mark.parametrize(
    ("query", "expected_ids"),
    [
        ("  USER_NAME@EXAMPLE.VN  ", [101]),
        ("  nGuYeN vAn  ", [109]),
        ("Nguyen Van", [109]),
        ("Nguyen  Van", []),  # internal whitespace is preserved, not collapsed
        ("phở", [113]),
    ],
)
def test_users_search_case_whitespace_internal_space_and_vietnamese(
    search_users_api, query, expected_ids
):
    client, _ = search_users_api
    response = client.get(USERS, params={"q": query, "limit": 50}, headers=auth(3))
    assert response.status_code == 200, response.text
    body = response.json()
    assert [u["id"] for u in body["items"]] == expected_ids
    assert body["total"] == len(expected_ids)
    assert body["role_counts"] == EXPECTED_SEARCH_ROLE_COUNTS


@pytest.mark.parametrize("blank_q", [None, "", "   ", "\t  \n "])
def test_users_blank_and_whitespace_only_query_skips_like_predicate(search_users_api, blank_q):
    client, engine = search_users_api
    baseline = client.get(USERS, params={"limit": 50}, headers=auth(3)).json()
    assert baseline["total"] == EXPECTED_SEARCH_TOTAL_USERS

    captured_sql: list[str] = []

    def _capture(_conn, _cursor, statement, _params, _context, _many):
        captured_sql.append(statement)

    params = {"limit": 50} if blank_q is None else {"q": blank_q, "limit": 50}
    event.listen(engine, "before_cursor_execute", _capture)
    try:
        response = client.get(USERS, params=params, headers=auth(3))
    finally:
        event.remove(engine, "before_cursor_execute", _capture)

    assert response.status_code == 200, response.text
    assert response.json() == baseline
    assert not any("LIKE" in sql.upper() for sql in captured_sql)


def test_users_search_combines_with_role_filter_and_pagination_consistently(search_users_api):
    client, _ = search_users_api

    # Combined role + literal search matching both email (110) and full_name (111)
    vendor_resp = client.get(USERS, params={"q": "shared_tag", "role": "vendor"}, headers=auth(3))
    assert vendor_resp.status_code == 200, vendor_resp.text
    vendor_body = vendor_resp.json()
    assert [u["id"] for u in vendor_body["items"]] == [111, 110]
    assert vendor_body["total"] == 2
    assert {u["role"] for u in vendor_body["items"]} == {"vendor"}
    assert vendor_body["role_counts"] == EXPECTED_SEARCH_ROLE_COUNTS

    # Pagination across all 4 matches [113, 112, 111, 110] with limit=2
    page1 = client.get(
        USERS, params={"q": "shared_tag", "offset": 0, "limit": 2}, headers=auth(3)
    ).json()
    page2 = client.get(
        USERS, params={"q": "shared_tag", "offset": 2, "limit": 2}, headers=auth(3)
    ).json()
    page3 = client.get(
        USERS, params={"q": "shared_tag", "offset": 4, "limit": 2}, headers=auth(3)
    ).json()

    assert [u["id"] for u in page1["items"]] == [113, 112]
    assert [u["id"] for u in page2["items"]] == [111, 110]
    assert page3["items"] == []
    for offset_val, page in ((0, page1), (2, page2), (4, page3)):
        assert page["total"] == 4
        assert page["offset"] == offset_val
        assert page["limit"] == 2
        assert page["role_counts"] == EXPECTED_SEARCH_ROLE_COUNTS

    # Per-user counts remain identical between unfiltered and filtered queries
    unfiltered = client.get(USERS, params={"limit": 50}, headers=auth(3)).json()
    filtered_v2 = client.get(USERS, params={"q": "vendor2"}, headers=auth(3)).json()
    v2_all = next(u for u in unfiltered["items"] if u["id"] == 2)
    v2_one = next(u for u in filtered_v2["items"] if u["id"] == 2)
    assert v2_one["restaurant_count"] == v2_all["restaurant_count"] == 1
    assert v2_one["order_count"] == v2_all["order_count"] == 0


def test_users_search_validation_boundaries(search_users_api):
    client, _ = search_users_api

    ok_resp = client.get(USERS, params={"q": "a" * 100}, headers=auth(3))
    assert ok_resp.status_code == 200
    assert ok_resp.json()["total"] == 0

    # 101 whitespace characters must still fail raw max_length=100 validation
    blank_too_long = client.get(USERS, params={"q": " " * 101}, headers=auth(3))
    assert blank_too_long.status_code == 422
    err = blank_too_long.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert any("q" in str(item.get("field", "")) for item in err["details"])

    assert client.get(USERS, params={"offset": -1}, headers=auth(3)).status_code == 422
    assert client.get(USERS, params={"limit": 101}, headers=auth(3)).status_code == 422


def test_contains_autoescape_compiles_with_bound_param_and_escape_clause_on_postgresql():
    expr = func.lower(User.email).contains("a%_b/c", autoescape=True)
    compiled = expr.compile(dialect=postgresql.dialect())
    sql_text = str(compiled)
    assert "LIKE" in sql_text.upper()
    assert "ESCAPE '/'" in sql_text.upper()
    assert "a%_b/c" not in sql_text
    assert list(compiled.params.values()) == ["a/%/_b//c"]


# ---------------------------------------------------------------------------
# BIZ-05 (Part 1): Admin Data Quality Error Handling & Transaction Recovery
# ---------------------------------------------------------------------------


def _assert_temp_sqlite_engine(engine) -> None:
    assert engine.url.get_backend_name() == "sqlite"


def _make_pg_orig(
    *,
    pgcode: str | None = None,
    sqlstate: str | None = None,
    table_name: str | None = None,
    message_primary: str | None = None,
    text_msg: str = "synthetic pg error",
) -> Exception:
    class _FakePgOrigError(Exception):
        pass

    orig = _FakePgOrigError(text_msg)
    if pgcode is not None:
        orig.pgcode = pgcode
    if sqlstate is not None:
        orig.sqlstate = sqlstate
    if table_name is not None or message_primary is not None:
        orig.diag = SimpleNamespace(table_name=table_name, message_primary=message_primary)
    return orig


@pytest.mark.parametrize(
    "view_name",
    ["fact_order_item", "fact_rec_impression", "fact_session", "fact_review"],
)
def test_data_quality_returns_503_when_required_bi_view_missing(menu_api, view_name):
    client, engine = menu_api
    _assert_temp_sqlite_engine(engine)
    with Session(engine) as db:
        db.execute(text(f"DROP VIEW {view_name}"))
        db.commit()

    response = client.get(QUALITY, headers=auth(3))
    assert response.status_code == 503, response.text
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body == {
        "error": {
            "code": admin_service.BI_UNAVAILABLE_CODE,
            "message": admin_service.BI_UNAVAILABLE_MESSAGE,
            "details": {},
        }
    }
    assert view_name not in body["error"]["message"]
    assert "no such table" not in body["error"]["message"].lower()
    for partial_key in ("reconciliation", "quality_checks", "kpis", "passed"):
        assert partial_key not in body


def test_data_quality_missing_view_still_enforces_auth_before_service(menu_api):
    client, engine = menu_api
    _assert_temp_sqlite_engine(engine)
    with Session(engine) as db:
        db.execute(text("DROP VIEW fact_review"))
        db.commit()

    assert client.get(QUALITY).status_code == 401
    assert client.get(QUALITY, headers=auth(1)).status_code == 403
    assert client.get(QUALITY, headers=auth(2)).status_code == 403


def test_data_quality_recovers_after_restoring_original_bi_view(menu_api):
    client, engine = menu_api
    _assert_temp_sqlite_engine(engine)
    with Session(engine) as db:
        original_sql = db.scalar(
            text("SELECT sql FROM sqlite_master WHERE type = 'view' AND name = 'fact_review'")
        )
        assert isinstance(original_sql, str) and "CREATE VIEW" in original_sql.upper()
        db.execute(text("DROP VIEW fact_review"))
        db.commit()

    unavailable = client.get(QUALITY, headers=auth(3))
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "BI_UNAVAILABLE"

    with Session(engine) as db:
        db.execute(text(original_sql))
        db.commit()

    recovered = client.get(QUALITY, headers=auth(3))
    assert recovered.status_code == 200, recovered.text
    assert recovered.headers["cache-control"] == "no-store"
    body = recovered.json()
    # Clean fixture has warning-only violations (e.g., unverified items / vendors without shops)
    assert body["passed"] is True
    assert any(c["severity"] == "warning" and not c["passed"] for c in body["quality_checks"])
    assert all(c["passed"] for c in body["reconciliation"])
    kpis = {k["name"]: k["value"] for k in body["kpis"]}
    assert kpis["rec_ctr"] is None


def test_data_quality_rolls_back_and_recovers_same_sqlite_session_on_missing_view(menu_api):
    _client, engine = menu_api
    _assert_temp_sqlite_engine(engine)
    with Session(engine) as setup_db:
        original_sql = setup_db.scalar(
            text("SELECT sql FROM sqlite_master WHERE type = 'view' AND name = 'fact_review'")
        )
        setup_db.execute(text("DROP VIEW fact_review"))
        setup_db.commit()

    with Session(engine) as db:
        rollback_calls = 0
        original_rollback = db.rollback

        def _spy_rollback():
            nonlocal rollback_calls
            rollback_calls += 1
            return original_rollback()

        db.rollback = _spy_rollback  # type: ignore[method-assign]
        with pytest.raises(AppError) as exc_info:
            admin_service.data_quality_report(db)
        assert exc_info.value.status_code == 503
        assert exc_info.value.code == "BI_UNAVAILABLE"
        assert rollback_calls == 1

        # Restore original view and verify the same SQLite Session remains usable
        with Session(engine) as restore_db:
            restore_db.execute(text(original_sql))
            restore_db.commit()

        assert db.scalar(select(func.count()).select_from(User)) == 7
        report = admin_service.data_quality_report(db)
        assert report.passed is True


def test_data_quality_rolls_back_and_propagates_unexpected_sqlalchemy_error(menu_api, monkeypatch):
    _client, engine = menu_api
    unexpected = ProgrammingError(
        "SELECT missing_col FROM orders",
        {},
        _make_pg_orig(pgcode="42703", text_msg='column "missing_col" does not exist'),
    )
    monkeypatch.setattr(admin_service, "reconcile", lambda _db: (_ for _ in ()).throw(unexpected))

    with Session(engine) as db:
        rollback_calls = 0
        original_rollback = db.rollback

        def _spy_rollback():
            nonlocal rollback_calls
            rollback_calls += 1
            return original_rollback()

        db.rollback = _spy_rollback  # type: ignore[method-assign]
        with pytest.raises(ProgrammingError) as exc_info:
            admin_service.data_quality_report(db)
        assert exc_info.value is unexpected
        assert rollback_calls == 1


def test_data_quality_preserves_primary_error_when_rollback_fails(menu_api, monkeypatch):
    _client, engine = menu_api
    primary = OperationalError(
        "SELECT 1 FROM fact_order_item",
        {},
        _make_pg_orig(pgcode="57P03", text_msg="the database system is starting up"),
    )
    monkeypatch.setattr(admin_service, "reconcile", lambda _db: (_ for _ in ()).throw(primary))

    with Session(engine) as db:

        def _failing_rollback():
            raise OperationalError("ROLLBACK", {}, RuntimeError("rollback failed"))

        db.rollback = _failing_rollback  # type: ignore[method-assign]
        with pytest.raises(OperationalError) as exc_info:
            admin_service.data_quality_report(db)
        assert exc_info.value is primary


@pytest.mark.parametrize("failing_stage", ["reconcile", "quality_checks", "kpis"])
def test_data_quality_stage_failures_rollback_and_short_circuit(
    menu_api, monkeypatch, failing_stage
):
    _client, engine = menu_api
    calls = {"reconcile": 0, "quality_checks": 0, "kpis": 0}
    orig_reconcile = admin_service.reconcile
    orig_checks = admin_service.run_quality_checks
    orig_kpis = admin_service.compute_kpis
    pg_unavailable = OperationalError(
        "SELECT 1",
        {},
        _make_pg_orig(pgcode="57P03", text_msg="cannot connect now"),
    )

    def _reconcile(db):
        calls["reconcile"] += 1
        if failing_stage == "reconcile":
            raise pg_unavailable
        return orig_reconcile(db)

    def _checks(db):
        calls["quality_checks"] += 1
        if failing_stage == "quality_checks":
            raise pg_unavailable
        return orig_checks(db)

    def _kpis(db, include_simulated=False):
        calls["kpis"] += 1
        if failing_stage == "kpis":
            raise pg_unavailable
        return orig_kpis(db, include_simulated=include_simulated)

    monkeypatch.setattr(admin_service, "reconcile", _reconcile)
    monkeypatch.setattr(admin_service, "run_quality_checks", _checks)
    monkeypatch.setattr(admin_service, "compute_kpis", _kpis)

    with Session(engine) as db:
        rollback_calls = 0
        original_rollback = db.rollback

        def _spy_rollback():
            nonlocal rollback_calls
            rollback_calls += 1
            return original_rollback()

        db.rollback = _spy_rollback  # type: ignore[method-assign]
        with pytest.raises(AppError) as exc_info:
            admin_service.data_quality_report(db)
        assert exc_info.value.status_code == 503
        assert exc_info.value.code == "BI_UNAVAILABLE"
        assert rollback_calls == 1

    if failing_stage == "reconcile":
        assert calls == {"reconcile": 1, "quality_checks": 0, "kpis": 0}
    elif failing_stage == "quality_checks":
        assert calls == {"reconcile": 1, "quality_checks": 1, "kpis": 0}
    else:
        assert calls == {"reconcile": 1, "quality_checks": 1, "kpis": 1}


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        # Synthetic PostgreSQL positive metadata cases
        (
            ProgrammingError(
                "SELECT 1", {}, _make_pg_orig(pgcode="42P01", table_name="fact_order_item")
            ),
            True,
        ),
        (
            ProgrammingError(
                "SELECT 1",
                {},
                _make_pg_orig(
                    pgcode="42P01",
                    message_primary='relation "fact_review" does not exist',
                ),
            ),
            True,
        ),
        (
            ProgrammingError(
                "SELECT 1",
                {},
                _make_pg_orig(
                    pgcode="42P01",
                    message_primary='relation "public.fact_session" does not exist',
                ),
            ),
            True,
        ),
        (OperationalError("SELECT 1", {}, _make_pg_orig(pgcode="08006")), True),
        (OperationalError("SELECT 1", {}, _make_pg_orig(sqlstate="08001")), True),
        (OperationalError("SELECT 1", {}, _make_pg_orig(pgcode="57P01")), True),
        (OperationalError("SELECT 1", {}, _make_pg_orig(pgcode="57P02")), True),
        (OperationalError("SELECT 1", {}, _make_pg_orig(pgcode="57P03")), True),
        (
            DBAPIError("SELECT 1", {}, RuntimeError("disconnected"), connection_invalidated=True),
            True,
        ),
        # Synthetic PostgreSQL & SQLite negative cases (must NOT map to BI_UNAVAILABLE)
        (
            ProgrammingError("SELECT 1", {}, _make_pg_orig(pgcode="42P01", table_name="orders")),
            False,
        ),
        (
            ProgrammingError(
                "SELECT * FROM fact_order_item JOIN other_table",
                {},
                _make_pg_orig(
                    pgcode="42P01",
                    message_primary='relation "other_table" does not exist',
                ),
            ),
            False,
        ),
        (
            ProgrammingError("SELECT 1", {}, _make_pg_orig(pgcode="42P01", text_msg="unknown")),
            False,
        ),
        (ProgrammingError("SELECT 1", {}, _make_pg_orig(pgcode="42703")), False),
        (ProgrammingError("SELECT 1", {}, _make_pg_orig(pgcode="42601")), False),
        (ProgrammingError("SELECT 1", {}, _make_pg_orig(pgcode="42501")), False),
        (ProgrammingError("SELECT 1", {}, _make_pg_orig(pgcode="23514")), False),
        (OperationalError("SELECT 1", {}, _make_pg_orig(pgcode="99999")), False),
        (OperationalError("SELECT 1", {}, RuntimeError("generic op error")), False),
        (ProgrammingError("SELECT 1", {}, RuntimeError("generic prog error")), False),
        (
            OperationalError(
                "SELECT 1", {}, sqlite3.OperationalError("no such table: unrelated_table")
            ),
            False,
        ),
        (
            OperationalError(
                "SELECT 1", {}, sqlite3.OperationalError("no such column: missing_col")
            ),
            False,
        ),
    ],
)
def test_bi_unavailable_classifier_synthetic_metadata_cases(exc, expected):
    is_unavailable, _reason = admin_service._is_bi_unavailable_error(exc)
    assert is_unavailable is expected


def test_data_quality_http_unexpected_db_error_returns_500_not_503(menu_api, monkeypatch):
    client, _engine = menu_api
    unexpected = ProgrammingError(
        "SELECT missing_col FROM orders",
        {},
        _make_pg_orig(pgcode="42703", text_msg='column "missing_col" does not exist'),
    )
    monkeypatch.setattr(admin_service, "reconcile", lambda _db: (_ for _ in ()).throw(unexpected))

    with TestClient(client.app, raise_server_exceptions=False) as raw_client:
        response = raw_client.get(QUALITY, headers=auth(3))
    assert response.status_code == 500
    assert "BI_UNAVAILABLE" not in response.text
    assert "reconciliation" not in response.text


def test_data_quality_non_sqlalchemy_sql_file_error_propagates(menu_api, monkeypatch):
    _client, engine = menu_api
    sql_file_err = FileNotFoundError("reconciliation.sql missing")
    monkeypatch.setattr(admin_service, "reconcile", lambda _db: (_ for _ in ()).throw(sql_file_err))

    with Session(engine) as db:
        with pytest.raises(FileNotFoundError) as exc_info:
            admin_service.data_quality_report(db)
        assert exc_info.value is sql_file_err
