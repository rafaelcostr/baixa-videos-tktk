from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import SemanticSearchResponse
from app.database.db import get_db
from app.services.semantic_search import semantic_search

router = APIRouter(prefix="/api", tags=["semantic"])


@router.get("/semantic-search", response_model=SemanticSearchResponse)
async def semantic(
    q: str = Query(min_length=2),
    theme: str | None = None,
    source: str | None = None,
    language: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
):
    items, total = await semantic_search(
        session,
        q,
        theme=theme,
        source=source,
        language=language,
        limit=limit,
        offset=offset,
    )
    return SemanticSearchResponse(total=total, items=items)
