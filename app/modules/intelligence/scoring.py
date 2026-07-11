from __future__ import annotations

from app.modules.intelligence.license import LicenseResult, detect_license
from app.modules.intelligence.media_score import (
    MediaScoreBreakdown,
    apply_scores_to_video,
    compute_media_score,
)
from app.services.intelligence import IntelligenceResult


def enrich_media_metadata(
    video,
    *,
    source: str,
    info: dict | None,
    raw_metadata: str | None,
    intelligence: IntelligenceResult | None,
) -> tuple[LicenseResult, MediaScoreBreakdown]:
    license_result = detect_license(source=source, info=info, raw_metadata=raw_metadata)
    breakdown = compute_media_score(
        media_type=getattr(video, "media_type", None) or "video",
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
        license_type=license_result.license_type,
        intelligence=intelligence,
        processing_status=video.processing_status,
    )
    apply_scores_to_video(
        video,
        intelligence=intelligence,
        license_type=license_result.license_type,
        license_details=license_result.details,
        breakdown=breakdown,
    )
    return license_result, breakdown
