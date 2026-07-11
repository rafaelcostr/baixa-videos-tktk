from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass

from app.config import settings
from app.modules.intelligence.license import LicenseType
from app.services.intelligence import IntelligenceResult


@dataclass
class MediaScoreBreakdown:
    visual: float
    audio: float
    engagement: float
    resolution: float
    completeness: float
    license: float
    total: float

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


LICENSE_SCORES = {
    LicenseType.ROYALTY_FREE.value: 100.0,
    LicenseType.COMMERCIAL.value: 95.0,
    LicenseType.CREATIVE_COMMONS.value: 85.0,
    LicenseType.EDITORIAL.value: 65.0,
    LicenseType.UNKNOWN.value: 45.0,
    LicenseType.RESTRICTED.value: 25.0,
}

WEIGHTS = {
    "visual": 0.22,
    "audio": 0.12,
    "engagement": 0.15,
    "resolution": 0.18,
    "completeness": 0.18,
    "license": 0.15,
}


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _score_resolution(width: int | None, height: int | None) -> float:
    if not width or not height:
        return 35.0
    width_ratio = width / max(settings.target_width, 1)
    height_ratio = height / max(settings.target_height, 1)
    ratio = min(width_ratio, height_ratio)
    return _clamp(ratio * 100)


def _score_engagement(likes: int | None, views: int | None, shares: int | None) -> float:
    if views is None and likes is None and shares is None:
        return 50.0
    views = views or 0
    likes = likes or 0
    shares = shares or 0
    engagement = likes + shares * 2
    if views <= 0:
        return _clamp(40 + math.log10(engagement + 1) * 12)
    ratio = engagement / views
    return _clamp(35 + ratio * 500 + math.log10(views + 1) * 8)


def _score_visual(intelligence: IntelligenceResult | None, has_thumb: bool) -> float:
    if not intelligence:
        return 40.0 if has_thumb else 25.0
    score = 20.0
    if intelligence.visual_embedding_json:
        score += 30.0
    if intelligence.visual_labels:
        score += 20.0
    if intelligence.visual_objects:
        score += 15.0
    if intelligence.content_type:
        score += 10.0
    if has_thumb:
        score += 5.0
    return _clamp(score)


def _score_audio(media_type: str, has_audio: bool, codec_audio: str | None) -> float:
    if media_type == "image":
        return 100.0
    if has_audio and codec_audio:
        return 92.0
    if has_audio:
        return 75.0
    return 45.0


def _score_completeness(
    *,
    normalized_path: str | None,
    transcription: str | None,
    ocr_text: str | None,
    tags: str | None,
    intelligence: IntelligenceResult | None,
    processing_status: str | None,
) -> float:
    score = 0.0
    if normalized_path:
        score += 25.0
    if transcription:
        score += 20.0
    if ocr_text:
        score += 15.0
    if tags:
        score += 10.0
    if intelligence and intelligence.summary:
        score += 15.0
    if intelligence and intelligence.embedding_json:
        score += 10.0
    if processing_status == "completed":
        score += 5.0
    return _clamp(score)


def compute_media_score(
    *,
    media_type: str,
    width: int | None,
    height: int | None,
    likes: int | None,
    views: int | None,
    shares: int | None,
    normalized_path: str | None,
    transcription: str | None,
    ocr_text: str | None,
    tags: str | None,
    thumb_path: str | None,
    audio_path: str | None,
    codec_audio: str | None,
    license_type: str | None,
    intelligence: IntelligenceResult | None,
    processing_status: str | None = "completed",
) -> MediaScoreBreakdown:
    visual = _score_visual(intelligence, bool(thumb_path))
    audio = _score_audio(media_type, bool(audio_path), codec_audio)
    engagement = _score_engagement(likes, views, shares)
    resolution = _score_resolution(width, height)
    completeness = _score_completeness(
        normalized_path=normalized_path,
        transcription=transcription,
        ocr_text=ocr_text,
        tags=tags,
        intelligence=intelligence,
        processing_status=processing_status,
    )
    license_score = LICENSE_SCORES.get(license_type or LicenseType.UNKNOWN.value, 45.0)

    total = (
        visual * WEIGHTS["visual"]
        + audio * WEIGHTS["audio"]
        + engagement * WEIGHTS["engagement"]
        + resolution * WEIGHTS["resolution"]
        + completeness * WEIGHTS["completeness"]
        + license_score * WEIGHTS["license"]
    )

    return MediaScoreBreakdown(
        visual=round(visual, 2),
        audio=round(audio, 2),
        engagement=round(engagement, 2),
        resolution=round(resolution, 2),
        completeness=round(completeness, 2),
        license=round(license_score, 2),
        total=round(_clamp(total), 2),
    )


def apply_scores_to_video(
    video,
    *,
    intelligence: IntelligenceResult | None,
    license_type: str,
    license_details: str | None,
    breakdown: MediaScoreBreakdown,
) -> None:
    video.license_type = license_type
    video.license_details = license_details
    video.media_score = breakdown.total
    video.media_score_details = breakdown.to_json()
