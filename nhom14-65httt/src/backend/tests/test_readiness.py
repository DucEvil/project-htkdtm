"""Kiểm thử unit và API cho cơ chế database readiness (check_database_readiness, GET /ready)."""

import logging
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.sql.elements import TextClause

import app.database as database_module
import app.main as main_module
from app.database import check_database_readiness
from app.main import app


def _make_mock_engine(
    *,
    scalar_value=1,
    connect_error=None,
    execute_error=None,
):
    """Tạo SQLAlchemy engine giả lập để kiểm thử vòng đời connection không chạm DB thật."""
    engine = MagicMock(name="engine")
    context_mgr = MagicMock(name="connect_context_manager")
    connection = MagicMock(name="connection")
    execute_result = MagicMock(name="execute_result")

    context_mgr.__enter__.return_value = connection
    context_mgr.__exit__.return_value = False

    if connect_error is not None:
        engine.connect.side_effect = connect_error
    else:
        engine.connect.return_value = context_mgr

    if execute_error is not None:
        connection.execute.side_effect = execute_error
    else:
        execute_result.scalar_one.return_value = scalar_value
        connection.execute.return_value = execute_result

    return engine, context_mgr, connection, execute_result


# --- Group A: Database readiness unit tests ---


def test_check_database_readiness_returns_true_on_select_one(monkeypatch):
    engine, context_mgr, connection, execute_result = _make_mock_engine(scalar_value=1)
    monkeypatch.setattr(database_module, "engine", engine)

    assert check_database_readiness() is True

    engine.connect.assert_called_once_with()
    context_mgr.__enter__.assert_called_once_with()
    connection.execute.assert_called_once()
    executed_stmt = connection.execute.call_args.args[0]
    assert isinstance(executed_stmt, TextClause)
    assert executed_stmt.text.strip().upper() == "SELECT 1"
    execute_result.scalar_one.assert_called_once_with()
    context_mgr.__exit__.assert_called_once()
    engine.dispose.assert_not_called()


@pytest.mark.parametrize("unexpected_value", [0, 2, None])
def test_check_database_readiness_returns_false_on_unexpected_scalar(monkeypatch, unexpected_value):
    engine, context_mgr, _, _ = _make_mock_engine(scalar_value=unexpected_value)
    monkeypatch.setattr(database_module, "engine", engine)

    assert check_database_readiness() is False
    context_mgr.__exit__.assert_called_once()
    engine.dispose.assert_not_called()


def test_check_database_readiness_returns_false_on_connection_error(monkeypatch):
    error = OperationalError("SELECT 1", {}, Exception("connection refused"))
    engine, _, connection, _ = _make_mock_engine(connect_error=error)
    monkeypatch.setattr(database_module, "engine", engine)

    assert check_database_readiness() is False
    connection.execute.assert_not_called()
    engine.dispose.assert_not_called()


def test_check_database_readiness_returns_false_and_exits_context_on_query_error(monkeypatch):
    error = OperationalError("SELECT 1", {}, Exception("query failed"))
    engine, context_mgr, connection, _ = _make_mock_engine(execute_error=error)
    monkeypatch.setattr(database_module, "engine", engine)

    assert check_database_readiness() is False
    connection.execute.assert_called_once()
    context_mgr.__exit__.assert_called_once()
    engine.dispose.assert_not_called()


def test_check_database_readiness_returns_false_on_pool_timeout(monkeypatch):
    """Chỉ kiểm tra xử lý ngoại lệ TimeoutError, không chứng minh cấu hình timeout production."""
    engine, _, connection, _ = _make_mock_engine(
        connect_error=SATimeoutError("QueuePool limit reached")
    )
    monkeypatch.setattr(database_module, "engine", engine)

    assert check_database_readiness() is False
    connection.execute.assert_not_called()
    engine.dispose.assert_not_called()


