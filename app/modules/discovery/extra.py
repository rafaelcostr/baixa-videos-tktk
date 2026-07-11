from __future__ import annotations

import logging
import re
from urllib.parse import quote_plus

import httpx

logger = logging.getLogger(__name__)


def discover_mixkit_urls(theme: str, limit: int) -> list[str]:
    slug = re.sub(r"[^a-z0-9]+", "-", theme.lower()).strip("-")
    candidates = [
        f"https://mixkit.co/free-stock-video/{slug}/",
        f"https://mixkit.co/free-stock-video/tag/{slug}/",
        "https://mixkit.co/free-stock-video/",
    ]

    urls: list[str] = []
    for page_url in candidates:
        if len(urls) >= limit:
            break
        try:
            response = httpx.get(page_url, timeout=20, follow_redirects=True)
            response.raise_for_status()
            html = response.text
        except Exception as exc:
            logger.debug("Mixkit page falhou %s: %s", page_url, exc)
            continue

        found = re.findall(r'href="(/free-stock-video/[^"]+)"', html)
        for href in found:
            full = f"https://mixkit.co{href}"
            if full not in urls:
                urls.append(full)
            if len(urls) >= limit:
                break

    return urls[:limit]


def discover_coverr_urls(theme: str, limit: int) -> list[str]:
    search_url = f"https://coverr.co/searches/videos?q={quote_plus(theme)}"
    urls: list[str] = []

    try:
        response = httpx.get(search_url, timeout=20, follow_redirects=True)
        response.raise_for_status()
        html = response.text
    except Exception as exc:
        logger.warning("Coverr falhou para '%s': %s", theme, exc)
        return urls

    found = re.findall(r'href="(/videos/[^"]+)"', html)
    for href in found:
        full = f"https://coverr.co{href}"
        if full not in urls:
            urls.append(full)
        if len(urls) >= limit:
            break

    return urls[:limit]
