"""Cấu hình Superset riêng cho môi trường Docker phát triển."""

from pathlib import Path
from urllib.parse import quote


def _secret(name):
    return Path(f"/run/secrets/superset_{name}").read_text(encoding="ascii").strip()


SECRET_KEY = _secret("key")
SQLALCHEMY_DATABASE_URI = (
    f"postgresql+psycopg2://vv_metadata:{quote(_secret('metadata'), safe='')}@db:5432/vv_superset"
)
APP_NAME = "Vị Việt BI"
WTF_CSRF_ENABLED = True
SUPERSET_WEBSERVER_TIMEOUT = 90
ENABLE_PROXY_FIX = False
SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
