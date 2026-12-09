"""API admin: danh sách người dùng và báo cáo chất lượng dữ liệu BI."""

from uuid import uuid4

import pytest
from sqlalchemy import event, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.auth.utils import create_token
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
