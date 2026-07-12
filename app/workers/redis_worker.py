"""Worker Redis opcional: python -m app.workers.redis_worker

Consome payloads nomeados publicados via RedisJobQueue.enqueue_named.
"""

from __future__ import annotations

import asyncio
import logging
import time

from app.config import settings
from app.database.db import SessionLocal, init_db
from app.workers.jobs import JobEnvelope

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("redis_worker")


def _keys() -> tuple[str, str, str, str]:
    queue = settings.redis_queue_key
    return queue, f"{queue}:processing", f"{queue}:delayed", f"{queue}:dead"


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


async def recover_abandoned(client) -> int:
    """Devolve ao início da fila todos os jobs reservados por worker encerrado."""
    queue, processing, _, _ = _keys()
    recovered = 0
    while True:
        raw = await client.rpoplpush(processing, queue)
        if raw is None:
            return recovered
        recovered += 1


async def release_due_retries(client, *, now: float | None = None) -> int:
    queue, _, delayed, _ = _keys()
    due = await client.zrangebyscore(delayed, "-inf", now or time.time())
    for raw in due:
        if await client.zrem(delayed, raw):
            await client.lpush(queue, raw)
    return len(due)


async def process_reserved_job(client, raw: str) -> str:
    """Executa e confirma um job já movido para a lista processing."""
    _, processing, delayed, dead = _keys()
    job = None
    try:
        job = JobEnvelope.from_json(raw)
        completed_key = f"mediaos:job:completed:{job.job_id}"
        if await client.exists(completed_key):
            await client.lrem(processing, 1, raw)
            return "duplicate"
        logger.info("Executando job=%s task=%s tentativa=%s", job.job_id, job.task, job.attempt)
        await _handle(job.task, job.payload)
        await client.set(completed_key, "1", ex=7 * 24 * 3600)
        await client.lrem(processing, 1, raw)
        await client.hincrby("mediaos:queue:stats", "completed", 1)
        return "completed"
    except Exception:
        logger.exception("Falha no job Redis: %s", raw)
        await client.lrem(processing, 1, raw)
        if job is None:
            await client.lpush(dead, raw)
            return "dead"
        if job.attempt < job.max_attempts:
            retry = job.next_attempt().to_json()
            delay = min(300, 2 ** (job.attempt - 1) * 5)
            await client.zadd(delayed, {retry: time.time() + delay})
            await client.hincrby("mediaos:queue:stats", "retried", 1)
            return "retry"
        await client.lpush(dead, job.to_json())
        await client.hincrby("mediaos:queue:stats", "failed", 1)
        return "dead"


async def run_forever() -> None:
    try:
        import redis.asyncio as redis
    except ImportError as exc:
        raise SystemExit("Instale redis: pip install redis") from exc

    await init_db()
    client = redis.from_url(settings.redis_url, decode_responses=True)
    await client.ping()
    recovered = await recover_abandoned(client)
    if recovered:
        logger.warning("Recuperados %s jobs abandonados", recovered)
    logger.info("Worker Redis ouvindo %s", settings.redis_queue_key)

    while True:
        await release_due_retries(client)
        queue, processing, _, _ = _keys()
        raw = await client.brpoplpush(queue, processing, timeout=5)
        if not raw:
            continue
        await process_reserved_job(client, raw)


def main() -> None:
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
