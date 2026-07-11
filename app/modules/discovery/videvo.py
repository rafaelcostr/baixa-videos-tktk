from __future__ import annotations

import logging
import re
from urllib.parse import quote_plus

import httpx

logger = logging.getLogger(__name__)


def discover_videvo_urls(theme: str, limit: int) -> list[str]:
    search_url = f"https://www.videvo.net/?s={quote_plus(theme)}"
    urls: list[str] = []

    try:
        response = httpx.get(search_url, timeout=25, follow_redirects=True)
        response.raise_for_status()
        html = response.text
    except Exception as exc:
        logger.warning("Videvo falhou para '%s': %s", theme, exc)
        return urls

    patterns = [
        r'href="(https://www\.videvo\.net/video/[^"]+)"',
        r'href="(/video/[^"]+)"',
    ]
    for pattern in patterns:
        for match in re.findall(pattern, html):
            full = match if match.startswith("http") else f"https://www.videvo.net{match}"
            if full not in urls:
                urls.append(full)
            if len(urls) >= limit:
                return urls[:limit]

    return urls[:limit]
