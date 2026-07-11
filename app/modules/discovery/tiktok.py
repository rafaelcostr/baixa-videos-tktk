from __future__ import annotations

import logging
import re
from urllib.parse import quote_plus

import httpx
import yt_dlp

from app.config import settings
from app.modules.discovery.base import base_ytdlp_opts

logger = logging.getLogger(__name__)


def _hashtag_slug(theme: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "", theme.lower())
    return slug or "fyp"


def _tikwm_search(theme: str, limit: int) -> list[dict[str, str]]:
    """Busca vídeos via TikWM (yt-dlp não suporte mais search/video do TikTok)."""
    api = "https://www.tikwm.com/api/feed/search"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
        "Referer": "https://www.tikwm.com/",
    }
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    cursor = 0
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True, headers=headers) as client:
            while len(items) < limit:
                response = client.get(
                    api,
                    params={
                        "keywords": theme,
                        "count": min(30, max(limit, 10)),
                        "cursor": cursor,
                        "hd": "1" if settings.tiktok_nowm_hd else "0",
                    },
                )
                response.raise_for_status()
                payload = response.json()
                try:
                    ok = int(payload.get("code")) == 0
                except (TypeError, ValueError):
                    ok = False
                if not ok:
                    logger.warning("TikWM search falhou: %s", payload.get("msg"))
                    break
                data = payload.get("data") or {}
                videos = data.get("videos") or []
                if not videos:
                    break
                for item in videos:
                    video_id = item.get("video_id") or item.get("id")
                    author = item.get("author") or {}
                    unique_id = author.get("unique_id") or author.get("id") or "user"
                    if not video_id:
                        continue
                    url = f"https://www.tiktok.com/@{unique_id}/video/{video_id}"
                    if url in seen:
                        continue
                    seen.add(url)
                    title = str(item.get("title") or "")[:500]
                    items.append(
                        {
                            "url": url,
                            "title": title,
                            "description": title,
                            "author": str(unique_id),
                        }
                    )
                    if len(items) >= limit:
                        break
                if not data.get("hasMore"):
                    break
                next_cursor = data.get("cursor")
                try:
                    cursor = int(next_cursor) if next_cursor is not None else cursor + len(videos)
                except (TypeError, ValueError):
                    cursor = cursor + len(videos)
                if cursor <= 0:
                    break
    except Exception as exc:
        logger.warning("Falha TikWM search para '%s': %s", theme, exc)
    return items[:limit]


def _ytdlp_tag_fallback(theme: str, limit: int) -> list[dict[str, str]]:
    tag = _hashtag_slug(theme)
    search_url = f"https://www.tiktok.com/tag/{quote_plus(tag)}"
    opts = {**base_ytdlp_opts(), "extract_flat": True, "playlistend": limit}
    items: list[dict[str, str]] = []
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search_url, download=False)
            if not info:
                return items
            for entry in info.get("entries") or []:
                if not entry:
                    continue
                url = entry.get("url") or entry.get("webpage_url")
                if url and "tiktok.com" in url:
                    items.append(
                        {
                            "url": url,
                            "title": str(entry.get("title") or "")[:500],
                            "description": str(entry.get("description") or "")[:500],
                        }
                    )
                if len(items) >= limit:
                    break
    except Exception as exc:
        logger.debug("Fallback tag TikTok falhou '%s': %s", theme, exc)
    return items[:limit]


def discover_tiktok_items(theme: str, limit: int) -> list[dict[str, str]]:
    items = _tikwm_search(theme, limit)
    if items:
        return items
    logger.info("TikWM search vazio — tentando tag yt-dlp para '%s'", theme)
    return _ytdlp_tag_fallback(theme, limit)


def discover_tiktok_urls(theme: str, limit: int) -> list[str]:
    return [item["url"] for item in discover_tiktok_items(theme, limit)]
