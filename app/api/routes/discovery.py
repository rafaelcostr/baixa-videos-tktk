from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import DiscoveryPreviewRequest, DiscoveryPreviewResponse, DiscoverySourceItem
from app.core.auth import optional_api_key
from app.core.security import validate_theme
from app.database.db import get_db
from app.modules.discovery import discover_urls_detailed
from app.modules.discovery.query_expansion import expand_query_cached
from app.modules.discovery.reputation import get_reputation_scores
from app.modules.discovery.service import get_sources_payload, run_discovery

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


@router.get("/sources", response_model=list[DiscoverySourceItem])
async def list_discovery_sources(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    return await get_sources_payload(session)


@router.post("/preview", response_model=DiscoveryPreviewResponse)
async def preview_discovery_urls(
    payload: DiscoveryPreviewRequest,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(optional_api_key),
):
    try:
        theme = validate_theme(payload.theme)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload.persist_stats:
        result = await run_discovery(
            session,
            theme=theme,
            limit=payload.limit,
            sources=payload.sources,
            languages=payload.languages,
            media_filter=payload.media_filter,
        )
    else:
        reputations = await get_reputation_scores(session)
        queries = await expand_query_cached(session, theme, languages=payload.languages)
        result = discover_urls_detailed(
            theme,
            payload.limit,
            payload.sources,
            expand=False,
            languages=payload.languages,
            reputations=reputations,
            queries=queries,
            media_filter=payload.media_filter,
        )

    return DiscoveryPreviewResponse(
        theme=theme,
        total=len(result.items),
        expanded_queries=result.expanded_queries,
        ranked_sources=result.ranked_sources,
        items=result.items,
        source_attempts=[
            {
                "source": attempt.source,
                "query": attempt.query,
                "success": attempt.success,
                "urls_found": attempt.urls_found,
                "latency_ms": attempt.latency_ms,
                "error": attempt.error,
            }
            for attempt in result.source_attempts
        ],
    )
