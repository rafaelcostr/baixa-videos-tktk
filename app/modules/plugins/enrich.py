from __future__ import annotations

import json
from pathlib import Path

from app.modules.plugins.runner import apply_plugins
from app.services.intelligence import IntelligenceResult


def enrich_intelligence_with_plugins(
    intelligence: IntelligenceResult,
    *,
    media_path: Path,
    media_type: str = "video",
    duration: float | None = None,
    audio_path: Path | str | None = None,
    thumb_path: Path | str | None = None,
    title: str | None = None,
    theme: str | None = None,
    likes: int | None = None,
    views: int | None = None,
    shares: int | None = None,
    perceptual_hash: str | None = None,
) -> dict:
    audio = Path(audio_path) if audio_path else None
    thumb = Path(thumb_path) if thumb_path else None
    return apply_plugins(
        intelligence,
        media_path=media_path,
        media_type=media_type,
        duration=duration,
        audio_path=audio if audio and audio.exists() else None,
        thumb_path=thumb if thumb and thumb.exists() else None,
        title=title,
        theme=theme,
        likes=likes,
        views=views,
        shares=shares,
        perceptual_hash=perceptual_hash,
    )


def plugin_extras_to_json(intelligence: IntelligenceResult) -> str | None:
    if not intelligence.plugin_extras:
        return None
    return json.dumps(intelligence.plugin_extras, ensure_ascii=False)
