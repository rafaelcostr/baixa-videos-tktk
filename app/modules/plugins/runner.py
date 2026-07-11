from __future__ import annotations

import logging
from pathlib import Path

from app.core.text import merge_csv_field
from app.modules.plugins.contracts import PluginContext, PluginResult
from app.modules.plugins.registry import list_enabled_plugins
from app.services.intelligence import IntelligenceResult

logger = logging.getLogger(__name__)


def apply_plugins(
    intelligence: IntelligenceResult,
    *,
    media_path: Path,
    media_type: str = "video",
    duration: float | None = None,
    audio_path: Path | None = None,
    thumb_path: Path | None = None,
    title: str | None = None,
    theme: str | None = None,
    likes: int | None = None,
    views: int | None = None,
    shares: int | None = None,
    perceptual_hash: str | None = None,
) -> dict[str, dict]:
    """Roda plugins habilitados e grava extras em intelligence.plugin_extras."""
    enabled = list_enabled_plugins()
    if not enabled:
        intelligence.plugin_extras = {}
        return {}

    ctx = PluginContext(
        media_path=media_path,
        media_type=media_type,
        duration=duration,
        intelligence=intelligence,
        audio_path=audio_path,
        thumb_path=thumb_path,
        title=title,
        theme=theme,
        likes=likes,
        views=views,
        shares=shares,
        perceptual_hash=perceptual_hash,
    )

    extras: dict[str, dict] = {}
    tag_bits: list[str] = []
    intelligence.plugin_extras = extras

    for plugin in enabled:
        try:
            result: PluginResult = plugin.analyze(ctx)
        except Exception as exc:
            logger.warning("Plugin %s falhou: %s", plugin.meta.name, exc)
            result = PluginResult(
                name=plugin.meta.name,
                ok=False,
                error=str(exc),
            )
        extras[result.name] = result.to_dict()
        tag_bits.extend(result.tags)

    if tag_bits:
        intelligence.ai_tags = merge_csv_field(
            intelligence.ai_tags,
            ",".join(dict.fromkeys(tag_bits)),
        )

    intelligence.plugin_extras = extras
    return extras
