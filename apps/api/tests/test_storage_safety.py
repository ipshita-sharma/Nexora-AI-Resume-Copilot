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


@pytest.mark.asyncio
async def test_supabase_s3_uses_explicit_endpoint_credentials_and_no_sse(monkeypatch):
    captured: dict = {}

    class FakeClient:
        def put_object(self, **kwargs):
            captured["put"] = kwargs

    def fake_client(service_name, **kwargs):
        captured["client"] = (service_name, kwargs)
        return FakeClient()

    monkeypatch.setattr(provider.boto3, "client", fake_client)
    monkeypatch.setattr(
        provider,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            storage_provider="s3",
            s3_bucket="private-nexora",
            s3_endpoint_url="https://project-ref.storage.supabase.co/storage/v1/s3",
            s3_force_path_style=True,
            s3_server_side_encryption=False,
            aws_access_key_id="synthetic-access-key",
            aws_secret_access_key="synthetic-secret-key",
            aws_region="ap-south-1",
        ),
    )

    result = await provider.StorageProvider().save_bytes(b"%PDF-synthetic", "resume.pdf")

    assert result.startswith("s3://private-nexora/resumes/")
    service_name, client_kwargs = captured["client"]
    assert service_name == "s3"
    assert client_kwargs["endpoint_url"].endswith("/storage/v1/s3")
    assert client_kwargs["aws_access_key_id"] == "synthetic-access-key"
    assert client_kwargs["aws_secret_access_key"] == "synthetic-secret-key"
    assert client_kwargs["region_name"] == "ap-south-1"
    assert client_kwargs["config"].s3["addressing_style"] == "path"
    assert captured["put"]["ContentType"] == "application/pdf"
    assert "ServerSideEncryption" not in captured["put"]
