from __future__ import annotations

import logging

import yt_dlp

from app.modules.discovery.base import base_ytdlp_opts

logger = logging.getLogger(__name__)


def discover_reddit_urls(theme: str, limit: int) -> list[str]:
    search_expr = f"redditsearch{limit}:{theme}"
    opts = {**base_ytdlp_opts(), "extract_flat": True}

    urls: list[str] = []
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search_expr, download=False)
            if not info:
                return urls
            for entry in info.get("entries") or []:
                if not entry:
                    continue
                url = entry.get("url") or entry.get("webpage_url")
                if url and "reddit.com" in url:
                    urls.append(url)
    except Exception as exc:
        logger.warning("Falha ao buscar Reddit para '%s': %s", theme, exc)

    return urls[:limit]
