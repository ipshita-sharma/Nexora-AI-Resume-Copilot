from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AIQuotaWindow(Base):
    """Durable minute buckets for authenticated AI request reservations."""

    __tablename__ = "ai_quota_windows"
    __table_args__ = (
        UniqueConstraint(
            "scope",
            "subject",
            "window_start",
            name="uq_ai_quota_window_scope_subject_start",
        ),
        CheckConstraint("request_count >= 0", name="ck_ai_quota_window_count_nonnegative"),
        Index("ix_ai_quota_window_subject_start", "subject", "window_start"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    subject: Mapped[str] = mapped_column(String(128), nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
