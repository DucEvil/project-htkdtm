"""Kiểm thử hồi quy cấu hình backend: tìm .env, DATA_DIR và Pydantic Settings trên local/Docker."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.config import (
    Settings,
    _resolve_default_data_dir,
    _resolve_env_file,
    _resolve_project_root,
)

SETTINGS_ENV_VARS = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_CONNECT_TIMEOUT",
    "DATABASE_URL",
    "DATA_DIR",
    "SECRET_KEY",
    "ALGORITHM",
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "BACKEND_CORS_ORIGINS",
    "GOOGLE_MAPS_API_KEY",
    "RECOMMENDATION_ALGORITHM_VERSION",
)


def _make_local_config_path(base_dir: Path) -> tuple[Path, Path]:
    """Tạo cấu trúc thư mục giả lập giống nhom14-65httt/src/backend/app/config.py."""
    project_root = base_dir / "nhom14-65httt"
    config_path = project_root / "src" / "backend" / "app" / "config.py"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.touch()
    return project_root, config_path


@pytest.fixture
def clean_settings_env(monkeypatch):
    """Cô lập biến môi trường tiến trình để test không phụ thuộc máy chạy."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


# --- Group A: Project root resolution ---


def test_resolve_project_root_local_layout(tmp_path):
    project_root, config_path = _make_local_config_path(tmp_path)
    assert _resolve_project_root(config_path) == project_root.resolve()


@pytest.mark.parametrize(
    "shallow_path",
    [
        Path("/app/app/config.py"),
        Path("/app/config.py"),
        Path("/config.py"),
    ],
)
def test_shallow_docker_paths_do_not_raise_index_error(shallow_path):
    """Hồi quy lỗi IndexError: 3 khi config.py có ít hơn 4 thư mục cha như trong Docker."""
    assert len(shallow_path.resolve().parents) < 4
    assert _resolve_project_root(shallow_path) is None
    assert _resolve_env_file(shallow_path) is None
    assert _resolve_default_data_dir(shallow_path) == Path("/data")


@pytest.mark.parametrize(
    "relative_parts",
    [
        ("other", "app", "config.py"),
        ("src", "api", "app", "config.py"),
        ("code", "backend", "app", "config.py"),
        ("app", "app", "config.py"),
    ],
)
def test_resolve_project_root_rejects_non_project_layouts(tmp_path, relative_parts):
    config_path = tmp_path.joinpath(*relative_parts)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.touch()
    assert _resolve_project_root(config_path) is None


# --- Group B: Environment file resolution ---


def test_resolve_env_file_returns_group_dotenv_when_present(tmp_path):
    project_root, config_path = _make_local_config_path(tmp_path)
    dotenv = project_root / ".env"
    dotenv.write_text("POSTGRES_DB=test_db\n", encoding="utf-8")
    assert _resolve_env_file(config_path) == dotenv.resolve()


def test_resolve_env_file_returns_none_when_dotenv_missing(tmp_path):
    _, config_path = _make_local_config_path(tmp_path)
    assert _resolve_env_file(config_path) is None


