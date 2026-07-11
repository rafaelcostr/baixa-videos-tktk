from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import SourceStats
from app.modules.discovery.registry import get_adapter, list_adapters

logger = logging.getLogger(__name__)

FAILURE_PENALTY = 8.0
LATENCY_PENALTY_MS = 3000.0


def default_reputation_map() -> dict[str, float]:
    return {adapter.meta.name: adapter.meta.default_reputation for adapter in list_adapters()}


async def ensure_source_stats(session: AsyncSession) -> None:
    defaults = default_reputation_map()
    result = await session.execute(select(SourceStats.source))
    existing = {row[0] for row in result.all()}

    for source, score in defaults.items():
        if source in existing:
            continue
        adapter = get_adapter(source)
        session.add(
            SourceStats(
                source=source,
                label=adapter.meta.label if adapter else source,
                success_count=0,
                failure_count=0,
                success_rate=1.0,
                avg_latency_ms=0.0,
                reputation_score=score,
                default_reputation=score,
            )
        )
    await session.flush()


async def get_all_source_stats(session: AsyncSession) -> list[SourceStats]:
    await ensure_source_stats(session)
    result = await session.execute(
        select(SourceStats).order_by(SourceStats.reputation_score.desc())
    )
    return list(result.scalars().all())


def compute_reputation_score(
    *,
    default_reputation: float,
    success_rate: float,
    avg_latency_ms: float,
) -> float:
    latency_penalty = min(avg_latency_ms / LATENCY_PENALTY_MS, 1.0) * 12.0
    failure_penalty = (1.0 - success_rate) * FAILURE_PENALTY
    score = default_reputation - latency_penalty - failure_penalty
    return max(10.0, min(100.0, round(score, 2)))


async def record_source_attempt(
    session: AsyncSession,
    *,
    source: str,
    success: bool,
    latency_ms: float,
    urls_found: int = 0,
) -> None:
    await ensure_source_stats(session)
    row = await session.scalar(select(SourceStats).where(SourceStats.source == source))
    if not row:
        adapter = get_adapter(source)
        row = SourceStats(
            source=source,
            label=adapter.meta.label if adapter else source,
            success_count=0,
            failure_count=0,
            success_rate=1.0,
            avg_latency_ms=0.0,
            reputation_score=adapter.meta.default_reputation if adapter else 50.0,
            default_reputation=adapter.meta.default_reputation if adapter else 50.0,
        )
        session.add(row)
        await session.flush()

    if success and urls_found > 0:
        row.success_count += 1
    else:
        row.failure_count += 1

    total = row.success_count + row.failure_count
    row.success_rate = row.success_count / total if total else 1.0

    if row.avg_latency_ms <= 0:
        row.avg_latency_ms = latency_ms
    else:
        row.avg_latency_ms = (row.avg_latency_ms * 0.7) + (latency_ms * 0.3)

    row.reputation_score = compute_reputation_score(
        default_reputation=row.default_reputation,
        success_rate=row.success_rate,
        avg_latency_ms=row.avg_latency_ms,
    )
    row.updated_at = datetime.now(timezone.utc)
    await session.flush()


async def get_reputation_scores(session: AsyncSession | None = None) -> dict[str, float]:
    scores = default_reputation_map()
    if session is None:
        return scores

    await ensure_source_stats(session)
    result = await session.execute(select(SourceStats))
    for row in result.scalars().all():
        scores[row.source] = row.reputation_score
    return scores


def rank_sources(
    sources: list[str],
    reputations: dict[str, float],
    *,
    min_reputation: float | None = None,
) -> list[str]:
    min_score = min_reputation if min_reputation is not None else settings.discovery_min_reputation
    unique = []
    for source in sources:
        if source == "auto":
            continue
        if source not in unique:
            unique.append(source)

    ranked = sorted(unique, key=lambda name: reputations.get(name, 50.0), reverse=True)
    if not settings.discovery_use_reputation:
        return ranked

    return [source for source in ranked if reputations.get(source, 50.0) >= min_score]


def auto_select_sources(
    reputations: dict[str, float],
    *,
    limit: int = 5,
    media_types: tuple[str, ...] | None = None,
) -> list[str]:
    adapters = list_adapters()
    if media_types:
        adapters = [adapter for adapter in adapters if set(adapter.meta.media_types) & set(media_types)]

    ranked = sorted(
        adapters,
        key=lambda adapter: reputations.get(adapter.meta.name, adapter.meta.default_reputation),
        reverse=True,
    )

    selected: list[str] = []
    for adapter in ranked:
        if adapter.meta.requires_api_key:
            if adapter.meta.name == "pexels" and not settings.pexels_api_key:
                continue
            if adapter.meta.name == "pixabay" and not settings.pixabay_api_key:
                continue
            if adapter.meta.name == "unsplash" and not settings.unsplash_api_key:
                continue
        selected.append(adapter.meta.name)
        if len(selected) >= limit:
            break
    return selected


def allocate_per_source(sources: list[str], total: int, reputations: dict[str, float]) -> dict[str, int]:
    if not sources:
        return {}

    weights = [max(reputations.get(source, 50.0), 1.0) for source in sources]
    weight_sum = sum(weights)
    allocation: dict[str, int] = {}
    remaining = total

    for index, source in enumerate(sources):
        if index == len(sources) - 1:
            allocation[source] = max(1, remaining)
        else:
            share = max(1, int(round(total * (weights[index] / weight_sum))))
            allocation[source] = share
            remaining -= share

    return allocation
