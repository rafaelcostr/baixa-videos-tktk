"""Worker Redis opcional: python -m app.workers.redis_worker

Consome payloads nomeados publicados via RedisJobQueue.enqueue_named.
"""

from __future__ import annotations

import asyncio
import logging

from app.config import settings
from app.database.db import SessionLocal, init_db
from app.workers.jobs import JobEnvelope

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("redis_worker")


async def _handle(task: str, payload: dict) -> None:
    if task == "collection":
        from app.workers.pipeline import pipeline

        await pipeline.run(int(payload["collection_id"]))
        return

    if task == "reanalyze":
        from app.modules.intelligence import reanalyze_video

        async with SessionLocal() as session:
            await reanalyze_video(session, int(payload["video_id"]))
        return

    if task == "reprocess":
        from app.modules.intelligence import reanalyze_video

        async with SessionLocal() as session:
            for video_id in payload.get("video_ids") or []:
                await reanalyze_video(session, int(video_id))
            await session.commit()
        return

    if task == "reindex_all":
        from sqlalchemy import select

        from app.database.models import Video
        from app.modules.intelligence import reanalyze_video

        async with SessionLocal() as session:
            result = await session.execute(select(Video.id))
            for video_id in result.scalars().all():
                await reanalyze_video(session, video_id)
        return

    if task == "cluster":
        from app.modules.catalog import run_clustering

        async with SessionLocal() as session:
            await run_clustering(session)
            await session.commit()
        return

    raise ValueError(f"Tarefa desconhecida: {task}")


async def run_forever() -> None:
    try:
        import redis.asyncio as redis
    except ImportError as exc:
        raise SystemExit("Instale redis: pip install redis") from exc

    await init_db()
    client = redis.from_url(settings.redis_url, decode_responses=True)
    await client.ping()
    logger.info("Worker Redis ouvindo %s", settings.redis_queue_key)

    while True:
        item = await client.brpop(settings.redis_queue_key, timeout=5)
        if not item:
            continue
        _, raw = item
        job = None
        try:
            job = JobEnvelope.from_json(raw)
            logger.info("Executando job=%s task=%s tentativa=%s", job.job_id, job.task, job.attempt)
            await _handle(job.task, job.payload)
        except Exception:
            logger.exception("Falha no job Redis: %s", raw)
            if job is None:
                await client.lpush(f"{settings.redis_queue_key}:dead", raw)
                continue
            if job.attempt < job.max_attempts:
                await client.lpush(settings.redis_queue_key, job.next_attempt().to_json())
            else:
                await client.lpush(f"{settings.redis_queue_key}:dead", job.to_json())


def main() -> None:
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
