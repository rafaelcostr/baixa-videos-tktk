from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import VideoResponse
from app.core.auth import require_api_key
from app.database.db import SessionLocal, get_db
from app.database.models import Video
from app.modules.intelligence import reanalyze_video
from app.workers.job_queue import job_queue

router = APIRouter(prefix="/api/videos", tags=["videos"])


@router.get("", response_model=list[VideoResponse])
async def list_videos(
    theme: str | None = None,
    source: str | None = None,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_db),
):
    from app.services.library_sync import filter_existing_videos, purge_missing_library_videos

    await purge_missing_library_videos(session)

    stmt = select(Video).order_by(Video.created_at.desc())
    if theme:
        stmt = stmt.where(Video.theme.ilike(f"%{theme}%"))
    if source:
        stmt = stmt.where(Video.source == source)

    result = await session.execute(stmt.limit(limit + 50).offset(offset))
    return filter_existing_videos(list(result.scalars().all()))[:limit]


@router.get("/{video_id}", response_model=VideoResponse)
async def get_video(video_id: int, session: AsyncSession = Depends(get_db)):
    from app.services.library_sync import delete_video_cascade, media_on_disk

    video = await session.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    if not media_on_disk(video):
        await delete_video_cascade(session, video_id)
        await session.commit()
        raise HTTPException(status_code=404, detail="Arquivo removido do disco")
    return video


@router.post("/{video_id}/reanalyze", response_model=VideoResponse)
async def reanalyze_video_endpoint(
    video_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    video = await session.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")

    async def job():
        async with SessionLocal() as inner:
            await reanalyze_video(inner, video_id)

    await job_queue.enqueue_task(
        "reanalyze", {"video_id": video_id}, job, label=f"reanalyze-{video_id}"
    )
    video.processing_status = "processing"
    await session.commit()
    await session.refresh(video)
    return video
