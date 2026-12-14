"""Phiếu chấm riêng, không phát sinh lượt hiển thị hay phản hồi huấn luyện."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class BlindEvaluation(Base):
    __tablename__ = "blind_evaluations"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(80))
    cutoff: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_simulated: Mapped[bool]
    has_history: Mapped[bool]
    fallback: Mapped[bool]
    content_ids: Mapped[list[int]] = mapped_column(JSON)
    baseline_ids: Mapped[list[int]] = mapped_column(JSON)
    ratings: Mapped[dict[str, bool] | None] = mapped_column(JSON(none_as_null=True))
