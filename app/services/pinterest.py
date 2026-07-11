"""Compatibilidade: use app.modules.discovery.pinterest."""

from app.modules.discovery.pinterest import (
    IMAGE_EXTENSIONS,
    detect_media_type,
    discover_pinterest_images,
    discover_pinterest_urls,
    discover_pinterest_videos,
)

_detect_media_type = detect_media_type

__all__ = [
    "IMAGE_EXTENSIONS",
    "_detect_media_type",
    "detect_media_type",
    "discover_pinterest_images",
    "discover_pinterest_urls",
    "discover_pinterest_videos",
]
