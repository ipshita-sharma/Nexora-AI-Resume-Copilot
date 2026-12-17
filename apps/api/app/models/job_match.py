from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class JobMatch(Base):
    __tablename__ = "job_matches"
    __table_args__ = (
        CheckConstraint(
            "match_score BETWEEN 0 AND 100 AND semantic_score BETWEEN 0 AND 100 "
            "AND keyword_score BETWEEN 0 AND 100",
            name="ck_job_matches_scores_range",
        ),
        Index("ix_job_matches_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resume_id: Mapped[str | None] = mapped_column(ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    job_description: Mapped[str] = mapped_column(Text)
    match_score: Mapped[float] = mapped_column(Float, default=0.0)
    semantic_score: Mapped[float] = mapped_column(Float, default=0.0)
    keyword_score: Mapped[float] = mapped_column(Float, default=0.0)
    missing_skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    suggested_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    roadmap: Mapped[list[dict]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
