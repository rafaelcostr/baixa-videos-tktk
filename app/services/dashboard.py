from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import SyncEvent, Video, Webhook
from app.services.storage_policy import get_storage_usage
from app.workers.job_queue import job_queue


def get_storage_size_bytes() -> int:
    total = 0
    media_root = settings.media_dir
    if not media_root.exists():
        return 0
    for path in media_root.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                continue
    return total


async def get_dashboard_stats(session: AsyncSession) -> dict:
    from app.workers.pipeline import get_library_stats

    base = await get_library_stats(session)

    sources_result = await session.execute(
        select(Video.source, func.count()).group_by(Video.source).order_by(func.count().desc())
    )
    sources = [{"source": row[0], "count": row[1]} for row in sources_result.all()]

    clusters = await session.scalar(
        select(func.count(func.distinct(Video.cluster_id))).where(Video.cluster_id.is_not(None))
    )

    webhooks = await session.scalar(select(func.count()).select_from(Webhook).where(Webhook.enabled.is_(True)))

    return {
        **base,
        "sources": sources,
        "clusters": clusters or 0,
        "webhooks_active": webhooks or 0,
        "storage_bytes": get_storage_size_bytes(),
        "storage": get_storage_usage().as_dict(),
        "queue_size": job_queue.queue_size,
        "queue_active": job_queue.active_jobs,
        "queue_completed": job_queue.completed_jobs,
        "queue_failed": job_queue.failed_jobs,
    }


async def get_sync_payload(
    session: AsyncSession,
    *,
    since: datetime | None,
    limit: int,
) -> dict:
    stmt = select(SyncEvent).order_by(SyncEvent.created_at.asc())
    if since:
        stmt = stmt.where(SyncEvent.created_at > since)
    stmt = stmt.limit(limit)

    events = list((await session.execute(stmt)).scalars().all())
    return {
        "count": len(events),
        "events": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "entity_type": event.entity_type,
                "entity_id": event.entity_id,
                "payload": event.payload_json,
                "created_at": event.created_at.isoformat() if event.created_at else None,
            }
            for event in events
        ],
    }
