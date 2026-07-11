from __future__ import annotations

import shutil
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.config import settings


@dataclass(slots=True)
class StorageUsage:
    used_bytes: int
    limit_bytes: int
    free_bytes: int
    minimum_free_bytes: int
    within_limit: bool
    enough_free_space: bool

    @property
    def ready(self) -> bool:
        return self.within_limit and self.enough_free_space

    def as_dict(self) -> dict:
        return {**asdict(self), "ready": self.ready}

def directory_size(root: Path) -> int:
    total = 0
    if not root.exists():
        return total
    for path in root.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                continue
    return total

def get_storage_usage(root: Path | None = None) -> StorageUsage:
    media_root = (root or settings.media_dir).resolve()
    media_root.mkdir(parents=True, exist_ok=True)
    used = directory_size(media_root)
    free = shutil.disk_usage(media_root).free
    limit = max(0, int(settings.max_storage_gb * 1024**3))
    minimum_free = max(0, int(settings.min_free_disk_gb * 1024**3))
    return StorageUsage(used, limit, free, minimum_free, limit == 0 or used < limit, free >= minimum_free)

def cleanup_old_temp_files(root: Path | None = None, *, older_than_hours: int | None = None, dry_run: bool = True) -> dict:
    """Remove somente arquivos antigos dentro de diretórios chamados `temp`."""
    media_root = (root or settings.media_dir).resolve()
    hours = settings.temp_retention_hours if older_than_hours is None else older_than_hours
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(0, hours))
    files = bytes_found = 0
    if not media_root.exists():
        return {"dry_run": dry_run, "files": 0, "bytes": 0}
    for temp_dir in media_root.rglob("temp"):
        try:
            resolved = temp_dir.resolve()
            resolved.relative_to(media_root)
        except (OSError, ValueError):
            continue
        if not resolved.is_dir():
            continue
        for path in resolved.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                stat = path.stat()
                if datetime.fromtimestamp(stat.st_mtime, timezone.utc) > cutoff:
                    continue
                files += 1
                bytes_found += stat.st_size
                if not dry_run:
                    path.unlink(missing_ok=True)
            except OSError:
                continue
    return {"dry_run": dry_run, "files": files, "bytes": bytes_found}
