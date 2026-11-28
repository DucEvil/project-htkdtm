"""Kết nối SQLAlchemy – engine, session và Base declarative."""

import logging

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

logger = logging.getLogger("viviet")

engine = create_engine(
    settings.database_url, pool_pre_ping=True,
    connect_args={"check_same_thread": False} if settings.database_url.startswith("sqlite") else {},
)
if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class cho tất cả SQLAlchemy models."""

    pass


def get_db():
    """Dependency: mở session và tự đóng sau request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_readiness() -> bool:
    """Kiểm tra kết nối database bằng truy vấn đọc SELECT 1."""
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1")).scalar_one()
        return result == 1
    except SQLAlchemyError:
        logger.warning("Database readiness check failed.")
        return False
