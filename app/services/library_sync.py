from __future__ import annotations

import logging
import time
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    AssetRelationship,
    Video,
    VideoAnalysis,
    VideoComment,
    VideoScene,
)

logger = logging.getLogger(__name__)

_last_sync_monotonic = 0.0
_SYNC_INTERVAL_SECONDS = 15.0


def media_paths_exist(file_path: str | None, normalized_path: str | None) -> bool:
    for raw in (normalized_path, file_path):
        if not raw:
            continue
        try:
            path = Path(raw)
            if path.exists() and path.is_file() and path.stat().st_size > 0:
                return True
        except OSError:
            continue
    return False


def media_on_disk(video: Video) -> bool:
    """True se ainda existe arquivo útil no disco (normalizado ou original)."""
    return media_paths_exist(video.file_path, video.normalized_path)


async def delete_video_cascade(session: AsyncSession, video_id: int) -> None:
    await session.execute(delete(VideoComment).where(VideoComment.video_id == video_id))
    await session.execute(delete(VideoScene).where(VideoScene.video_id == video_id))
    await session.execute(delete(VideoAnalysis).where(VideoAnalysis.video_id == video_id))
    await session.execute(
        delete(AssetRelationship).where(
            (AssetRelationship.source_video_id == video_id)
            | (AssetRelationship.target_video_id == video_id)
        )
    )
    try:
        await session.execute(
            text("DELETE FROM video_fts WHERE video_id = :video_id"),
            {"video_id": video_id},
        )
    except Exception:
        pass
    video = await session.get(Video, video_id)
    if video:
        await session.delete(video)


async def purge_missing_library_videos(
    session: AsyncSession,
    *,
    force: bool = False,
) -> int:
    """
    Remove da biblioteca registros cujo arquivo sumiu da pasta.
    Throttle de 15s para não varrer o disco a cada request.
    """
    global _last_sync_monotonic
    now = time.monotonic()
    if not force and (now - _last_sync_monotonic) < _SYNC_INTERVAL_SECONDS:
        return 0
    _last_sync_monotonic = now

    result = await session.execute(select(Video.id, Video.file_path, Video.normalized_path))
    rows = result.all()
    removed = 0
    for video_id, file_path, normalized_path in rows:
        if media_paths_exist(file_path, normalized_path):
            continue
        logger.info("Biblioteca: removendo id=%s (arquivo ausente no disco)", video_id)
        await delete_video_cascade(session, video_id)
        removed += 1

    if removed:
        await session.commit()
        logger.info("Biblioteca sincronizada: %s itens removidos (arquivo sumiu)", removed)
    return removed


def filter_existing_videos(videos: list[Video]) -> list[Video]:
    return [video for video in videos if media_on_disk(video)]
