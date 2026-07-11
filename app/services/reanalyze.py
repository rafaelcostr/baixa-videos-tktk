from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Video, VideoAnalysis, VideoScene
from app.modules.catalog.similarity import persist_fingerprint
from app.modules.intelligence import (
    persist_intelligence,
    run_intelligence_analysis,
    run_intelligence_analysis_image,
)
from app.modules.intelligence.relationships import persist_graph_and_relationships
from app.modules.intelligence.scoring import enrich_media_metadata
from app.modules.plugins.enrich import enrich_intelligence_with_plugins
from app.services.organizer import get_theme_paths


async def reanalyze_video(session: AsyncSession, video_id: int) -> Video | None:
    video = await session.get(Video, video_id)
    if not video or not video.theme:
        return None

    await session.execute(delete(VideoScene).where(VideoScene.video_id == video_id))
    await session.execute(delete(VideoAnalysis).where(VideoAnalysis.video_id == video_id))

    paths = get_theme_paths(video.theme, getattr(video, "source", None))
    source_path = Path(video.normalized_path or video.file_path or "")
    if not source_path.exists():
        return None

    thumb_path = Path(video.thumb_path) if video.thumb_path else None
    media_type = getattr(video, "media_type", None) or "video"

    if media_type == "image":
        intelligence = await asyncio.to_thread(
            run_intelligence_analysis_image,
            theme=video.theme,
            image_path=source_path,
            title=video.title,
            description=video.description,
            tags=video.tags,
            ocr_text=video.ocr_text,
            thumb_path=thumb_path,
        )
    else:
        intelligence = await asyncio.to_thread(
            run_intelligence_analysis,
            theme=video.theme,
            video_stem=source_path.stem.replace("_norm", ""),
            video_path=source_path,
            duration=video.duration,
            title=video.title,
            description=video.description,
            tags=video.tags,
            transcription=video.transcription,
            ocr_text=video.ocr_text,
            thumb_path=thumb_path,
            paths=paths,
        )

    await asyncio.to_thread(
        enrich_intelligence_with_plugins,
        intelligence,
        media_path=source_path,
        media_type=media_type,
        duration=video.duration,
        audio_path=video.audio_path,
        thumb_path=thumb_path,
        title=video.title,
        theme=video.theme,
        likes=video.likes,
        views=video.views,
        shares=video.shares,
        perceptual_hash=video.perceptual_hash,
    )

    await persist_intelligence(session, video, intelligence)
    enrich_media_metadata(
        video,
        source=video.source,
        info=None,
        raw_metadata=video.raw_metadata,
        intelligence=intelligence,
    )
    await persist_fingerprint(session, video, intelligence=intelligence)
    await persist_graph_and_relationships(session, video, intelligence=intelligence)
    video.processing_status = "completed" if not intelligence.error else "partial"
    video.processing_error = intelligence.error
    await session.commit()
    await session.refresh(video)
    return video
