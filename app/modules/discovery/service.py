from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.modules.discovery import discover_urls_detailed
from app.modules.discovery.query_expansion import cache_expansion, expand_query_cached
from app.modules.discovery.relevance_agent import (
    learned_query_boosts,
    load_learning_embeddings,
    score_relevance,
)
from app.modules.discovery.reputation import (
    get_all_source_stats,
    get_reputation_scores,
    record_source_attempt,
)

logger = logging.getLogger(__name__)


async def run_discovery(
    session: AsyncSession,
    *,
    theme: str,
    limit: int,
    sources: list[str],
    languages: list[str] | None = None,
    media_filter: str = "all",
    require_theme_relevance: bool = True,
):
    reputations = await get_reputation_scores(session)
    queries = await expand_query_cached(session, theme, languages=languages)
    if settings.enable_relevance_agent:
        for boost in await learned_query_boosts(session, theme):
            if boost not in queries:
                queries.append(boost)

    # Cap baixo: Bilibili/HTML search trava se pedir dezenas de metadados.
    fetch_limit = min(40, max(limit * 2, limit + 8)) if require_theme_relevance else min(limit, 30)

    result = await asyncio.to_thread(
        lambda: discover_urls_detailed(
            theme,
            fetch_limit,
            sources,
            expand=False,
            languages=languages,
            reputations=reputations,
            queries=queries,
            media_filter=media_filter,
        )
    )

    if require_theme_relevance and settings.enable_relevance_agent:
        accepted_emb, rejected_emb = await load_learning_embeddings(session, theme)
        filtered = []
        rejected_count = 0
        for item in result.items:
            title = item.get("title") or ""
            description = item.get("description") or ""
            if not title and not description:
                # Sem metadados ainda — deixa o pipeline decidir após o download.
                filtered.append(item)
                continue
            verdict = score_relevance(
                theme,
                title=title,
                description=description,
                accepted_embeddings=accepted_emb,
                rejected_embeddings=rejected_emb,
            )
            if verdict.accepted:
                item["relevance_score"] = f"{verdict.score:.3f}"
                filtered.append(item)
            else:
                rejected_count += 1
            if len(filtered) >= limit:
                break
        # Se o agente zerou tudo mas a busca achou URLs, mantém um pool mínimo
        # para o pipeline tentar (idioma/react/resolução ainda filtram depois).
        if not filtered and result.items:
            logger.warning(
                "Relevância rejeitou %s/%s candidatos de '%s' — mantendo pool bruto",
                rejected_count,
                len(result.items),
                theme,
            )
            filtered = result.items[: min(limit, max(5, limit // 2))]
        result.items = filtered[:limit]

    for attempt in result.source_attempts:
        await record_source_attempt(
            session,
            source=attempt.source,
            success=attempt.success and attempt.urls_found > 0,
            latency_ms=attempt.latency_ms,
            urls_found=attempt.urls_found,
        )

    await cache_expansion(session, theme, result.expanded_queries)
    await session.commit()
    return result


async def get_sources_payload(session: AsyncSession) -> list[dict]:
    from app.modules.discovery.engine import list_available_sources

    stats = await get_all_source_stats(session)
    stats_map = {row.source: row for row in stats}
    payload = []

    for item in list_available_sources():
        row = stats_map.get(item["name"])
        payload.append(
            {
                **item,
                "reputation_score": row.reputation_score if row else item["default_reputation"],
                "success_rate": row.success_rate if row else 1.0,
                "avg_latency_ms": row.avg_latency_ms if row else 0.0,
                "success_count": row.success_count if row else 0,
                "failure_count": row.failure_count if row else 0,
            }
        )

    payload.sort(key=lambda item: item["reputation_score"], reverse=True)
    return payload
