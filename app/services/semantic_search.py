from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.text import merge_csv_field
from app.database.models import Video, VideoAnalysis, VideoScene
from app.services.embeddings import (
    embed_clip_text,
    embed_text,
    embedding_from_json,
    hybrid_score,
)
from app.services.search import search_videos


async def semantic_search(
    session: AsyncSession,
    query: str,
    *,
    theme: str | None = None,
    source: str | None = None,
    language: str | None = None,
    limit: int = 50,
    offset: int = 0,
    use_cache: bool = True,
) -> tuple[list[dict], int]:
    if use_cache:
        from app.modules.catalog.semantic_cache import get_cached_search, set_cached_search

        cached = await get_cached_search(
            session,
            query,
            theme=theme,
            source=source,
            language=language,
            limit=limit,
            offset=offset,
        )
        if cached:
            items, total, _, _ = cached
            await session.commit()
            return items, total

    items, total = await _semantic_search_uncached(
        session,
        query,
        theme=theme,
        source=source,
        language=language,
        limit=limit,
        offset=offset,
    )

    if use_cache:
        from app.modules.catalog.semantic_cache import set_cached_search

        await set_cached_search(
            session,
            query,
            theme=theme,
            source=source,
            language=language,
            limit=limit,
            offset=offset,
            items=items,
            total=total,
        )
        await session.commit()

    return items, total


async def _semantic_search_uncached(
    session: AsyncSession,
    query: str,
    *,
    theme: str | None = None,
    source: str | None = None,
    language: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int]:
    query_vector = embed_text(query)
    query_clip_vector = embed_clip_text(query)

    if not query_vector and not query_clip_vector:
        videos, total = await search_videos(
            session,
            query,
            theme=theme,
            source=source,
            language=language,
            limit=limit,
            offset=offset,
        )
        return [_video_hit(video, score=0.0) for video in videos], total

    from app.services.library_sync import media_on_disk, purge_missing_library_videos

    await purge_missing_library_videos(session)

    stmt = (
        select(Video, VideoAnalysis)
        .outerjoin(VideoAnalysis, VideoAnalysis.video_id == Video.id)
        .order_by(Video.created_at.desc())
    )
    if theme:
        stmt = stmt.where(Video.theme.ilike(f"%{theme}%"))
    if source:
        stmt = stmt.where(Video.source == source)
    if language:
        stmt = stmt.where(or_(Video.language == language, Video.language.is_(None)))

    rows = (await session.execute(stmt)).all()
    ranked: list[dict] = []

    for video, analysis in rows:
        if not media_on_disk(video):
            continue
        text_vector = embedding_from_json(analysis.embedding_json if analysis else None)
        visual_vector = embedding_from_json(analysis.visual_embedding_json if analysis else None)
        score = hybrid_score(
            text_vector,
            visual_vector,
            query_vector,
            query_clip_vector,
            visual_weight=settings.hybrid_search_visual_weight,
        )

        if score <= 0 and query.lower() not in (video.title or "").lower():
            corpus = " ".join(
                filter(
                    None,
                    [
                        video.title,
                        video.description,
                        video.tags,
                        video.transcription,
                        video.ocr_text,
                        analysis.ai_tags if analysis else None,
                        analysis.visual_labels if analysis else None,
                        analysis.visual_objects if analysis else None,
                    ],
                )
            ).lower()
            if any(token in corpus for token in query.lower().split()):
                score = 0.35

        if score <= 0:
            continue

        ranked.append(_video_hit(video, analysis=analysis, score=score))

    scene_rows = (
        await session.execute(
            select(VideoScene, Video, VideoAnalysis)
            .join(Video, Video.id == VideoScene.video_id)
            .outerjoin(VideoAnalysis, VideoAnalysis.video_id == Video.id)
        )
    ).all()

    for scene, video, analysis in scene_rows:
        if not media_on_disk(video):
            continue
        text_vector = embedding_from_json(scene.embedding_json)
        visual_vector = embedding_from_json(
            scene.visual_embedding_json
            or (analysis.visual_embedding_json if analysis else None)
        )
        score = hybrid_score(
            text_vector,
            visual_vector,
            query_vector,
            query_clip_vector,
            visual_weight=settings.hybrid_search_visual_weight,
        )
        if score <= 0.2:
            continue
        if theme and (video.theme or "").lower().find(theme.lower()) < 0:
            continue
        if source and video.source != source:
            continue

        ranked.append(
            {
                "type": "scene",
                "score": round(score, 4),
                "video_id": video.id,
                "scene_id": scene.id,
                "theme": video.theme,
                "title": video.title,
                "source": video.source,
                "duration": scene.duration,
                "start_time": scene.start_time,
                "end_time": scene.end_time,
                "width": video.width,
                "height": video.height,
                "file_path": scene.file_path,
                "description": scene.description,
                "tags": scene.tags,
                "objects": merge_csv_field(scene.objects, scene.visual_objects),
                "content_type": scene.content_type,
                "emotion": scene.emotion,
                "visual_labels": analysis.visual_labels if analysis else None,
                "thumb_path": video.thumb_path,
                "media_score": video.media_score,
                "license_type": video.license_type,
            }
        )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    total = len(ranked)
    return ranked[offset : offset + limit], total


def _video_hit(video: Video, analysis: VideoAnalysis | None = None, score: float = 0.0) -> dict:
    return {
        "type": "video",
        "score": round(score, 4),
        "video_id": video.id,
        "scene_id": None,
        "theme": video.theme,
        "title": video.title,
        "source": video.source,
        "duration": video.duration,
        "start_time": None,
        "end_time": None,
        "width": video.width,
        "height": video.height,
        "file_path": video.normalized_path or video.file_path,
        "description": analysis.summary if analysis else video.description,
        "tags": analysis.ai_tags if analysis else video.tags,
        "objects": merge_csv_field(
            analysis.objects if analysis else None,
            analysis.visual_objects if analysis else None,
        ),
        "content_type": analysis.content_type if analysis else None,
        "emotion": analysis.emotion if analysis else None,
        "visual_labels": analysis.visual_labels if analysis else None,
        "thumb_path": video.thumb_path,
        "media_score": video.media_score,
        "license_type": video.license_type,
    }
