from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)


def discover_unsplash_urls(theme: str, limit: int, api_key: str) -> list[str]:
    if not api_key:
        return []

    headers = {"Authorization": f"Client-ID {api_key}"}
    params = {"query": theme, "per_page": min(limit, 30), "orientation": "portrait"}

    try:
        response = httpx.get(
            "https://api.unsplash.com/search/photos",
            headers=headers,
            params=params,
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.warning("Unsplash falhou para '%s': %s", theme, exc)
        return []

    urls: list[str] = []
    for item in data.get("results") or []:
        links = item.get("links") or {}
        page_url = links.get("html") or item.get("urls", {}).get("raw")
        if page_url:
            urls.append(page_url)
        if len(urls) >= limit:
            break

    return urls[:limit]


def discover_unsplash_direct_images(theme: str, limit: int, api_key: str) -> list[str]:
    """URLs diretas de download (útil para preview)."""
    if not api_key:
        return []

    headers = {"Authorization": f"Client-ID {api_key}"}
    params = {"query": theme, "per_page": min(limit, 30)}

    try:
        response = httpx.get(
            "https://api.unsplash.com/search/photos",
            headers=headers,
            params=params,
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.warning("Unsplash direto falhou: %s", exc)
        return []

    urls: list[str] = []
    for item in data.get("results") or []:
        raw = (item.get("urls") or {}).get("regular")
        if raw:
            urls.append(raw)
    return urls[:limit]
