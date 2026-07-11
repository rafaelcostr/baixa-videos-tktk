from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import VideoAnalysis, VideoScene
from app.modules.plugins.enrich import plugin_extras_to_json
from app.services.intelligence import IntelligenceResult
from app.services.search import index_video_fts


async def persist_intelligence(
    session: AsyncSession,
    video,
    intelligence: IntelligenceResult,
) -> None:
    analysis = VideoAnalysis(
        video_id=video.id,
        subtheme=intelligence.subtheme,
        emotion=intelligence.emotion,
        pace=intelligence.pace,
        content_type=intelligence.content_type,
        dominant_color=intelligence.dominant_color,
        objects=intelligence.objects,
        ai_tags=intelligence.ai_tags,
        summary=intelligence.summary,
        embedding_json=intelligence.embedding_json,
        visual_objects=intelligence.visual_objects,
        visual_labels=intelligence.visual_labels,
        visual_embedding_json=intelligence.visual_embedding_json,
        plugin_json=plugin_extras_to_json(intelligence),
    )
    session.add(analysis)

    if intelligence.ai_tags:
        existing_tags = [tag.strip() for tag in (video.tags or "").split(",") if tag.strip()]
        new_tags = [tag.strip() for tag in intelligence.ai_tags.split(",") if tag.strip()]
        video.tags = ",".join(dict.fromkeys([*existing_tags, *new_tags]))

    video.subtheme = intelligence.subtheme

    for scene in intelligence.scenes:
        session.add(
            VideoScene(
                video_id=video.id,
                scene_index=scene.scene_index,
                start_time=scene.start_time,
                end_time=scene.end_time,
                duration=scene.duration,
                file_path=scene.file_path,
                description=scene.description,
                tags=scene.tags,
                objects=scene.objects,
                content_type=scene.content_type,
                emotion=scene.emotion,
                embedding_json=scene.embedding_json,
                visual_objects=scene.visual_objects,
                visual_embedding_json=scene.visual_embedding_json,
            )
        )

    await session.flush()
    await index_video_fts(session, video)
