from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.config import settings
from app.services.organizer import ensure_theme_dirs, get_theme_paths


class StorageBackend(Protocol):
    name: str

    def ensure_theme_dirs(self, theme: str, source: str | None = None) -> dict[str, Path]: ...

    def get_theme_paths(self, theme: str, source: str | None = None) -> dict[str, Path]: ...

    def public_url(self, path: str | Path | None) -> str | None: ...

    def persist_file(self, local_path: Path, *, key: str | None = None) -> str: ...

    def status(self) -> dict: ...


class LocalStorage:
    name = "local"

    def ensure_theme_dirs(self, theme: str, source: str | None = None) -> dict[str, Path]:
        return ensure_theme_dirs(theme, source)

    def get_theme_paths(self, theme: str, source: str | None = None) -> dict[str, Path]:
        return get_theme_paths(theme, source)

    def public_url(self, path: str | Path | None) -> str | None:
        if not path:
            return None
        raw = Path(path)
        try:
            relative = raw.resolve().relative_to(settings.media_dir.resolve())
            return f"/media/{relative.as_posix()}"
        except ValueError:
            return f"/media/{raw.name}"

    def persist_file(self, local_path: Path, *, key: str | None = None) -> str:
        return str(local_path)

    def status(self) -> dict:
        return {
            "backend": self.name,
            "media_dir": str(settings.media_dir),
            "ready": settings.media_dir.exists(),
        }


class S3Storage:
    """Upload opcional para S3/MinIO. Processamento continua em disco local."""

    name = "s3"

    def __init__(self) -> None:
        self._client = None

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "STORAGE_BACKEND=s3 requer boto3. Instale: pip install boto3"
            ) from exc

        kwargs: dict = {
            "service_name": "s3",
            "aws_access_key_id": settings.s3_access_key or None,
            "aws_secret_access_key": settings.s3_secret_key or None,
            "region_name": settings.s3_region,
        }
        if settings.s3_endpoint_url:
            kwargs["endpoint_url"] = settings.s3_endpoint_url
        self._client = boto3.client(**kwargs)
        return self._client

    def ensure_theme_dirs(self, theme: str, source: str | None = None) -> dict[str, Path]:
        return ensure_theme_dirs(theme, source)

    def get_theme_paths(self, theme: str, source: str | None = None) -> dict[str, Path]:
        return get_theme_paths(theme, source)

    def public_url(self, path: str | Path | None) -> str | None:
        if not path:
            return None
        key = str(path).replace("\\", "/")
        if key.startswith("s3://"):
            key = key.split("/", 3)[-1]
        if settings.s3_public_base_url:
            return f"{settings.s3_public_base_url.rstrip('/')}/{key}"
        return f"s3://{settings.s3_bucket}/{key}"

    def persist_file(self, local_path: Path, *, key: str | None = None) -> str:
        if not local_path.exists():
            return str(local_path)
        object_key = key or local_path.name
        try:
            relative = local_path.resolve().relative_to(settings.media_dir.resolve())
            object_key = relative.as_posix()
        except ValueError:
            pass

        client = self._get_client()
        client.upload_file(str(local_path), settings.s3_bucket, object_key)
        return f"s3://{settings.s3_bucket}/{object_key}"

    def status(self) -> dict:
        ready = bool(settings.s3_bucket)
        detail = None
        try:
            self._get_client()
        except Exception as exc:
            ready = False
            detail = str(exc)
        return {
            "backend": self.name,
            "bucket": settings.s3_bucket,
            "endpoint": settings.s3_endpoint_url or None,
            "ready": ready,
            "detail": detail,
        }


_storage: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage
    if _storage is None:
        backend = (settings.storage_backend or "local").strip().lower()
        _storage = S3Storage() if backend == "s3" else LocalStorage()
    return _storage
