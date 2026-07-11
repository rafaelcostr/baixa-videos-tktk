"""Compatibilidade: use app.modules.discovery."""

from app.modules.discovery.engine import (
    discover_urls,
    download_media,
    download_video,
    parse_stats,
    parse_tags,
)

__all__ = [
    "discover_urls",
    "download_media",
    "download_video",
    "parse_stats",
    "parse_tags",
]
