from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Video
from app.modules.intelligence.license import LicenseType
from app.modules.intelligence.media_score import MediaScoreBreakdown, compute_media_score
from app.modules.intelligence.scoring import enrich_media_metadata

__all__ = [
    "LicenseType",
    "MediaScoreBreakdown",
    "compute_media_score",
    "detect_license",
    "enrich_media_metadata",
    "get_license_distribution",
    "get_media_quality",
]

from app.modules.intelligence.license import detect_license  # noqa: E402


async def get_license_distribution(session: AsyncSession) -> dict:
    result = await session.execute(
        select(Video.license_type, func.count())
        .where(Video.license_type.is_not(None))
        .group_by(Video.license_type)
        .order_by(func.count().desc())
    )
    rows = result.all()
    total = sum(count for _, count in rows)
    return {
        "total": total,
        "items": [
            {"license_type": license_type or LicenseType.UNKNOWN.value, "count": count}
            for license_type, count in rows
        ],
    }


async def get_media_quality(session: AsyncSession, video_id: int) -> dict | None:
    video = await session.get(Video, video_id)
    if not video:
        return None

    breakdown = None
    if video.media_score_details:
        import json

        try:
            breakdown = json.loads(video.media_score_details)
        except json.JSONDecodeError:
            breakdown = None

    if breakdown is None:
        computed = compute_media_score(
            media_type=video.media_type or "video",
            width=video.width,
            height=video.height,
            likes=video.likes,
            views=video.views,
            shares=video.shares,
            normalized_path=video.normalized_path,
            transcription=video.transcription,
            ocr_text=video.ocr_text,
            tags=video.tags,
            thumb_path=video.thumb_path,
            audio_path=video.audio_path,
            codec_audio=video.codec_audio,
            license_type=video.license_type,
            intelligence=None,
            processing_status=video.processing_status,
        )
        breakdown = computed.__dict__

    return {
        "video_id": video.id,
        "media_score": video.media_score,
        "license_type": video.license_type,
        "license_details": video.license_details,
        "commercial_safe": video.license_type in {
            LicenseType.ROYALTY_FREE.value,
            LicenseType.COMMERCIAL.value,
            LicenseType.CREATIVE_COMMONS.value,
        },
        "breakdown": breakdown,
    }
