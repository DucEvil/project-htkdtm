"""Hạn mức riêng cho từng tài khoản và loại yêu cầu, theo ngày Việt Nam."""

from datetime import date
from typing import Literal

from sqlalchemy import case, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.exceptions import AppError
from app.recipes import gemini
from app.recipes.models import RecipeAIUsage
from app.recipes.schemas import AnalysisResult, AssistantStatus
from app.recipes.service import _today

Kind = Literal["image", "text"]


def status(db: Session, uid: int) -> AssistantStatus:
    rows = db.scalars(
        select(RecipeAIUsage).where(RecipeAIUsage.user_id == uid, RecipeAIUsage.day == _today())
    )
    used = {row.kind: row.used for row in rows}
    return AssistantStatus(
        configured=bool(settings.GEMINI_API_KEY.strip()),
        images_remaining=max(0, settings.GEMINI_DAILY_IMAGES - used.get("image", 0)),
        texts_remaining=max(0, settings.GEMINI_DAILY_TEXTS - used.get("text", 0)),
    )


def _reserve(db: Session, uid: int, kind: Kind, day: date) -> int:
    limit = settings.GEMINI_DAILY_IMAGES if kind == "image" else settings.GEMINI_DAILY_TEXTS
    table = RecipeAIUsage
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    # Một câu lệnh tránh hai yêu cầu cùng dùng lượt cuối. Không giữ kết nối lúc gọi Gemini.
    stmt = insert(table).values(user_id=uid, kind=kind, day=day, used=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[table.user_id, table.kind],
        set_={"day": day, "used": case((table.day < day, 1), else_=table.used + 1)},
        where=(table.day < day) | ((table.day == day) & (table.used < limit)),
    ).returning(table.used)
    used = db.scalar(stmt) if limit else None
    if used is None:
        db.rollback()
        raise AppError("AI_DAILY_LIMIT", "Bạn đã hết lượt cho hôm nay. Hãy nhập thủ công.", 429)
    db.commit()
    return limit - used


def analyze(db: Session, uid: int, source: str | bytes) -> AnalysisResult:
    if not settings.GEMINI_API_KEY.strip():
        raise AppError(
            "AI_NOT_CONFIGURED", "Chưa cấu hình Gemini. Bạn vẫn có thể nhập thủ công.", 503
        )
    kind: Kind = "image" if isinstance(source, bytes) else "text"
    day = _today()
    remaining = _reserve(db, uid, kind, day)
    try:
        draft = gemini.extract(source)
    except AppError:
        # Hoàn lượt khi dịch vụ gặp lỗi, không trừ vào lượt của ngày mới.
        table = RecipeAIUsage
        db.execute(
            update(table)
            .where(table.user_id == uid, table.kind == kind, table.day == day, table.used > 0)
            .values(used=table.used - 1)
        )
        db.commit()
        raise
    return AnalysisResult(**draft.model_dump(), remaining=remaining)
