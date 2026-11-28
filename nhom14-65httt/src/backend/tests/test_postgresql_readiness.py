"""Kiểm thử tích hợp database readiness (GET /ready) với PostgreSQL 16 thật.

Chỉ chạy khi đặt RUN_POSTGRES_TESTS=1 và PostgreSQL local đang hoạt động.
Chỉ dùng truy vấn đọc: không ghi dữ liệu, không đổi schema, không chạy Alembic.
Khi đã bật opt-in, cấu hình sai hoặc lỗi kết nối phải làm test fail, không skip.
"""

import logging
import os
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

from app import database
from app.main import app

OPT_IN_VARIABLE = "RUN_POSTGRES_TESTS"
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
FORBIDDEN_QUERY_PARAMS = frozenset({"host", "hostaddr", "service", "passfile"})
AUTH_FAILURE_SQLSTATES = frozenset({"28P01", "28000"})
SEQUENTIAL_READINESS_CALLS = 5

pytestmark = [
    pytest.mark.postgresql,
    pytest.mark.skipif(
        os.environ.get(OPT_IN_VARIABLE) != "1",
        reason=f"Kiểm thử readiness PostgreSQL thật cần bật rõ ràng: đặt {OPT_IN_VARIABLE}=1",
    ),
]


def require_local_postgres():
    """Xác nhận engine ứng dụng trỏ tới PostgreSQL local; không in URL hay credentials."""
    engine = database.engine
    dialect = engine.dialect.name
    if dialect != "postgresql":
        pytest.fail(
            f"Đã bật {OPT_IN_VARIABLE}=1 nhưng engine ứng dụng dùng dialect '{dialect}', "
            "không phải PostgreSQL. Kiểm tra POSTGRES_* trong .env và để trống DATABASE_URL.",
            pytrace=False,
        )
    if engine.dialect.driver != "psycopg2":
        pytest.fail(
            f"Driver PostgreSQL không khớp psycopg2 (thực tế: '{engine.dialect.driver}').",
            pytrace=False,
        )
    if engine.url.host not in LOCAL_HOSTS:
        pytest.fail(
            "Host PostgreSQL không thuộc localhost/127.0.0.1/::1; dừng kiểm thử để "
            "tránh chạm vào database ngoài môi trường phát triển local.",
            pytrace=False,
        )
    unsafe_params = FORBIDDEN_QUERY_PARAMS.intersection(k.lower() for k in engine.url.query)
    if unsafe_params:
        pytest.fail(
            "URL PostgreSQL chứa tham số query có thể chuyển hướng host kết nối; "
            "dừng kiểm thử vì lý do an toàn.",
            pytrace=False,
        )
    return engine


def _is_authentication_failure(exc: OperationalError) -> bool:
    """Xác định lỗi thực sự do PostgreSQL từ chối xác thực (không in raw exception)."""
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None)
    if pgcode in AUTH_FAILURE_SQLSTATES:
        return True
    message = str(orig or exc).lower()
    return "password authentication failed" in message or "authentication failed" in message


@pytest.fixture(autouse=True, scope="module")
def release_pooled_connections():
    """Giải phóng connection trong pool sau khi toàn bộ module hoàn tất."""
    yield
    database.engine.dispose()


def test_check_database_readiness_returns_true_on_real_postgresql():
    require_local_postgres()
    assert database.check_database_readiness() is True


def test_ready_endpoint_returns_200_and_preserves_request_id_on_real_postgresql():
    require_local_postgres()
    with TestClient(app) as client:
        response = client.get("/ready", headers={"X-Request-ID": "pg-readiness-ok-1"})

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}
    assert response.headers["X-Request-ID"] == "pg-readiness-ok-1"


def test_ready_endpoint_sequential_requests_do_not_leak_connections():
    """Xác nhận các lần gọi tuần tự không làm rò rỉ connection (không phải stress test)."""
    engine = require_local_postgres()
    pool = engine.pool
    checkedout_fn = getattr(pool, "checkedout", None)
    baseline_checkedout = checkedout_fn() if callable(checkedout_fn) else None

    with TestClient(app) as client:
        for index in range(SEQUENTIAL_READINESS_CALLS):
            response = client.get(
                "/ready",
                headers={"X-Request-ID": f"pg-readiness-seq-{index}"},
            )
            assert response.status_code == 200
            assert response.json() == {"status": "ready", "database": "ok"}
            if baseline_checkedout is not None:
                assert checkedout_fn() == baseline_checkedout


def test_ready_returns_503_on_real_auth_failure_and_recovers_after_restore(monkeypatch, caplog):
    """Kiểm chứng 503 khi PostgreSQL từ chối xác thực thật, /health vẫn 200 và phục hồi engine."""
    engine = require_local_postgres()
    assert database.check_database_readiness() is True

    fake_password = f"invalid-pg-readiness-{secrets.token_hex(12)}"
    invalid_url = engine.url.set(password=fake_password)
    temp_engine = create_engine(
        invalid_url,
        poolclass=NullPool,
        connect_args={"connect_timeout": 3},
    )

    real_password = engine.url.password
    try:
        try:
            with temp_engine.connect():
                pytest.fail(
                    "Temporary engine với mật khẩu giả lại kết nối thành công; "
                    "không thể xác nhận authentication failure của PostgreSQL.",
                    pytrace=False,
                )
        except OperationalError as exc:
            if not _is_authentication_failure(exc):
                pytest.fail(
                    "Kết nối thất bại nhưng không phải lỗi xác thực PostgreSQL; "
                    "không tuyên bố đã kiểm chứng authentication failure.",
                    pytrace=False,
                )

        with monkeypatch.context() as mp:
            mp.setattr(database, "engine", temp_engine)
            with caplog.at_level(logging.WARNING, logger="viviet"):
                with TestClient(app) as client:
                    ready_response = client.get(
                        "/ready",
                        headers={"X-Request-ID": "pg-readiness-fail-1"},
                    )
                    health_response = client.get("/health")

        assert ready_response.status_code == 503
        assert ready_response.json() == {"status": "not_ready", "database": "unavailable"}
        assert ready_response.headers["X-Request-ID"] == "pg-readiness-fail-1"
        assert fake_password not in ready_response.text
        assert fake_password not in caplog.text
        if real_password:
            assert real_password not in ready_response.text
            assert real_password not in caplog.text
        assert "Database readiness check failed." in caplog.text

        assert health_response.status_code == 200
        assert health_response.json() == {"status": "ok"}

        assert database.engine is engine
        with TestClient(app) as client:
            recovered = client.get(
                "/ready",
                headers={"X-Request-ID": "pg-readiness-recover-1"},
            )
        assert recovered.status_code == 200
        assert recovered.json() == {"status": "ready", "database": "ok"}
        assert recovered.headers["X-Request-ID"] == "pg-readiness-recover-1"
    finally:
        temp_engine.dispose()
