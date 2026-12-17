from types import SimpleNamespace

import pytest

from app.services.storage import provider


@pytest.mark.asyncio
async def test_production_never_falls_back_to_local_storage(monkeypatch):
    monkeypatch.setattr(
        provider,
        "get_settings",
        lambda: SimpleNamespace(app_env="production", storage_provider="local"),
    )

    with pytest.raises(provider.StorageProviderError):
        await provider.StorageProvider().save_bytes(b"synthetic", "resume.pdf")


@pytest.mark.asyncio
async def test_s3_requires_a_bucket_in_production(monkeypatch):
    monkeypatch.setattr(
        provider,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            storage_provider="s3",
            s3_bucket=None,
            aws_region="us-east-1",
        ),
    )

    with pytest.raises(provider.StorageProviderError):
        await provider.StorageProvider().save_bytes(b"synthetic", "resume.pdf")