def test_resolve_env_file_docker_layout_ignores_parent_dotenv(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_DB=outer_db\n", encoding="utf-8")
    docker_app = tmp_path / "app"
    docker_app.mkdir()
    (docker_app / ".env").write_text("POSTGRES_DB=parent_app_db\n", encoding="utf-8")
    config_path = docker_app / "app" / "config.py"
    config_path.parent.mkdir(parents=True)
    config_path.touch()

    assert _resolve_env_file(config_path) is None


def test_resolve_env_file_is_independent_of_working_directory(tmp_path, monkeypatch):
    project_root, config_path = _make_local_config_path(tmp_path)
    group_dotenv = project_root / ".env"
    group_dotenv.write_text("POSTGRES_DB=group_db\n", encoding="utf-8")

    other_cwd = tmp_path / "unrelated_cwd"
    other_cwd.mkdir()
    (other_cwd / ".env").write_text("POSTGRES_DB=wrong_cwd_db\n", encoding="utf-8")
    monkeypatch.chdir(other_cwd)

    assert _resolve_env_file(config_path) == group_dotenv.resolve()


def test_resolve_env_file_ignores_outer_parent_dotenv(tmp_path):
    (tmp_path / ".env").write_text("POSTGRES_DB=outer_project_db\n", encoding="utf-8")
    _, config_path = _make_local_config_path(tmp_path)
    assert _resolve_env_file(config_path) is None


def test_resolve_env_file_returns_none_when_dotenv_is_directory(tmp_path):
    project_root, config_path = _make_local_config_path(tmp_path)
    (project_root / ".env").mkdir()
    assert _resolve_env_file(config_path) is None


# --- Group C: Pydantic Settings ---


def test_settings_reads_values_from_fake_dotenv(tmp_path, clean_settings_env):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "\n".join(
            [
                "POSTGRES_HOST=dotenv-host",
                "POSTGRES_PORT=5544",
                "POSTGRES_DB=demo_db",
                "POSTGRES_USER=demo_user",
                "POSTGRES_PASSWORD=dummy-dotenv-value",
                "RECOMMENDATION_ALGORITHM_VERSION=test_v2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    loaded = Settings(_env_file=dotenv)
    assert loaded.POSTGRES_HOST == "dotenv-host"
    assert loaded.POSTGRES_PORT == 5544
    assert loaded.POSTGRES_DB == "demo_db"
    assert loaded.POSTGRES_USER == "demo_user"
    assert loaded.POSTGRES_PASSWORD == "dummy-dotenv-value"
    assert loaded.RECOMMENDATION_ALGORITHM_VERSION == "test_v2"


def test_settings_reads_process_env_without_dotenv(monkeypatch, clean_settings_env):
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB", "docker_db")
    monkeypatch.setenv("POSTGRES_USER", "docker_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "dummy-process-value")

    loaded = Settings(_env_file=None)
    assert loaded.POSTGRES_HOST == "db"
    assert loaded.POSTGRES_PORT == 5433
    assert loaded.POSTGRES_DB == "docker_db"
    assert loaded.POSTGRES_USER == "docker_user"
    assert loaded.POSTGRES_PASSWORD == "dummy-process-value"


def test_settings_process_env_overrides_dotenv(tmp_path, monkeypatch, clean_settings_env):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "POSTGRES_HOST=dotenv-host\nPOSTGRES_PORT=5544\nPOSTGRES_DB=dotenv_db\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PORT", "5432")

    loaded = Settings(_env_file=dotenv)
    assert loaded.POSTGRES_HOST == "db"
    assert loaded.POSTGRES_PORT == 5432
    assert loaded.POSTGRES_DB == "dotenv_db"


def test_settings_with_env_file_none_uses_defaults_not_project_dotenv(clean_settings_env):
    loaded = Settings(_env_file=None)
    assert loaded.POSTGRES_HOST == "localhost"
    assert loaded.POSTGRES_PORT == 5432
    assert loaded.POSTGRES_DB == "viviet"
    assert loaded.POSTGRES_USER == "viviet"
    assert loaded.POSTGRES_PASSWORD == "changeme"
    assert loaded.SECRET_KEY == "changeme-generate-a-random-secret-key"


# --- Group D: DATA_DIR ---


def test_resolve_default_data_dir_local_layout(tmp_path):
    project_root, config_path = _make_local_config_path(tmp_path)
    assert _resolve_default_data_dir(config_path) == (project_root / "src" / "database").resolve()


def test_resolve_default_data_dir_docker_layout():
    assert _resolve_default_data_dir(Path("/app/app/config.py")) == Path("/data")


def test_settings_data_dir_process_env_overrides_default(tmp_path, monkeypatch, clean_settings_env):
    custom_dir = tmp_path / "custom-data"
    monkeypatch.setenv("DATA_DIR", str(custom_dir))

    loaded = Settings(_env_file=None)
    assert loaded.DATA_DIR == custom_dir


# --- Group E: Database URL configuration ---


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("postgresql://", "postgresql+psycopg2://"),
        ("postgresql+psycopg2://", "postgresql+psycopg2://"),
        ("postgresql+psycopg://", "postgresql+psycopg://"),
    ],
)
def test_postgres_url_keeps_credentials_and_tls(clean_settings_env, source, expected):
    suffix = "demo:p%40ss@db.example:5432/viviet?sslmode=verify-full&sslrootcert=/test/ca.crt"
    loaded = Settings(_env_file=None, DATABASE_URL=source + suffix)
    assert loaded.database_url == expected + suffix


def test_database_url_built_from_postgres_components(clean_settings_env):
    loaded = Settings(
        _env_file=None,
        DATABASE_URL="",
        POSTGRES_HOST="db",
        POSTGRES_PORT=5433,
        POSTGRES_USER="demo_user",
        POSTGRES_PASSWORD="dummy_value",
        POSTGRES_DB="demo_db",
    )
    parsed = make_url(loaded.database_url)
    assert parsed.drivername == "postgresql+psycopg2"
    assert parsed.host == "db"
    assert parsed.port == 5433
    assert parsed.username == "demo_user"
    assert parsed.password == "dummy_value"
    assert parsed.database == "demo_db"


# --- Group F: PostgreSQL connection timeout settings ---


def test_postgres_connect_timeout_default_is_three(clean_settings_env):
    loaded = Settings(_env_file=None)
    assert loaded.POSTGRES_CONNECT_TIMEOUT == 3


@pytest.mark.parametrize(("raw_value", "expected"), [("2", 2), ("5", 5), ("30", 30)])
def test_postgres_connect_timeout_override_from_env(
    monkeypatch, clean_settings_env, raw_value, expected
):
    monkeypatch.setenv("POSTGRES_CONNECT_TIMEOUT", raw_value)
    loaded = Settings(_env_file=None)
    assert loaded.POSTGRES_CONNECT_TIMEOUT == expected


@pytest.mark.parametrize("raw_value", ["1", "0", "-5", "31", "abc", "3.5"])
def test_postgres_connect_timeout_rejects_invalid_values(
    monkeypatch, clean_settings_env, raw_value
):
    monkeypatch.setenv("POSTGRES_CONNECT_TIMEOUT", raw_value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
