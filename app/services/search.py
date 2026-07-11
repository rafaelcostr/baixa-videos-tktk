from sqlalchemy import text


async def index_video_fts(session, video) -> None:
    await session.execute(
        text("DELETE FROM video_fts WHERE video_id = :video_id"),
        {"video_id": video.id},
    )
    await session.execute(
        text(
            """
            INSERT INTO video_fts (
                video_id, title, description, author, theme, tags, transcription, ocr_text
            ) VALUES (
                :video_id, :title, :description, :author, :theme, :tags, :transcription, :ocr_text
            )
            """
        ),
        {
            "video_id": video.id,
            "title": video.title or "",
            "description": video.description or "",
            "author": video.author or "",
            "theme": video.theme or "",
            "tags": video.tags or "",
            "transcription": video.transcription or "",
            "ocr_text": video.ocr_text or "",
        },
    )


async def search_videos(session, query, *, theme=None, source=None, language=None, limit=50, offset=0):
    from sqlalchemy import func, or_, select

    from app.database.models import Video
    from app.services.library_sync import filter_existing_videos, purge_missing_library_videos

    await purge_missing_library_videos(session)

    if query.strip():
        fts_query = " OR ".join(part for part in query.split() if part.strip())
        result = await session.execute(
            text(
                """
                SELECT video_id, bm25(video_fts) AS score
                FROM video_fts
                WHERE video_fts MATCH :query
                ORDER BY score
                LIMIT :limit OFFSET :offset
                """
            ),
            {"query": fts_query, "limit": limit, "offset": offset},
        )
        rows = result.fetchall()
        video_ids = [row[0] for row in rows]

        if not video_ids:
            return [], 0

        videos_result = await session.execute(select(Video).where(Video.id.in_(video_ids)))
        videos = filter_existing_videos(list(videos_result.scalars().all()))
        videos.sort(key=lambda item: video_ids.index(item.id))

        count_result = await session.execute(
            text("SELECT COUNT(*) FROM video_fts WHERE video_fts MATCH :query"),
            {"query": fts_query},
        )
        total = count_result.scalar() or 0
        return videos, total

    stmt = select(Video).order_by(Video.created_at.desc())
    if theme:
        stmt = stmt.where(Video.theme.ilike(f"%{theme}%"))
    if source:
        stmt = stmt.where(Video.source == source)
    if language:
        stmt = stmt.where(or_(Video.language == language, Video.language.is_(None)))

    # Busca um pouco a mais e filtra arquivos ausentes.
    result = await session.execute(stmt.limit(limit + 50).offset(offset))
    videos = filter_existing_videos(list(result.scalars().all()))[:limit]

    count_stmt = select(func.count()).select_from(Video)
    if theme:
        count_stmt = count_stmt.where(Video.theme.ilike(f"%{theme}%"))
    if source:
        count_stmt = count_stmt.where(Video.source == source)
    total = await session.scalar(count_stmt) or 0
    return videos, total
