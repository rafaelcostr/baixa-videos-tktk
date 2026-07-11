from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import LibraryStats, SearchResponse
from app.database.db import get_db
from app.services.search import search_videos
from app.workers.pipeline import get_library_stats

router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search", response_model=SearchResponse)
async def search(
    q: str = Query(default=""),
    theme: str | None = None,
    source: str | None = None,
    language: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
):
    videos, total = await search_videos(
        session,
        q,
        theme=theme,
        source=source,
        language=language,
        limit=limit,
        offset=offset,
    )
    return SearchResponse(total=total, items=videos)


@router.get("/stats", response_model=LibraryStats)
async def stats(session: AsyncSession = Depends(get_db)):
    from app.services.library_sync import purge_missing_library_videos

    await purge_missing_library_videos(session)
    data = await get_library_stats(session)
    return LibraryStats(**data)
