import pytest
from sqlalchemy.dialects.postgresql.asyncpg import dialect
from sqlalchemy.engine import make_url

from app.db.urls import normalize_asyncpg_url


def test_neon_asyncpg_url_translates_tls_and_drops_libpq_channel_binding():
    source = (
        "postgresql+asyncpg://user:password@ep-example.neon.tech/copilot"
        "?sslmode=require&channel_binding=require"
    )

    normalized = normalize_asyncpg_url(source)
    _args, kwargs = dialect().create_connect_args(make_url(normalized))

    assert "sslmode" not in kwargs
    assert kwargs["ssl"] == "require"
    assert "channel_binding" not in kwargs
    assert "password" not in make_url(normalized).render_as_string(hide_password=True)


def test_local_asyncpg_url_remains_unchanged_without_neon_options():
    source = "postgresql+asyncpg://postgres:postgres@localhost:5432/copilot"
    assert normalize_asyncpg_url(source) == source


def test_conservative_pool_defaults_are_explicit(monkeypatch):
    monkeypatch.delenv("DB_POOL_SIZE", raising=False)
    monkeypatch.delenv("DB_MAX_OVERFLOW", raising=False)
    from app.core.config import Settings

    settings = Settings(_env_file=None)
    assert settings.db_pool_size == 3
    assert settings.db_max_overflow == 2


def test_production_hosted_demo_accepts_explicit_clerk_development_configuration(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CLERK_HOSTED_DEMO", "true")
    monkeypatch.setenv("CLERK_JWT_ISSUER", "https://nexora.clerk.accounts.dev")
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_synthetic")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "https://nexora.vercel.app")
    monkeypatch.setenv("STORAGE_PROVIDER", "s3")
    monkeypatch.setenv("S3_BUCKET", "private-nexora")

    settings = Settings(_env_file=None)

    assert settings.app_env == "production"
    assert settings.clerk_hosted_demo is True
    assert settings.allow_anonymous_demo is False


def test_hosted_demo_rejects_non_development_clerk_issuer(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CLERK_HOSTED_DEMO", "true")
    monkeypatch.setenv("CLERK_JWT_ISSUER", "https://clerk.example.com")
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_synthetic")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "https://nexora.vercel.app")
    monkeypatch.setenv("STORAGE_PROVIDER", "s3")
    monkeypatch.setenv("S3_BUCKET", "private-nexora")

    with pytest.raises(ValueError, match="CLERK_HOSTED_DEMO"):
        Settings(_env_file=None)
