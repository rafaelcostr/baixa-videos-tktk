"""Motor de descoberta e download multi-fonte."""

from app.modules.discovery.contracts import DiscoveryResult, SourceAttempt
from app.modules.discovery.engine import (
    discover_urls,
    discover_urls_detailed,
    download_media,
    download_video,
    list_available_sources,
    parse_stats,
    parse_tags,
    preview_discovery,
)

__all__ = [
    "DiscoveryResult",
    "SourceAttempt",
    "discover_urls",
    "discover_urls_detailed",
    "download_media",
    "download_video",
    "list_available_sources",
    "parse_stats",
    "parse_tags",
    "preview_discovery",
]
