import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.ai_quota import AIQuotaWindow
from app.services.ai.quota import AIQuotaExceeded, reserve_ai_quota


async def _create_quota_table(connection) -> None:
    await connection.execute(
        text(
            """
            CREATE TEMP TABLE ai_quota_windows (
                id VARCHAR(36) PRIMARY KEY,
                scope VARCHAR(16) NOT NULL,
                subject VARCHAR(128) NOT NULL,
                window_start TIMESTAMP NOT NULL,
                request_count INTEGER NOT NULL,
                CONSTRAINT uq_ai_quota_window_scope_subject_start
                    UNIQUE (scope, subject, window_start),
                CONSTRAINT ck_ai_quota_window_count_nonnegative
                    CHECK (request_count >= 0)
            ) ON COMMIT PRESERVE ROWS
            """
        )
    )
    await connection.commit()


@pytest.mark.asyncio
async def test_ai_quota_reserves_retry_budget_and_enforces_user_limit(monkeypatch):
    monkeypatch.setenv("AI_USER_REQUESTS_PER_MINUTE", "4")
    monkeypatch.setenv("AI_GLOBAL_REQUESTS_PER_MINUTE", "100")
    monkeypatch.setenv("AI_RETRY_COUNT", "1")
    get_settings.cache_clear()

    from app.db.session import engine

    try:
        async with engine.connect() as connection:
            await _create_quota_table(connection)
            async with AsyncSession(bind=connection, expire_on_commit=False) as session:
                await reserve_ai_quota(session, "synthetic-user")
                await reserve_ai_quota(session, "synthetic-user")
                with pytest.raises(AIQuotaExceeded) as exc_info:
                    await reserve_ai_quota(session, "synthetic-user")

                assert exc_info.value.scope == "user"
                row = await session.scalar(
                    select(AIQuotaWindow).where(
                        AIQuotaWindow.scope == "user",
                        AIQuotaWindow.subject == "synthetic-user",
                    )
                )
                assert row is not None
                assert row.request_count == 4
    finally:
        await engine.dispose()
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_ai_quota_enforces_global_limit_across_users(monkeypatch):
    monkeypatch.setenv("AI_USER_REQUESTS_PER_MINUTE", "100")
    monkeypatch.setenv("AI_GLOBAL_REQUESTS_PER_MINUTE", "4")
    monkeypatch.setenv("AI_RETRY_COUNT", "1")
    get_settings.cache_clear()

    from app.db.session import engine

    try:
        async with engine.connect() as connection:
            await _create_quota_table(connection)
            async with AsyncSession(bind=connection, expire_on_commit=False) as session:
                await reserve_ai_quota(session, "synthetic-user-a")
                await reserve_ai_quota(session, "synthetic-user-b")
                with pytest.raises(AIQuotaExceeded) as exc_info:
                    await reserve_ai_quota(session, "synthetic-user-c")
                assert exc_info.value.scope == "global"
    finally:
        await engine.dispose()
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_ai_quota_enforces_daily_attempt_budget_and_includes_retries(monkeypatch):
    monkeypatch.setenv("AI_USER_REQUESTS_PER_MINUTE", "100")
    monkeypatch.setenv("AI_GLOBAL_REQUESTS_PER_MINUTE", "100")
    monkeypatch.setenv("AI_USER_REQUESTS_PER_DAY", "2")
    monkeypatch.setenv("AI_GLOBAL_REQUESTS_PER_DAY", "100")
    monkeypatch.setenv("AI_RETRY_COUNT", "1")
    get_settings.cache_clear()

    from app.db.session import engine

    try:
        async with engine.connect() as connection:
            await _create_quota_table(connection)
            async with AsyncSession(bind=connection, expire_on_commit=False) as session:
                await reserve_ai_quota(session, "synthetic-daily-user")
                with pytest.raises(AIQuotaExceeded) as exc_info:
                    await reserve_ai_quota(session, "synthetic-daily-user")

                assert exc_info.value.scope == "user_daily"
                row = await session.scalar(
                    select(AIQuotaWindow).where(
                        AIQuotaWindow.scope == "user_daily",
                        AIQuotaWindow.subject == "synthetic-daily-user",
                    )
                )
                assert row is not None
                assert row.request_count == 2
    finally:
        await engine.dispose()
        get_settings.cache_clear()
