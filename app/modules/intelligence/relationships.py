from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import AssetRelationship, Video, VideoAnalysis
from app.modules.catalog.fingerprint import VisualFingerprint
from app.modules.catalog.similarity import find_similar_videos
from app.modules.intelligence.scene_graph import build_media_graph

logger = logging.getLogger(__name__)

RELATION_TYPES = (
    "similar_to",
    "same_author",
    "same_theme",
    "same_source",
    "same_cluster",
    "same_location",
    "same_music",
    "same_person",
    "derived_from",
)


async def _upsert_relationship(
    session: AsyncSession,
    *,
    source_video_id: int,
    target_video_id: int,
    relation_type: str,
    score: float,
    metadata: str | None = None,
) -> None:
    if source_video_id == target_video_id:
        return

    existing = await session.scalar(
        select(AssetRelationship).where(
            AssetRelationship.source_video_id == source_video_id,
            AssetRelationship.target_video_id == target_video_id,
            AssetRelationship.relation_type == relation_type,
        )
    )
    if existing:
        existing.score = score
        existing.metadata_json = metadata
        existing.updated_at = datetime.now(timezone.utc)
        return

    session.add(
        AssetRelationship(
            source_video_id=source_video_id,
            target_video_id=target_video_id,
            relation_type=relation_type,
            score=score,
            metadata_json=metadata,
        )
    )


async def build_relationships_for_video(
    session: AsyncSession,
    video: Video,
    *,
    similar_limit: int = 8,
) -> list[AssetRelationship]:
    await session.execute(
        delete(AssetRelationship).where(AssetRelationship.source_video_id == video.id)
    )

    # similar_to via fingerprint/embeddings
    similar = await find_similar_videos(
        session,
        video.id,
        limit=similar_limit,
        min_score=settings.similarity_min_score,
    )
    if similar:
        for item in similar["items"]:
            await _upsert_relationship(
                session,
                source_video_id=video.id,
                target_video_id=item["video_id"],
                relation_type="similar_to",
                score=float(item["similarity"]),
                metadata=str(item.get("breakdown")),
            )

    # same_author
    if video.author:
        authors = await session.execute(
            select(Video.id).where(
                Video.author == video.author,
                Video.id != video.id,
            ).limit(20)
        )
        for (other_id,) in authors.all():
            await _upsert_relationship(
                session,
                source_video_id=video.id,
                target_video_id=other_id,
                relation_type="same_author",
                score=1.0,
            )

    # same_theme
    if video.theme:
        themes = await session.execute(
            select(Video.id).where(
                Video.theme == video.theme,
                Video.id != video.id,
            ).limit(20)
        )
        for (other_id,) in themes.all():
            await _upsert_relationship(
                session,
                source_video_id=video.id,
                target_video_id=other_id,
                relation_type="same_theme",
                score=0.8,
            )

    # same_source
    source_stmt = select(Video.id).where(Video.source == video.source, Video.id != video.id)
    if video.theme:
        source_stmt = source_stmt.where(Video.theme == video.theme)
    sources = await session.execute(source_stmt.limit(10))
    for (other_id,) in sources.all():
        await _upsert_relationship(
            session,
            source_video_id=video.id,
            target_video_id=other_id,
            relation_type="same_source",
            score=0.5,
        )

    # same_cluster
    if video.cluster_id is not None:
        clustered = await session.execute(
            select(Video.id).where(
                Video.cluster_id == video.cluster_id,
                Video.id != video.id,
            ).limit(20)
        )
        for (other_id,) in clustered.all():
            await _upsert_relationship(
                session,
                source_video_id=video.id,
                target_video_id=other_id,
                relation_type="same_cluster",
                score=0.9,
            )

    # same_music / same_person heurística por tags compartilhadas
    tags = {part.strip().lower() for part in (video.tags or "").split(",") if part.strip()}
    if tags:
        candidates = await session.execute(
            select(Video).where(Video.id != video.id, Video.tags.is_not(None)).limit(80)
        )
        for other in candidates.scalars().all():
            other_tags = {
                part.strip().lower() for part in (other.tags or "").split(",") if part.strip()
            }
            shared = tags & other_tags
            if not shared:
                continue
            score = min(1.0, len(shared) / max(len(tags), 1))
            if any(token in {"music", "musica", "song", "beat", "audio"} for token in shared):
                await _upsert_relationship(
                    session,
                    source_video_id=video.id,
                    target_video_id=other.id,
                    relation_type="same_music",
                    score=score,
                    metadata=",".join(sorted(shared)),
                )
            if any(
                token in {"person", "pessoa", "man", "woman", "homem", "mulher", "influencer"}
                for token in shared
            ):
                await _upsert_relationship(
                    session,
                    source_video_id=video.id,
                    target_video_id=other.id,
                    relation_type="same_person",
                    score=score,
                    metadata=",".join(sorted(shared)),
                )

    await session.flush()
    result = await session.execute(
        select(AssetRelationship).where(AssetRelationship.source_video_id == video.id)
    )
    return list(result.scalars().all())


