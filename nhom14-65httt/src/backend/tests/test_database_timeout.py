"""Kiểm thử cấu hình PostgreSQL connect_timeout và tương thích dialect trong app.database."""

import psycopg2
import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.database import build_connect_args


def test_build_connect_args_postgres_psycopg2_default():
    loaded = Settings(_env_file=None, DATABASE_URL="")
    args = build_connect_args(loaded.database_url, loaded.POSTGRES_CONNECT_TIMEOUT)
    assert args == {"connect_timeout": 3}


def test_build_connect_args_postgres_psycopg2_override():
    args = build_connect_args("postgresql+psycopg2://user:pass@localhost:5432/viviet", 10)
    assert args == {"connect_timeout": 10}


def test_build_connect_args_postgres_without_explicit_driver():
    args = build_connect_args("postgresql://user:pass@localhost:5432/viviet", 5)
    assert args == {"connect_timeout": 5}


def test_build_connect_args_with_database_url_override():
    loaded = Settings(
        _env_file=None,
        DATABASE_URL="postgresql://demo_user:dummy@localhost:5432/demo_db",
        POSTGRES_CONNECT_TIMEOUT=8,
    )
    args = build_connect_args(loaded.database_url, loaded.POSTGRES_CONNECT_TIMEOUT)
    assert args == {"connect_timeout": 8}


def test_connect_args_takes_precedence_over_url_query_connect_timeout(monkeypatch):
    """Xác nhận connect_timeout từ Settings (connect_args) ghi đè query param trong DATABASE_URL."""
    captured_kwargs: dict[str, object] = {}

    def fake_connect(*_args, **kwargs):
        captured_kwargs.update(kwargs)
        raise psycopg2.OperationalError("stop-before-network")

    monkeypatch.setattr(psycopg2, "connect", fake_connect)

    url = "postgresql+psycopg2://demo_user:dummy@localhost:5432/demo_db?connect_timeout=99"
    temp_engine = create_engine(
        url,
        pool_pre_ping=True,
        connect_args=build_connect_args(url, 6),
    )
    try:
        with pytest.raises(OperationalError):
            with temp_engine.connect():
                pass
    finally:
        temp_engine.dispose()

    assert captured_kwargs.get("connect_timeout") == 6


@pytest.mark.parametrize(
    "sqlite_url",
    [
        "sqlite:///./viviet.db",
        "sqlite:///:memory:",
    ],
)
def test_build_connect_args_sqlite_preserves_check_same_thread(sqlite_url):
    args = build_connect_args(sqlite_url, 3)
    assert args == {"check_same_thread": False}
    assert "connect_timeout" not in args


@pytest.mark.parametrize(
    "other_url",
    [
        "postgresql+asyncpg://user:pass@localhost:5432/viviet",
        "postgresql+psycopg://user:pass@localhost:5432/viviet",
        "mysql+pymysql://user:pass@localhost:3306/viviet",
    ],
)
def test_build_connect_args_other_drivers_and_dialects_return_empty(other_url):
    assert build_connect_args(other_url, 5) == {}
