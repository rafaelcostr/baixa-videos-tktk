from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)


def discover_pexels_urls(theme: str, limit: int, api_key: str) -> list[str]:
    if not api_key:
        return []

    headers = {"Authorization": api_key}
    params = {"query": theme, "per_page": min(limit, 80), "orientation": "portrait"}

    try:
        response = httpx.get(
            "https://api.pexels.com/videos/search",
            headers=headers,
            params=params,
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.warning("Pexels falhou para '%s': %s", theme, exc)
        return []

    urls: list[str] = []
    for video in data.get("videos") or []:
        files = video.get("video_files") or []
        mp4_files = [item for item in files if item.get("file_type") == "video/mp4"]
        if not mp4_files:
            continue
        best = sorted(mp4_files, key=lambda item: item.get("height") or 0, reverse=True)[0]
        link = best.get("link")
        if link:
            urls.append(link)
        if len(urls) >= limit:
            break

    return urls[:limit]


def discover_pixabay_urls(theme: str, limit: int, api_key: str) -> list[str]:
    if not api_key:
        return []

    params = {
        "key": api_key,
        "q": theme,
        "per_page": min(limit, 50),
        "video_type": "film",
    }

    try:
        response = httpx.get("https://pixabay.com/api/videos/", params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.warning("Pixabay falhou para '%s': %s", theme, exc)
        return []

    urls: list[str] = []
    for hit in data.get("hits") or []:
        videos = hit.get("videos") or {}
        large = videos.get("large") or videos.get("medium") or videos.get("small")
        if large and large.get("url"):
            urls.append(large["url"])
        if len(urls) >= limit:
            break

    return urls[:limit]
