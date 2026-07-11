import hashlib
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Video


def compute_file_hash(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def compute_url_hash(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()


async def is_duplicate(
    session: AsyncSession,
    *,
    file_hash: str | None = None,
    url_hash: str | None = None,
) -> bool:
    if file_hash:
        result = await session.execute(select(Video.id).where(Video.file_hash == file_hash))
        if result.scalar_one_or_none() is not None:
            return True

    if url_hash:
        result = await session.execute(select(Video.id).where(Video.url_hash == url_hash))
        if result.scalar_one_or_none() is not None:
            return True

    return False