@pytest.mark.parametrize("error", [RuntimeError("unexpected bug"), ValueError("invalid state")])
def test_check_database_readiness_propagates_unexpected_programming_error(monkeypatch, error):
    engine, _, _, _ = _make_mock_engine(connect_error=error)
    monkeypatch.setattr(database_module, "engine", engine)

    with pytest.raises(type(error)):
        check_database_readiness()


def test_check_database_readiness_logs_generic_warning_without_leaking_secrets(monkeypatch, caplog):
    sentinel_password = "sentinel-fake-password-999"
    sentinel_url = f"postgresql+psycopg2://sentinel_user:{sentinel_password}@db:5432/viviet"
    error = OperationalError(
        "SELECT 1",
        {},
        Exception(f"FATAL: password authentication failed for {sentinel_url}"),
    )
    engine, _, _, _ = _make_mock_engine(connect_error=error)
    monkeypatch.setattr(database_module, "engine", engine)

    with caplog.at_level(logging.WARNING, logger="viviet"):
        assert check_database_readiness() is False

    assert any(
        record.levelno == logging.WARNING and "Database readiness check failed." in record.message
        for record in caplog.records
    )
    assert sentinel_password not in caplog.text
    assert sentinel_url not in caplog.text
    assert "sentinel_user" not in caplog.text


# --- Group B: Readiness API tests ---


def test_ready_endpoint_returns_200_without_auth(monkeypatch):
    mock_ready = MagicMock(return_value=True)
    monkeypatch.setattr(main_module, "check_database_readiness", mock_ready)

    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}
    assert response.headers["content-type"].startswith("application/json")
    mock_ready.assert_called_once_with()


def test_ready_endpoint_returns_503_without_auth(monkeypatch):
    mock_ready = MagicMock(return_value=False)
    monkeypatch.setattr(main_module, "check_database_readiness", mock_ready)

    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "unavailable"}
    assert response.headers["content-type"].startswith("application/json")
    mock_ready.assert_called_once_with()


def test_health_endpoint_stays_independent_of_database_readiness(monkeypatch):
    mock_ready = MagicMock(return_value=False)
    monkeypatch.setattr(main_module, "check_database_readiness", mock_ready)

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    mock_ready.assert_not_called()


@pytest.mark.parametrize(
    ("is_ready", "expected_status"),
    [(True, 200), (False, 503)],
)
def test_ready_endpoint_preserves_request_id_header(monkeypatch, is_ready, expected_status):
    monkeypatch.setattr(main_module, "check_database_readiness", lambda: is_ready)

    with TestClient(app) as client:
        response = client.get("/ready", headers={"X-Request-ID": "readiness-trace-123"})

    assert response.status_code == expected_status
    assert response.headers["X-Request-ID"] == "readiness-trace-123"


def test_ready_endpoint_is_documented_in_openapi():
    schema = app.openapi()
    assert "/ready" in schema["paths"]
    operation = schema["paths"]["/ready"]["get"]
    assert "health" in operation.get("tags", [])
    assert "503" in operation.get("responses", {})


def test_ready_endpoint_end_to_end_mocked_db_failure_hides_secrets(monkeypatch, caplog):
    sentinel_password = "sentinel-e2e-password-777"
    sentinel_url = f"postgresql+psycopg2://sentinel_e2e:{sentinel_password}@db:5432/viviet"
    error = OperationalError(
        "SELECT 1",
        {},
        Exception(f"could not connect to server at {sentinel_url}"),
    )
    engine, _, _, _ = _make_mock_engine(connect_error=error)
    monkeypatch.setattr(database_module, "engine", engine)

    with caplog.at_level(logging.WARNING, logger="viviet"):
        with TestClient(app) as client:
            response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "database": "unavailable"}
    assert sentinel_password not in response.text
    assert sentinel_url not in response.text
    assert "sentinel_e2e" not in response.text
    assert "Database readiness check failed." in caplog.text
    assert sentinel_password not in caplog.text
    assert sentinel_url not in caplog.text
    engine.dispose.assert_not_called()
