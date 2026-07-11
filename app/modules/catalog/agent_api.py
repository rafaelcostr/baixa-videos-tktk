from __future__ import annotations

import logging
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Video, VideoAnalysis
from app.modules.catalog.similarity import find_similar_videos
from app.modules.discovery.query_expansion import expand_query
from app.services.semantic_search import semantic_search

logger = logging.getLogger(__name__)

RELATED_THEMES: dict[str, list[str]] = {
    "dubai": ["Abu Dhabi", "Qatar", "Doha", "Luxury Hotels", "Supercars", "Private Jets"],
    "luxury": ["Supercars", "Private Jets", "Yachts", "Luxury Hotels", "Millionaire Lifestyle"],
    "gta": ["GTA 6", "Los Santos", "Gameplay", "Cinematic Cars"],
}


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


async def recommend_media(
    session: AsyncSession,
    *,
    query: str,
    theme: str | None = None,
    limit: int = 20,
    commercial_only: bool = False,
) -> dict:
    seed = theme or query
    expansions = expand_query(seed)[:8]
    related = RELATED_THEMES.get(seed.strip().lower(), [])

    # Temas existentes na biblioteca próximos ao seed
    themes_result = await session.execute(
        select(Video.theme, func.count())
        .where(Video.theme.is_not(None))
        .group_by(Video.theme)
        .order_by(func.count().desc())
        .limit(30)
    )
    library_themes = [row[0] for row in themes_result.all() if row[0]]
    suggested_themes = list(
        dict.fromkeys(
            [
                *related,
                *[item for item in library_themes if seed.lower() in item.lower() or item.lower() in seed.lower()],
                *expansions[1:5],
            ]
        )
    )[:10]

    items, total = await semantic_search(
        session,
        query or seed,
        theme=theme,
        limit=limit * 2,
        offset=0,
    )

    if commercial_only:
        items = [
            item
            for item in items
            if item.get("license_type") in {"royalty_free", "commercial", "creative_commons"}
        ]

    # Se houver um top hit, acrescenta similares
    extras: list[dict] = []
    if items:
        top_id = items[0].get("video_id")
        if top_id:
            similar = await find_similar_videos(session, top_id, limit=min(6, limit))
            if similar:
                for entry in similar["items"]:
                    extras.append(
                        {
                            "type": "video",
                            "score": entry["similarity"],
                            "video_id": entry["video_id"],
                            "title": entry.get("title"),
                            "theme": entry.get("theme"),
                            "source": entry.get("source"),
                            "thumb_path": entry.get("thumb_path"),
                            "media_score": entry.get("media_score"),
                            "license_type": entry.get("license_type"),
                            "reason": "similar_to_top",
                        }
                    )

    for item in items:
        item["reason"] = "semantic_match"

    merged: list[dict] = []
    seen: set[int] = set()
    for item in [*items, *extras]:
        video_id = item.get("video_id")
        if not video_id or video_id in seen:
            continue
        seen.add(video_id)
        merged.append(item)
        if len(merged) >= limit:
            break

    return {
        "query": query,
        "theme": theme,
        "total": len(merged),
        "suggested_themes": suggested_themes,
        "expanded_queries": expansions,
        "items": merged,
    }


async def list_object_explorer(
    session: AsyncSession,
    *,
    object_name: str | None = None,
    limit: int = 50,
) -> dict:
    result = await session.execute(
        select(Video, VideoAnalysis)
        .outerjoin(VideoAnalysis, VideoAnalysis.video_id == Video.id)
        .order_by(Video.created_at.desc())
        .limit(500)
    )

    counter: Counter[str] = Counter()
    matches: list[dict] = []

    for video, analysis in result.all():
        objects = _split_csv(analysis.objects if analysis else None) + _split_csv(
            analysis.visual_objects if analysis else None
        )
        for obj in objects:
            key = obj.lower()
            counter[key] += 1
            if object_name and object_name.lower() not in key:
                continue
            if object_name or len(matches) < limit:
                if object_name:
                    matches.append(
                        {
                            "video_id": video.id,
                            "title": video.title,
                            "theme": video.theme,
                            "source": video.source,
                            "object": obj,
                            "thumb_path": video.thumb_path,
                            "media_score": video.media_score,
                        }
                    )

    top_objects = [
        {"object": name, "count": count}
        for name, count in counter.most_common(limit)
    ]

    if object_name:
        matches = matches[:limit]

    return {
        "total_objects": len(counter),
        "objects": top_objects,
        "matches": matches if object_name else [],
        "filter": object_name,
    }


async def list_style_distribution(session: AsyncSession) -> dict:
    content_types = await session.execute(
        select(VideoAnalysis.content_type, func.count())
        .where(VideoAnalysis.content_type.is_not(None))
        .group_by(VideoAnalysis.content_type)
        .order_by(func.count().desc())
    )
    emotions = await session.execute(
        select(VideoAnalysis.emotion, func.count())
        .where(VideoAnalysis.emotion.is_not(None))
        .group_by(VideoAnalysis.emotion)
        .order_by(func.count().desc())
    )
    paces = await session.execute(
        select(VideoAnalysis.pace, func.count())
        .where(VideoAnalysis.pace.is_not(None))
        .group_by(VideoAnalysis.pace)
        .order_by(func.count().desc())
    )
    colors = await session.execute(
        select(VideoAnalysis.dominant_color, func.count())
        .where(VideoAnalysis.dominant_color.is_not(None))
        .group_by(VideoAnalysis.dominant_color)
        .order_by(func.count().desc())
    )

    return {
        "content_types": [{"name": row[0], "count": row[1]} for row in content_types.all()],
        "emotions": [{"name": row[0], "count": row[1]} for row in emotions.all()],
        "paces": [{"name": row[0], "count": row[1]} for row in paces.all()],
        "dominant_colors": [{"name": row[0], "count": row[1]} for row in colors.all()],
    }
