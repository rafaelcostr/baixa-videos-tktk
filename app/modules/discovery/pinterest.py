from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote_plus

import yt_dlp

from app.modules.discovery.base import base_ytdlp_opts

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}


def discover_pinterest_urls(
    theme: str,
    limit: int,
    *,
    media_kind: str = "all",
) -> list[str]:
    """Busca pins no Pinterest.

    media_kind:
      - video  → search/videos
      - image  → search/pins (fotos)
      - all    → pins mistos (legado)
    """
    kind = (media_kind or "all").strip().lower()
    if kind == "video":
        search_url = f"https://www.pinterest.com/search/videos/?q={quote_plus(theme)}"
    else:
        search_url = f"https://www.pinterest.com/search/pins/?q={quote_plus(theme)}"

    # Busca um pouco a mais para filtrar tipo depois
    fetch_limit = max(limit * 2, limit + 5) if kind in {"video", "image"} else limit
    opts = {**base_ytdlp_opts(), "extract_flat": True, "playlistend": fetch_limit}

    urls: list[str] = []
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search_url, download=False)
            if not info:
                return urls
            for entry in info.get("entries") or []:
                if not entry:
                    continue
                url = entry.get("url") or entry.get("webpage_url")
                if not url or "pinterest." not in url:
                    continue

                if kind in {"video", "image"} and not _entry_matches_kind(entry, kind):
                    continue

                urls.append(url)
                if len(urls) >= limit:
                    break
    except Exception as exc:
        logger.warning("Falha ao buscar Pinterest (%s) para '%s': %s", kind, theme, exc)

    return urls[:limit]


def discover_pinterest_videos(theme: str, limit: int) -> list[str]:
    return discover_pinterest_urls(theme, limit, media_kind="video")


def discover_pinterest_images(theme: str, limit: int) -> list[str]:
    return discover_pinterest_urls(theme, limit, media_kind="image")


def _entry_matches_kind(entry: dict, kind: str) -> bool:
    """Heurística com metadados flat do yt-dlp."""
    duration = entry.get("duration")
    vcodec = (entry.get("vcodec") or "").lower()
    ext = (entry.get("ext") or "").lower()
    title = f"{entry.get('title') or ''} {entry.get('description') or ''}".lower()

    looks_video = False
    if isinstance(duration, (int, float)) and duration > 0:
        looks_video = True
    if vcodec and vcodec not in {"none", "null"}:
        looks_video = True
    if ext in {"mp4", "webm", "mov", "m4v"}:
        looks_video = True
    if any(token in title for token in ("video", "gif", "reel")):
        looks_video = True
    if ext in IMAGE_EXTENSIONS or (vcodec in {"", "none"} and duration in (None, 0)):
        if not looks_video:
            looks_video = False

    if kind == "video":
        # Na busca /search/videos, aceita a maioria; só descarta extensão clara de imagem
        if ext in IMAGE_EXTENSIONS and not looks_video:
            return False
        return True
    if kind == "image":
        if looks_video:
            return False
        return True
    return True


def detect_media_type(info: dict, file_path: Path) -> str:
    ext = file_path.suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in {".m4a", ".mp3", ".aac", ".wav", ".ogg", ".opus", ".flac"}:
        return "audio"

    vcodec = (info.get("vcodec") or "").lower()
    acodec = (info.get("acodec") or "").lower()
    if vcodec in {"", "none"} and acodec not in {"", "none"}:
        return "audio"
    if vcodec in {"", "none"} and ext in IMAGE_EXTENSIONS:
        return "image"

    duration = info.get("duration")
    if duration in (None, 0) and ext in IMAGE_EXTENSIONS:
        return "image"

    return "video"


def source_expects_media_type(source: str) -> str | None:
    """Retorna 'video' | 'image' se a fonte exige um tipo, senão None."""
    if source in {"pinterest_videos"}:
        return "video"
    if source in {"pinterest_images"}:
        return "image"
    return None
