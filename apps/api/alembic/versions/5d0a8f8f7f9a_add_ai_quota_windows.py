"""add durable AI quota windows

Revision ID: 5d0a8f8f7f9a
Revises: 31bc43bc1d08
Create Date: 2026-12-18

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "5d0a8f8f7f9a"
down_revision: str | None = "31bc43bc1d08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_quota_windows",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("scope", sa.String(length=16), nullable=False),
        sa.Column("subject", sa.String(length=128), nullable=False),
        sa.Column("window_start", sa.DateTime(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.CheckConstraint("request_count >= 0", name="ck_ai_quota_window_count_nonnegative"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope",
            "subject",
            "window_start",
            name="uq_ai_quota_window_scope_subject_start",
        ),
    )
    op.create_index(
        "ix_ai_quota_window_subject_start",
        "ai_quota_windows",
        ["subject", "window_start"],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_quota_window_subject_start", table_name="ai_quota_windows")
    op.drop_table("ai_quota_windows")
