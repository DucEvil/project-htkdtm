"""API admin: danh sách người dùng và báo cáo chất lượng dữ liệu BI."""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.orders.models import Order, OrderItem, OrderStatus, OrderStatusHistory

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