async def get_video_graph(session: AsyncSession, video_id: int) -> dict | None:
    video = await session.get(Video, video_id)
    if not video:
        return None

    analysis = await session.scalar(
        select(VideoAnalysis).where(VideoAnalysis.video_id == video_id)
    )

    if video.graph_json:
        import json

        try:
            payload = json.loads(video.graph_json)
            payload["video_id"] = video_id
            return payload
        except json.JSONDecodeError:
            pass

    from app.database.models import VideoScene

    scenes = list(
        (
            await session.execute(
                select(VideoScene)
                .where(VideoScene.video_id == video_id)
                .order_by(VideoScene.scene_index.asc())
            )
        )
        .scalars()
        .all()
    )

    fingerprint = VisualFingerprint.from_json(video.fingerprint_json)
    graph = build_media_graph(
        video_id=video.id,
        theme=video.theme,
        title=video.title,
        author=video.author,
        source=video.source,
        emotion=analysis.emotion if analysis else None,
        content_type=analysis.content_type if analysis else None,
        dominant_color=analysis.dominant_color if analysis else None,
        objects=analysis.objects if analysis else None,
        visual_objects=analysis.visual_objects if analysis else None,
        tags=video.tags,
        motion_score=fingerprint.motion_score if fingerprint else None,
        scenes=[
            {
                "scene_index": scene.scene_index,
                "start_time": scene.start_time,
                "end_time": scene.end_time,
                "duration": scene.duration,
                "objects": scene.objects,
                "visual_objects": scene.visual_objects,
                "emotion": scene.emotion,
                "content_type": scene.content_type,
                "tags": scene.tags,
                "description": scene.description,
            }
            for scene in scenes
        ],
    )
    return graph.to_dict()


async def get_video_relationships(
    session: AsyncSession,
    video_id: int,
    *,
    relation_type: str | None = None,
    limit: int = 50,
) -> dict | None:
    video = await session.get(Video, video_id)
    if not video:
        return None

    stmt = (
        select(AssetRelationship, Video)
        .join(Video, Video.id == AssetRelationship.target_video_id)
        .where(AssetRelationship.source_video_id == video_id)
        .order_by(AssetRelationship.score.desc())
        .limit(limit)
    )
    if relation_type:
        stmt = stmt.where(AssetRelationship.relation_type == relation_type)

    rows = (await session.execute(stmt)).all()
    items = [
        {
            "relation_type": rel.relation_type,
            "score": rel.score,
            "target_video_id": target.id,
            "title": target.title,
            "theme": target.theme,
            "source": target.source,
            "thumb_path": target.thumb_path,
            "media_score": target.media_score,
            "metadata": rel.metadata_json,
        }
        for rel, target in rows
    ]

    by_type: dict[str, int] = {}
    for item in items:
        by_type[item["relation_type"]] = by_type.get(item["relation_type"], 0) + 1

    return {
        "video_id": video_id,
        "total": len(items),
        "by_type": by_type,
        "items": items,
    }


async def persist_graph_and_relationships(
    session: AsyncSession,
    video: Video,
    *,
    intelligence=None,
) -> dict:
    from app.database.models import VideoScene
    from app.modules.catalog.fingerprint import VisualFingerprint

    scenes = list(
        (
            await session.execute(
                select(VideoScene)
                .where(VideoScene.video_id == video.id)
                .order_by(VideoScene.scene_index.asc())
            )
        )
        .scalars()
        .all()
    )

    fingerprint = VisualFingerprint.from_json(video.fingerprint_json)
    motion = fingerprint.motion_score if fingerprint else None

    graph = build_media_graph(
        video_id=video.id,
        theme=video.theme,
        title=video.title,
        author=video.author,
        source=video.source,
        emotion=getattr(intelligence, "emotion", None),
        content_type=getattr(intelligence, "content_type", None),
        dominant_color=getattr(intelligence, "dominant_color", None),
        objects=getattr(intelligence, "objects", None),
        visual_objects=getattr(intelligence, "visual_objects", None),
        tags=video.tags,
        motion_score=motion,
        scenes=[
            {
                "scene_index": scene.scene_index,
                "start_time": scene.start_time,
                "end_time": scene.end_time,
                "duration": scene.duration,
                "objects": scene.objects,
                "visual_objects": scene.visual_objects,
                "emotion": scene.emotion,
                "content_type": scene.content_type,
                "tags": scene.tags,
                "description": scene.description,
            }
            for scene in scenes
        ],
    )

    video.graph_json = graph.to_json()

    # Atualiza graph_json por cena
    scene_by_index = {scene.scene_index: scene for scene in scenes}
    for scene_graph in graph.scenes:
        db_scene = scene_by_index.get(scene_graph.scene_index)
        if db_scene:
            db_scene.graph_json = scene_graph.to_json()

    relationships = await build_relationships_for_video(session, video)
    await session.flush()
    return {
        "graph": graph.to_dict(),
        "relationships": len(relationships),
    }
