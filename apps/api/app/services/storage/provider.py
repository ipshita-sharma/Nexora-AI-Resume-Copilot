import mimetypes
import re
from pathlib import Path
from uuid import uuid4

import boto3
from botocore.config import Config

from app.core.config import get_settings


class StorageProviderError(RuntimeError):
    """A durable document store is unavailable or unsafe for this environment."""


class StorageProvider:
    async def save_bytes(self, content: bytes, filename: str) -> str:
        settings = get_settings()
        if settings.storage_provider == "cloudinary":
            return await self._cloudinary(content, filename)
        if settings.storage_provider == "s3":
            return await self._s3(content, filename)
        if settings.app_env in {"staging", "production"}:
            raise StorageProviderError("Local document storage is not allowed outside development")
        return self._local(content, filename)

    @staticmethod
    def _allow_local_fallback() -> bool:
        return get_settings().app_env in {"development", "test"}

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
                type="authenticated",
            )
            return str(result["secure_url"])
        except Exception as exc:
            if StorageProvider._allow_local_fallback():
                return StorageProvider._local(content, filename)
            raise StorageProviderError("Cloud document storage failed") from exc

    @staticmethod
    async def _s3(content: bytes, filename: str) -> str:
        try:
            settings = get_settings()
            if not settings.s3_bucket:
                raise StorageProviderError("S3_BUCKET is required for S3 document storage")
            key = f"resumes/{StorageProvider._safe_storage_name(filename)}"
            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
                config=Config(
                    s3={
                        "addressing_style": "path"
                        if settings.s3_force_path_style
                        else "auto"
                    }
                ),
            )
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            put_args = {
                "Bucket": settings.s3_bucket,
                "Key": key,
                "Body": content,
                "ContentType": content_type,
            }
            if settings.s3_server_side_encryption:
                put_args["ServerSideEncryption"] = "AES256"
            client.put_object(**put_args)
            return f"s3://{settings.s3_bucket}/{key}"
        except StorageProviderError:
            raise
        except Exception as exc:
            if StorageProvider._allow_local_fallback():
                return StorageProvider._local(content, filename)
            raise StorageProviderError("S3 document storage failed") from exc
