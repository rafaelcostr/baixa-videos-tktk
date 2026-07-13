from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import Video

logger = logging.getLogger(__name__)


def hamming_distance(hash_a: str, hash_b: str) -> int:
    try:
        import imagehash
    except ImportError:
        return 999

    try:
        return imagehash.hex_to_hash(hash_a) - imagehash.hex_to_hash(hash_b)
    except Exception:
        return 999


def hashes_are_similar(
    left: str | list[str] | None,
    right: str | list[str] | None,
    *,
    threshold: int | None = None,
) -> bool:
    threshold = threshold if threshold is not None else settings.perceptual_hash_threshold
    left_list = left if isinstance(left, list) else ([left] if left else [])
    right_list = right if isinstance(right, list) else ([right] if right else [])
    for a in left_list:
        for b in right_list:
            if a and b and hamming_distance(a, b) <= threshold:
                return True
    return False


async def is_perceptual_duplicate(
    session: AsyncSession,
    perceptual_hash: str | list[str] | None,
    *,
    threshold: int | None = None,
) -> bool:
    if not perceptual_hash:
        return False

    candidates = (
        perceptual_hash if isinstance(perceptual_hash, list) else [perceptual_hash]
    )
    candidates = [h for h in candidates if h]
    if not candidates:
        return False

    threshold = threshold if threshold is not None else settings.perceptual_hash_threshold

    result = await session.execute(
        select(Video.id, Video.perceptual_hash).where(Video.perceptual_hash.is_not(None))
    )
    for _, existing_hash in result.all():
        if not existing_hash:
            continue
        # Suporta vários hashes gravados como "h1|h2|h3"
        existing_list = [part for part in str(existing_hash).split("|") if part]
        if hashes_are_similar(candidates, existing_list, threshold=threshold):
            return True

    return False


_YT_ID = re.compile(r"(?:v=|/shorts/|/embed/|youtu\.be/)([A-Za-z0-9_-]{6,})")
_TT_ID = re.compile(r"/video/(\d+)")
_IG_ID = re.compile(r"instagram\.com/(?:reel|p|tv)/([A-Za-z0-9_-]+)", re.I)


def canonical_content_key(url: str | None, info: dict | None = None) -> str | None:
    """Chave estável do conteúdo (mesmo post = mesma chave)."""
    info = info or {}
    platform_id = info.get("id") or info.get("display_id")
    extractor = str(info.get("extractor") or info.get("extractor_key") or "").lower()
    webpage = (info.get("webpage_url") or url or "").strip()

    if platform_id and (
        "tiktok" in extractor
        or "youtube" in extractor
        or "bilibili" in extractor
        or "instagram" in extractor
    ):
        if "bilibili" in extractor:
            return f"bilibili:{platform_id}"
        if "instagram" in extractor:
            return f"instagram:{platform_id}"
        kind = "tiktok" if "tiktok" in extractor else "youtube"
        return f"{kind}:{platform_id}"

    if webpage:
        tt = _TT_ID.search(webpage)
        if tt:
            return f"tiktok:{tt.group(1)}"
        yt = _YT_ID.search(webpage)
        if yt:
            return f"youtube:{yt.group(1)}"
        bili = re.search(r"bilibili\.com/video/(BV[\w]+|av\d+)", webpage, re.I)
        if bili:
            return f"bilibili:{bili.group(1)}"
        ig = _IG_ID.search(webpage)
        if ig:
            return f"instagram:{ig.group(1)}"
        try:
            parsed = urlparse(webpage)
            path = (parsed.path or "").rstrip("/")
            if path:
                return f"url:{parsed.netloc.lower()}{path.lower()}"
        except Exception:
            pass
    return None
