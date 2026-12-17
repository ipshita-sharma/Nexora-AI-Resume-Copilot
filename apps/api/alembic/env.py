import asyncio
import os
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app import models  # noqa: F401
from app.core.config import get_settings
from app.db.base import Base
from app.db.urls import normalize_asyncpg_url

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
database_url = normalize_asyncpg_url(os.getenv("ALEMBIC_DATABASE_URL") or settings.database_url)
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    server_settings = {}
    for environment_name, setting_name in (
        ("ALEMBIC_LOCK_TIMEOUT_MS", "lock_timeout"),
        ("ALEMBIC_STATEMENT_TIMEOUT_MS", "statement_timeout"),
    ):
        raw_timeout = os.getenv(environment_name)
        if raw_timeout is not None:
            if not raw_timeout.isdecimal():
                raise ValueError(f"{environment_name} must contain milliseconds as digits")
            server_settings[setting_name] = f"{int(raw_timeout)}ms"

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args={"server_settings": server_settings} if server_settings else {},
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
