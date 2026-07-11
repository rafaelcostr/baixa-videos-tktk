from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import SemanticCache
from app.services.embeddings import embed_text, embedding_to_json

logger = logging.getLogger(__name__)


def _cache_key(query: str, *, theme: str | None, source: str | None, language: str | None, limit: int, offset: int) -> str:
    raw = json.dumps(
        {
            "q": query.strip().lower(),
            "theme": theme,
            "source": source,
            "language": language,
            "limit": limit,
            "offset": offset,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def get_cached_search(
    session: AsyncSession,
    query: str,
    *,
    theme: str | None = None,
    source: str | None = None,
    language: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int, bool, float] | None:
    if not settings.enable_semantic_cache:
        return None

    key = _cache_key(query, theme=theme, source=source, language=language, limit=limit, offset=offset)
    started = time.perf_counter()
    row = await session.scalar(select(SemanticCache).where(SemanticCache.cache_key == key))
    if not row:
        return None

    if row.expires_at and row.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        await session.delete(row)
        await session.flush()
        return None

    try:
        payload = json.loads(row.results_json)
        items = payload.get("items") or []
        total = int(payload.get("total") or len(items))
        elapsed_ms = (time.perf_counter() - started) * 1000
        row.hit_count += 1
        row.last_hit_at = datetime.now(timezone.utc)
        await session.flush()
        return items, total, True, elapsed_ms
    except (TypeError, ValueError, json.JSONDecodeError):
        await session.delete(row)
        await session.flush()
        return None


async def set_cached_search(
    session: AsyncSession,
    query: str,
    *,
    theme: str | None,
    source: str | None,
    language: str | None,
    limit: int,
    offset: int,
    items: list[dict],
    total: int,
) -> None:
    if not settings.enable_semantic_cache:
        return

    key = _cache_key(query, theme=theme, source=source, language=language, limit=limit, offset=offset)
    embedding = embed_text(query)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=settings.semantic_cache_ttl_seconds)

    existing = await session.scalar(select(SemanticCache).where(SemanticCache.cache_key == key))
    payload = json.dumps({"items": items, "total": total}, ensure_ascii=False)

    if existing:
        existing.query = query.strip()
        existing.results_json = payload
        existing.embedding_json = embedding_to_json(embedding)
        existing.expires_at = expires_at
        existing.updated_at = datetime.now(timezone.utc)
    else:
        session.add(
            SemanticCache(
                cache_key=key,
                query=query.strip(),
                theme=theme,
                source=source,
                language=language,
                results_json=payload,
                embedding_json=embedding_to_json(embedding),
                expires_at=expires_at,
            )
        )
    await session.flush()


async def clear_expired_cache(session: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    result = await session.execute(delete(SemanticCache).where(SemanticCache.expires_at < now))
    await session.flush()
    return result.rowcount or 0


async def get_cache_stats(session: AsyncSession) -> dict:
    rows = list((await session.execute(select(SemanticCache))).scalars().all())
    total_hits = sum(row.hit_count for row in rows)
    return {
        "entries": len(rows),
        "total_hits": total_hits,
        "enabled": settings.enable_semantic_cache,
        "ttl_seconds": settings.semantic_cache_ttl_seconds,
    }
