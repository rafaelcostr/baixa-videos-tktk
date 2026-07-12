from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    LicenseDistributionResponse,
    MediaClustersResponse,
    MediaGraphResponse,
    MediaObjectsResponse,
    MediaPluginResultsResponse,
    MediaPluginsResponse,
    MediaQualityResponse,
    MediaRecommendRequest,
    MediaRecommendResponse,
    MediaRelationshipsResponse,
    MediaReprocessRequest,
    MediaReprocessResponse,
    MediaStylesResponse,
    SimilarMediaResponse,
)
from app.core.auth import optional_api_key, require_api_key
from app.core.event_bus import emit_event
from app.core.events import MediaEvent
from app.database.db import SessionLocal, get_db
from app.database.models import Video, VideoAnalysis
from app.modules.catalog.agent_api import (
    list_object_explorer,
    list_style_distribution,
    recommend_media,
)
from app.modules.catalog.semantic_cache import get_cache_stats
from app.modules.catalog.similarity import find_similar_videos, list_media_clusters
from app.modules.intelligence import reanalyze_video
from app.modules.intelligence.quality_service import get_license_distribution, get_media_quality
from app.modules.intelligence.relationships import get_video_graph, get_video_relationships
from app.modules.plugins import plugin_status
from app.workers.job_queue import job_queue

router = APIRouter(prefix="/api/media", tags=["media"])


@router.get("/quality/{video_id}", response_model=MediaQualityResponse)
async def get_video_quality(
    video_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    payload = await get_media_quality(session, video_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    return MediaQualityResponse(**payload)


@router.get("/license", response_model=LicenseDistributionResponse)
async def get_license_stats(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    data = await get_license_distribution(session)
    return LicenseDistributionResponse(**data)


@router.get("/similar/{video_id}", response_model=SimilarMediaResponse)
async def get_similar_media(
    video_id: int,
    limit: int = Query(default=12, ge=1, le=50),
    min_score: float | None = Query(default=None, ge=0, le=1),
    same_theme_only: bool = False,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    payload = await find_similar_videos(
        session,
        video_id,
        limit=limit,
        min_score=min_score,
        same_theme_only=same_theme_only,
    )
    if not payload:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    return SimilarMediaResponse(**payload)


@router.get("/clusters", response_model=MediaClustersResponse)
async def get_media_clusters(
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    data = await list_media_clusters(session, limit=limit)
    return MediaClustersResponse(**data)


@router.get("/graph/{video_id}", response_model=MediaGraphResponse)
async def get_media_graph(
    video_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    payload = await get_video_graph(session, video_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    return MediaGraphResponse(**payload)


@router.get("/relationships/{video_id}", response_model=MediaRelationshipsResponse)
async def get_media_relationships(
    video_id: int,
    relation_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    payload = await get_video_relationships(
        session,
        video_id,
        relation_type=relation_type,
        limit=limit,
    )
    if not payload:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")
    return MediaRelationshipsResponse(**payload)


@router.post("/recommend", response_model=MediaRecommendResponse)
async def recommend(
    payload: MediaRecommendRequest,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    data = await recommend_media(
        session,
        query=payload.query,
        theme=payload.theme,
        limit=payload.limit,
        commercial_only=payload.commercial_only,
    )
    return MediaRecommendResponse(**data)


@router.get("/objects", response_model=MediaObjectsResponse)
async def objects_explorer(
    object_name: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    data = await list_object_explorer(session, object_name=object_name, limit=limit)
    return MediaObjectsResponse(**data)


@router.get("/styles", response_model=MediaStylesResponse)
async def styles_distribution(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    data = await list_style_distribution(session)
    return MediaStylesResponse(**data)


@router.post("/reprocess", response_model=MediaReprocessResponse)
async def reprocess_media(
    payload: MediaReprocessRequest,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    video_ids = list(payload.video_ids)
    if payload.theme:
        result = await session.execute(
            select(Video.id).where(Video.theme.ilike(f"%{payload.theme}%")).limit(200)
        )
        video_ids.extend(result.scalars().all())

    unique_ids = list(dict.fromkeys(video_ids))
    if not unique_ids:
        raise HTTPException(status_code=400, detail="Nenhum vídeo para reprocessar")

    async def job():
        async with SessionLocal() as inner:
            for video_id in unique_ids:
                await reanalyze_video(inner, video_id)
                await emit_event(
                    inner,
                    MediaEvent.REPROCESSED,
                    entity_type="video",
                    entity_id=video_id,
                    payload={"video_id": video_id},
                )
            await inner.commit()

    await job_queue.enqueue_task(
        "reprocess",
        {"video_ids": unique_ids},
        job,
        label=f"reprocess-{len(unique_ids)}",
    )
    return MediaReprocessResponse(ok=True, queued=len(unique_ids), video_ids=unique_ids)


@router.get("/cache/stats")
async def cache_stats(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    return await get_cache_stats(session)


@router.get("/plugins", response_model=MediaPluginsResponse)
async def list_media_plugins(
    _: None = Depends(optional_api_key),
):
    plugins = plugin_status()
    return MediaPluginsResponse(
        total=len(plugins),
        enabled_count=sum(1 for item in plugins if item["enabled"]),
        plugins=plugins,
    )


@router.get("/plugins/{video_id}", response_model=MediaPluginResultsResponse)
async def get_video_plugins(
    video_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    import json

    video = await session.get(Video, video_id)
    if not video:
        raise HTTPException(status_code=404, detail="Vídeo não encontrado")

    analysis = await session.scalar(
        select(VideoAnalysis).where(VideoAnalysis.video_id == video_id)
    )
    plugins: dict = {}
    if analysis and analysis.plugin_json:
        try:
            plugins = json.loads(analysis.plugin_json)
        except (TypeError, ValueError, json.JSONDecodeError):
            plugins = {}

    return MediaPluginResultsResponse(video_id=video_id, plugins=plugins)
