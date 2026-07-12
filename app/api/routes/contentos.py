from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    ContentOSBatchRequest,
    ContentOSBatchResponse,
    ContentOSClipItem,
    ContentOSClipRequest,
    ContentOSClipResponse,
    SceneResponse,
    SyncResponse,
    VideoResponse,
)
from app.core.auth import optional_api_key
from app.database.db import SessionLocal, get_db
from app.database.models import Video, VideoAnalysis, VideoScene
from app.modules.intelligence.license import is_commercial_safe
from app.services.dashboard import get_sync_payload
from app.services.reanalyze import reanalyze_video
from app.services.semantic_search import semantic_search
from app.workers.job_queue import job_queue

router = APIRouter(prefix="/api/contentos", tags=["contentos"])


@router.get("/sync", response_model=SyncResponse)
async def sync_events(
    since: str | None = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    from datetime import datetime

    since_dt = datetime.fromisoformat(since) if since else None
    data = await get_sync_payload(session, since=since_dt, limit=limit)
    return SyncResponse(**data)


@router.post("/clips", response_model=ContentOSClipResponse)
async def query_clips(
    payload: ContentOSClipRequest,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    items = await _resolve_clips(session, payload)
    return ContentOSClipResponse(total=len(items), items=items)


@router.post("/clips/batch", response_model=ContentOSBatchResponse)
async def query_clips_batch(
    payload: ContentOSBatchRequest,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    results = []
    for request in payload.requests:
        items = await _resolve_clips(session, request)
        results.append(ContentOSClipResponse(total=len(items), items=items))
    return ContentOSBatchResponse(results=results)


@router.get("/video/{video_id}/scenes", response_model=list[SceneResponse])
async def list_video_scenes(
    video_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    video = await session.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")

    from sqlalchemy import select

    result = await session.execute(
        select(VideoScene)
        .where(VideoScene.video_id == video_id)
        .order_by(VideoScene.scene_index.asc())
    )
    return list(result.scalars().all())


@router.post("/video/{video_id}/reanalyze", response_model=VideoResponse)
async def reanalyze_contentos_video(
    video_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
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


async def _resolve_clips(session: AsyncSession, payload: ContentOSClipRequest) -> list[ContentOSClipItem]:
    if payload.query.strip():
        hits, _ = await semantic_search(
            session,
            payload.query,
            theme=payload.theme,
            source=payload.source,
            language=payload.language,
            limit=payload.limit * 3,
            offset=0,
        )
        filtered = _filter_hits(hits, payload)
        return [ContentOSClipItem(**item) for item in filtered[: payload.limit]]

    from sqlalchemy import and_, or_, select

    stmt = (
        select(VideoScene, Video, VideoAnalysis)
        .join(Video, Video.id == VideoScene.video_id)
        .outerjoin(VideoAnalysis, VideoAnalysis.video_id == Video.id)
    )

    conditions = []
    if payload.theme:
        conditions.append(Video.theme.ilike(f"%{payload.theme}%"))
    if payload.source:
        conditions.append(Video.source == payload.source)
    if payload.language:
        conditions.append(or_(Video.language == payload.language, Video.language.is_(None)))
    if payload.content_type:
        conditions.append(
            or_(
                VideoScene.content_type == payload.content_type,
                VideoAnalysis.content_type == payload.content_type,
            )
        )
    if payload.emotion:
        conditions.append(
            or_(VideoScene.emotion == payload.emotion, VideoAnalysis.emotion == payload.emotion)
        )
    if payload.pace:
        conditions.append(VideoAnalysis.pace == payload.pace)
    if payload.dominant_color:
        conditions.append(VideoAnalysis.dominant_color == payload.dominant_color)
    if payload.min_duration is not None:
        conditions.append(VideoScene.duration >= payload.min_duration)
    if payload.max_duration is not None:
        conditions.append(VideoScene.duration <= payload.max_duration)
    if payload.min_width:
        conditions.append(Video.width >= payload.min_width)
    if payload.min_height:
        conditions.append(Video.height >= payload.min_height)
    if payload.license_type:
        conditions.append(Video.license_type == payload.license_type)
    if payload.min_media_score is not None:
        conditions.append(Video.media_score >= payload.min_media_score)
    if payload.commercial_only:
        conditions.append(
            Video.license_type.in_(["royalty_free", "commercial", "creative_commons"])
        )

    if conditions:
        stmt = stmt.where(and_(*conditions))

    rows = (await session.execute(stmt.order_by(VideoScene.created_at.desc()).limit(payload.limit * 5))).all()

    items: list[ContentOSClipItem] = []
    for scene, video, analysis in rows:
        if payload.objects:
            haystack = f"{scene.objects or ''},{scene.visual_objects or ''},{analysis.objects if analysis else ''},{analysis.visual_objects if analysis else ''}".lower()
            if not any(obj.lower() in haystack for obj in payload.objects):
                continue

        items.append(
            ContentOSClipItem(
                video_id=video.id,
                scene_id=scene.id,
                theme=video.theme,
                title=video.title,
                source=video.source,
                duration=scene.duration,
                start_time=scene.start_time,
                end_time=scene.end_time,
                width=video.width,
                height=video.height,
                file_path=scene.file_path or video.normalized_path or video.file_path,
                thumb_path=video.thumb_path,
                content_type=scene.content_type or (analysis.content_type if analysis else None),
                emotion=scene.emotion or (analysis.emotion if analysis else None),
                tags=scene.tags or (analysis.ai_tags if analysis else video.tags),
                objects=scene.objects or (analysis.objects if analysis else None),
                visual_labels=analysis.visual_labels if analysis else None,
                description=scene.description or (analysis.summary if analysis else video.description),
                score=video.media_score or 1.0,
                media_score=video.media_score,
                license_type=video.license_type,
            )
        )
        if len(items) >= payload.limit:
            break

    return items


def _filter_hits(hits: list[dict], payload: ContentOSClipRequest) -> list[dict]:
    filtered: list[dict] = []
    for hit in hits:
        duration = hit.get("duration") or 0
        if payload.min_duration is not None and duration < payload.min_duration:
            continue
        if payload.max_duration is not None and duration > payload.max_duration:
            continue
        if payload.content_type and hit.get("content_type") != payload.content_type:
            continue
        if payload.emotion and hit.get("emotion") != payload.emotion:
            continue
        if payload.objects:
            haystack = (hit.get("objects") or "").lower()
            if not any(obj.lower() in haystack for obj in payload.objects):
                continue
        if payload.min_width:
            width = hit.get("width") or 0
            if width < payload.min_width:
                continue
        if payload.min_height:
            height = hit.get("height") or 0
            if height < payload.min_height:
                continue
        if payload.license_type and hit.get("license_type") != payload.license_type:
            continue
        if payload.min_media_score is not None:
            media_score = hit.get("media_score")
            if media_score is None or media_score < payload.min_media_score:
                continue
        if payload.commercial_only and not is_commercial_safe(hit.get("license_type")):
            continue
        filtered.append(hit)
    return filtered
