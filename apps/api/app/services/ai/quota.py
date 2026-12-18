from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, delete, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.ai_quota import AIQuotaWindow


class AIQuotaExceeded(RuntimeError):
    def __init__(self, scope: str, limit: int):
        super().__init__(f"{scope} AI request quota exceeded")
        self.scope = scope
        self.limit = limit


def _minute_start(now: datetime) -> datetime:
    return now.replace(second=0, microsecond=0, tzinfo=None)


async def reserve_ai_quota(db: AsyncSession, user_id: str) -> None:
    """Atomically reserve one provider-attempt budget for a user and globally.

    A logical request reserves the configured retry budget up front, so a
    transient provider retry cannot bypass the shared Groq quota.  The helper
    commits only its own reservation and is called immediately before an AI
    operation starts.
    """
    settings = get_settings()
    now = _minute_start(datetime.now(UTC))
    day_start = now.replace(hour=0, minute=0)
    attempt_cost = max(1, settings.ai_retry_count + 1)
    subjects = [
        ("user", user_id, settings.ai_user_requests_per_minute, now),
        ("global", "global", settings.ai_global_requests_per_minute, now),
        ("user_daily", user_id, settings.ai_user_requests_per_day, day_start),
        ("global_daily", "global", settings.ai_global_requests_per_day, day_start),
    ]

    await db.execute(
        delete(AIQuotaWindow).where(
            or_(
                and_(
                    AIQuotaWindow.scope.in_(["user", "global"]),
                    AIQuotaWindow.window_start < now - timedelta(minutes=2),
                ),
                and_(
                    AIQuotaWindow.scope.in_(["user_daily", "global_daily"]),
                    AIQuotaWindow.window_start < day_start,
                ),
            ),
            AIQuotaWindow.subject.in_([user_id, "global"]),
        )
    )

    try:
        for scope, subject, limit, window_start in subjects:
            statement = (
                insert(AIQuotaWindow)
                .values(
                    scope=scope,
                    subject=subject,
                    window_start=window_start,
                    request_count=attempt_cost,
                )
                .on_conflict_do_update(
                    constraint="uq_ai_quota_window_scope_subject_start",
                    set_={
                        "request_count": AIQuotaWindow.request_count + attempt_cost,
                    },
                )
                .returning(AIQuotaWindow.request_count)
            )
            current_count = await db.scalar(statement)
            if current_count is None or current_count > limit:
                raise AIQuotaExceeded(scope, limit)
        await db.commit()
    except Exception:
        await db.rollback()
        raise
