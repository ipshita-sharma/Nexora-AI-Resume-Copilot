import re
from pathlib import Path
from uuid import uuid4

from app.core.config import get_settings


class StorageProvider:
    async def save_bytes(self, content: bytes, filename: str) -> str:
        settings = get_settings()
        if settings.storage_provider == "cloudinary":
            return await self._cloudinary(content, filename)
        if settings.storage_provider == "s3":
            return await self._s3(content, filename)
        return self._local(content, filename)

    @staticmethod
    def _safe_storage_name(filename: str) -> str:
        basename = Path(filename.replace("\\", "/")).name
        path = Path(basename)
        suffix = path.suffix.lower()
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", path.stem).strip("._-") or "resume"
        return f"{uuid4()}-{stem[:80]}{suffix}"

    @staticmethod
    def _local(content: bytes, filename: str) -> str:
        settings = get_settings()
        upload_dir = Path(settings.local_upload_dir)
        upload_dir.mkdir(parents=True, exist_ok=True)
        path = upload_dir / StorageProvider._safe_storage_name(filename)
        path.write_bytes(content)
        return str(path)

    @staticmethod
    async def _cloudinary(content: bytes, filename: str) -> str:
        try:
            import cloudinary.uploader

            result = cloudinary.uploader.upload(
                content,
                resource_type="raw",
                public_id=StorageProvider._safe_storage_name(filename),
            )
            return str(result["secure_url"])
        except Exception:  # noqa: BLE001 - provider failures intentionally fall back to local storage.
            return StorageProvider._local(content, filename)

    @staticmethod
    async def _s3(content: bytes, filename: str) -> str:
        try:
            import boto3

            settings = get_settings()
            if not settings.s3_bucket:
                return StorageProvider._local(content, filename)
            key = f"resumes/{StorageProvider._safe_storage_name(filename)}"
            client = boto3.client("s3", region_name=settings.aws_region)
            client.put_object(Bucket=settings.s3_bucket, Key=key, Body=content)
            return f"s3://{settings.s3_bucket}/{key}"
        except Exception:  # noqa: BLE001 - provider failures intentionally fall back to local storage.
            return StorageProvider._local(content, filename)
