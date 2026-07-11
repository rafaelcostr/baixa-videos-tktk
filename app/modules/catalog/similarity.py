from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import Video, VideoAnalysis
from app.modules.catalog.fingerprint import VisualFingerprint, build_visual_fingerprint
from app.services.embeddings import cosine_similarity
from app.services.perceptual_dedup import hamming_distance

logger = logging.getLogger(__name__)


def _phash_similarity(hash_a: str | None, hash_b: str | None) -> float:
    if not hash_a or not hash_b:
        return 0.0
    distance = float(hamming_distance(hash_a, hash_b))
    threshold = max(settings.perceptual_hash_threshold, 1)
    # Distância 0 = 1.0; acima do threshold cai rápido
    return max(0.0, 1.0 - (distance / (threshold * 2.0)))


def _histogram_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return cosine_similarity(a, b)


def _object_similarity(a: dict[str, int], b: dict[str, int]) -> float:
    if not a or not b:
        return 0.0
    keys = set(a) | set(b)
    if not keys:
        return 0.0
    shared = sum(min(a.get(key, 0), b.get(key, 0)) for key in keys)
    total = sum(max(a.get(key, 0), b.get(key, 0)) for key in keys)
    return shared / total if total else 0.0


def _motion_similarity(a: float, b: float) -> float:
    return max(0.0, 1.0 - abs(a - b))


def fingerprint_similarity(left: VisualFingerprint, right: VisualFingerprint) -> dict[str, float]:
    clip = cosine_similarity(left.clip_embedding or [], right.clip_embedding or [])
    phash = _phash_similarity(left.perceptual_hash, right.perceptual_hash)
    color = _histogram_similarity(left.color_histogram, right.color_histogram)
    objects = _object_similarity(left.object_histogram, right.object_histogram)
    motion = _motion_similarity(left.motion_score, right.motion_score)

    total = (
        clip * settings.similarity_clip_weight
        + phash * settings.similarity_phash_weight
        + color * settings.similarity_color_weight
        + objects * settings.similarity_object_weight
        + motion * settings.similarity_motion_weight
    )

    return {
        "clip": round(float(clip), 4),
        "phash": round(float(phash), 4),
        "color": round(float(color), 4),
        "objects": round(float(objects), 4),
        "motion": round(float(motion), 4),
        "total": round(float(total), 4),
    }


def _fingerprint_from_video(video: Video, analysis: VideoAnalysis | None) -> VisualFingerprint:
    stored = VisualFingerprint.from_json(getattr(video, "fingerprint_json", None))
    if stored and (stored.clip_embedding or stored.perceptual_hash or stored.color_histogram):
        return stored

    thumb = Path(video.thumb_path) if video.thumb_path else None
    media = Path(video.normalized_path or video.file_path or "")
    return build_visual_fingerprint(
        thumb_path=thumb,
        media_path=media if media.exists() else None,
        media_type=video.media_type or "video",
        perceptual_hash=video.perceptual_hash,
        visual_embedding_json=analysis.visual_embedding_json if analysis else None,
        objects=analysis.objects if analysis else None,
        visual_objects=analysis.visual_objects if analysis else None,
    )


async def find_similar_videos(
    session: AsyncSession,
    video_id: int,
    *,
    limit: int = 12,
    min_score: float | None = None,
    same_theme_only: bool = False,
) -> dict | None:
    video = await session.get(Video, video_id)
    if not video:
        return None

    analysis = await session.scalar(
        select(VideoAnalysis).where(VideoAnalysis.video_id == video_id)
    )
    source_fp = _fingerprint_from_video(video, analysis)
    threshold = min_score if min_score is not None else settings.similarity_min_score

    stmt = (
        select(Video, VideoAnalysis)
        .outerjoin(VideoAnalysis, VideoAnalysis.video_id == Video.id)
        .where(Video.id != video_id)
    )
    if same_theme_only and video.theme:
        stmt = stmt.where(Video.theme == video.theme)

    rows = (await session.execute(stmt)).all()
    ranked: list[dict] = []

    for other, other_analysis in rows:
        other_fp = _fingerprint_from_video(other, other_analysis)
        scores = fingerprint_similarity(source_fp, other_fp)
        if scores["total"] < threshold:
            continue
        ranked.append(
            {
                "video_id": other.id,
                "title": other.title,
                "theme": other.theme,
                "source": other.source,
                "media_type": other.media_type,
                "thumb_path": other.thumb_path,
                "media_score": other.media_score,
                "license_type": other.license_type,
                "cluster_id": other.cluster_id,
                "similarity": scores["total"],
                "breakdown": scores,
            }
        )

    ranked.sort(key=lambda item: item["similarity"], reverse=True)
    return {
        "video_id": video.id,
        "title": video.title,
        "theme": video.theme,
        "source": video.source,
        "total": len(ranked[:limit]),
        "items": ranked[:limit],
    }


async def list_media_clusters(session: AsyncSession, *, limit: int = 50) -> dict:
    result = await session.execute(
        select(
            Video.cluster_id,
            func.count(Video.id),
            func.group_concat(Video.id),
            func.min(Video.theme),
        )
        .where(Video.cluster_id.is_not(None))
        .group_by(Video.cluster_id)
        .order_by(func.count(Video.id).desc())
        .limit(limit)
    )

    clusters: list[dict] = []
    for cluster_id, count, ids_csv, theme in result.all():
        video_ids = [int(part) for part in (ids_csv or "").split(",") if part.isdigit()]
        videos_result = await session.execute(
            select(Video).where(Video.id.in_(video_ids[:12])).order_by(Video.created_at.desc())
        )
        videos = list(videos_result.scalars().all())
        clusters.append(
            {
                "cluster_id": cluster_id,
                "count": count,
                "theme": theme,
                "videos": [
                    {
                        "video_id": item.id,
                        "title": item.title,
                        "source": item.source,
                        "thumb_path": item.thumb_path,
                        "media_score": item.media_score,
                    }
                    for item in videos
                ],
            }
        )

    return {"total": len(clusters), "clusters": clusters}


async def persist_fingerprint(
    session: AsyncSession,
    video: Video,
    *,
    intelligence=None,
) -> VisualFingerprint:
    thumb = Path(video.thumb_path) if video.thumb_path else None
    media = Path(video.normalized_path or video.file_path or "")
    fingerprint = build_visual_fingerprint(
        thumb_path=thumb,
        media_path=media if media.exists() else None,
        media_type=video.media_type or "video",
        perceptual_hash=video.perceptual_hash,
        visual_embedding_json=getattr(intelligence, "visual_embedding_json", None),
        objects=getattr(intelligence, "objects", None),
        visual_objects=getattr(intelligence, "visual_objects", None),
    )
    video.fingerprint_json = fingerprint.to_json()
    if fingerprint.perceptual_hash and not video.perceptual_hash:
        video.perceptual_hash = fingerprint.perceptual_hash
    await session.flush()
    return fingerprint
