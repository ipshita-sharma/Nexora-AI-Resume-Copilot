from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Nexora AI"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/copilot"
    sync_database_url: str = "postgresql://postgres:postgres@localhost:5432/copilot"

    backend_cors_origins: str = "http://localhost:3000"
    rate_limit_per_minute: int = Field(default=60, ge=10, le=1000)
    max_upload_size_bytes: int = Field(default=5_242_880, ge=1024, le=52_428_800)
    max_resume_text_chars: int = Field(default=50_000, ge=1_000, le=500_000)
    ai_request_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    ai_retry_count: int = Field(default=1, ge=0, le=3)
    ai_user_requests_per_minute: int = Field(default=4, ge=1, le=100)
    ai_global_requests_per_minute: int = Field(default=8, ge=1, le=1_000)
    ai_user_requests_per_day: int = Field(default=20, ge=1, le=100_000)
    ai_global_requests_per_day: int = Field(default=80, ge=1, le=100_000)
    db_pool_size: int = Field(default=3, ge=1, le=20)
    db_max_overflow: int = Field(default=2, ge=0, le=20)

    clerk_jwt_issuer: str | None = None
    clerk_jwks_url: str | None = None
    clerk_secret_key: str | None = None
    clerk_jwt_key: str | None = None
    clerk_authorized_parties: str | None = None
    clerk_audience: str | None = None
    clerk_hosted_demo: bool = False
    allow_anonymous_demo: bool = False

    ai_provider: Literal["mock", "openai", "gemini", "groq"] = "groq"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    google_api_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_fast_model: str = "openai/gpt-oss-20b"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    enable_sentence_transformers: bool = False

    storage_provider: Literal["local", "cloudinary", "s3"] = "local"
    local_upload_dir: str = "uploads"
    cloudinary_url: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_region: str = "us-east-1"
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_force_path_style: bool = False
    s3_server_side_encryption: bool = True

    @computed_field
    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]

    @computed_field
    @property
    def authorized_parties(self) -> list[str]:
        return [
            origin.strip()
            for origin in (self.clerk_authorized_parties or "").split(",")
            if origin.strip()
        ]

    @model_validator(mode="after")
    def validate_auth_configuration(self) -> "Settings":
        secure_environment = self.app_env in {"staging", "production"}
        if self.allow_anonymous_demo and secure_environment:
            raise ValueError("ALLOW_ANONYMOUS_DEMO is only permitted in local development/test")
        if secure_environment:
            if not self.clerk_jwt_issuer:
                raise ValueError("CLERK_JWT_ISSUER is required outside local development")
            if not (self.clerk_secret_key or self.clerk_jwt_key):
                raise ValueError("CLERK_SECRET_KEY or CLERK_JWT_KEY is required outside local development")
            if not self.authorized_parties:
                raise ValueError("CLERK_AUTHORIZED_PARTIES is required outside local development")
        if self.clerk_hosted_demo:
            if self.app_env != "production":
                raise ValueError("CLERK_HOSTED_DEMO is only supported with APP_ENV=production")
            issuer = (self.clerk_jwt_issuer or "").rstrip("/")
            if not issuer.startswith("https://") or not issuer.endswith(".clerk.accounts.dev"):
                raise ValueError(
                    "CLERK_HOSTED_DEMO requires a Clerk Development issuer ending in "
                    ".clerk.accounts.dev"
                )
            if self.clerk_secret_key and not self.clerk_secret_key.startswith("sk_test_"):
                raise ValueError("CLERK_HOSTED_DEMO requires a Clerk Development secret key")
        if self.app_env in {"staging", "production"} and self.storage_provider == "local":
            raise ValueError("STORAGE_PROVIDER=local is not allowed outside local development")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
