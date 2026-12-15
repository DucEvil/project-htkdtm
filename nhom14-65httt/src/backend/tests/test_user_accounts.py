"""Kiểm tra quyền và tính nguyên vẹn của hồ sơ qua API thật trên SQLite tạm."""

from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.auth.utils import create_token
from app.orders.models import Order, OrderStatus
from app.users.models import User

PROFILE = "/api/v1/users/me"
ADMIN = "/api/v1/admin/users"


def auth(uid):
    return {"Authorization": "Bearer " + create_token(uid, "access")}


def test_profile_requires_login(restaurant_api):
    client, _ = restaurant_api
    assert client.get(PROFILE).status_code == 401
    assert client.patch(PROFILE, json={"full_name": "An"}).status_code == 401


@pytest.mark.parametrize("uid", [1, 2, 3])
def test_update_own_name(restaurant_api, uid):
    client, _ = restaurant_api
    headers = auth(uid)
    before = client.get(PROFILE, headers=headers).json()
    result = client.patch(PROFILE, headers=headers, json={"full_name": "  Lê Thu Hà  "})
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {**before, "full_name": "Lê Thu Hà"}
    assert "hashed_password" not in result.json()
    assert client.get("/api/v1/auth/me", headers=headers).json() == result.json()
    assert client.get(PROFILE, headers=auth(5)).json()["full_name"] == "Tài khoản 5"


def test_invalid_profile_changes(restaurant_api):
    client, _ = restaurant_api
    for payload in [
        {},
        {"full_name": " "},
        {"full_name": "a" * 121},
        {"email": "khong_hop_le"},
        {"full_name": "An", "email": None},
        {"full_name": "An", "role": "admin"},
        {"full_name": "An", "id": 2},
        {"email": "a@b.vn", "is_simulated": True},
    ]:
        assert client.patch(PROFILE, headers=auth(1), json=payload).status_code == 422
    assert client.get(PROFILE, headers=auth(1)).json()["full_name"] == "Tài khoản 1"


def test_email_change_requires_password_and_is_atomic(restaurant_api):
    client, _ = restaurant_api
    password = "test-password-456"
    original = client.post(
        "/api/v1/auth/register",
        json={"email": "first@example.vn", "full_name": "Minh", "password": password},
    ).json()
    headers = auth(original["id"])
    data = {"email": "  NEW@Example.VN ", "full_name": "Minh Anh"}
    for proof in [{}, {"current_password": "wrong"}]:
        error = client.patch(PROFILE, headers=headers, json=data | proof)
        assert error.status_code == 403
        assert error.json()["error"]["code"] == "INVALID_PASSWORD"
    data["current_password"] = password
    duplicate = client.patch(PROFILE, headers=headers, json=data | {"email": "ADMIN3@example.vn"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EMAIL_EXISTS"
    assert client.get(PROFILE, headers=headers).json() == original
    updated = client.patch(PROFILE, headers=headers, json=data)
    assert updated.status_code == 200
    assert updated.json() == original | {"full_name": "Minh Anh", "email": "new@example.vn"}
    for email, status in [("first@example.vn", 401), ("new@example.vn", 200)]:
        login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert login.status_code == status


def test_admin_role_guards(restaurant_api):
    client, _ = restaurant_api
    path = f"{ADMIN}/1/role"
    for headers, status in [({}, 401), (auth(1), 403), (auth(2), 403)]:
        assert client.patch(path, headers=headers, json={"role": "admin"}).status_code == status
    for payload in [{}, {"role": "root"}, {"role": "admin", "email": "x@y.vn"}]:
        assert client.patch(path, headers=auth(3), json=payload).status_code == 422
    for uid, code in [(3, "SELF_ROLE_CHANGE"), (2, "USER_HAS_RESTAURANT"), (99, "NOT_FOUND")]:
        result = client.patch(f"{ADMIN}/{uid}/role", headers=auth(3), json={"role": "customer"})
        assert result.status_code == (404 if uid == 99 else 409)
        assert result.json()["error"]["code"] == code
    assert client.get(ADMIN, headers=auth(3)).json()["role_counts"] == {
        "customer": 1,
        "vendor": 5,
        "admin": 1,
    }


def test_admin_can_grant_and_revoke_access_on_existing_session(restaurant_api):
    client, _ = restaurant_api
    path = f"{ADMIN}/1/role"
    headers = auth(1)
    assert client.get(ADMIN, headers=headers).status_code == 403
    grant = client.patch(path, headers=auth(3), json={"role": "admin", "expected_role": "customer"})
    assert grant.status_code == 200 and grant.json()["role"] == "admin"
    assert "hashed_password" not in grant.json()
    assert grant.headers["cache-control"] == "no-store"
    assert client.get(ADMIN, headers=headers).json()["role_counts"]["admin"] == 2
    stale = client.patch(
        path, headers=auth(3), json={"role": "vendor", "expected_role": "customer"}
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "ROLE_CHANGED"
    assert client.patch(path, headers=auth(3), json={"role": "vendor"}).status_code == 200
    assert client.get(ADMIN, headers=headers).status_code == 403
    assert client.get(PROFILE, headers=headers).json()["role"] == "vendor"


def test_role_change_keeps_active_orders_accessible_and_preserves_history(restaurant_api):
    client, engine = restaurant_api
    with Session(engine) as db:
        db.add(
            Order(
                id=1,
                user_id=1,
                restaurant_id=1,
                total=40000,
                delivery_address="Hà Nội",
                latitude=21,
                longitude=105,
                session_id=uuid4(),
                idempotency_key=uuid4(),
                payload_hash="a" * 64,
            )
        )
        db.commit()
    path = f"{ADMIN}/1/role"
    blocked = client.patch(path, headers=auth(3), json={"role": "vendor"})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "USER_HAS_ACTIVE_ORDER"
    with Session(engine) as db:
        assert db.get(User, 1).role == "customer"
        db.get(Order, 1).status = OrderStatus.COMPLETED
        db.commit()
    assert client.patch(path, headers=auth(3), json={"role": "vendor"}).status_code == 200
    with Session(engine) as db:
        assert db.get(Order, 1).user_id == 1
