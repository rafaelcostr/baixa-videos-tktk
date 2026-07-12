from __future__ import annotations

import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.database.db import SessionLocal
from app.database.models import Collection, ScheduledJob
from app.utils import slugify
from app.workers.job_queue import job_queue
from app.workers.pipeline import pipeline

logger = logging.getLogger(__name__)

DAY_MAP = {
    "mon": "mon",
    "tue": "tue",
    "wed": "wed",
    "thu": "thu",
    "fri": "fri",
    "sat": "sat",
    "sun": "sun",
}

scheduler = AsyncIOScheduler()


async def run_scheduled_job(job_id: int) -> None:
    async with SessionLocal() as session:
        job = await session.get(ScheduledJob, job_id)
        if not job or not job.enabled:
            return

        collection = Collection(
            theme=job.theme.strip(),
            theme_slug=slugify(job.theme),
            quantity_requested=job.quantity,
            languages=job.languages,
            max_duration=job.max_duration,
            sources=job.sources,
            status="pending",
        )
        session.add(collection)
        job.last_run_at = datetime.now(timezone.utc)
        await session.commit()
        await session.refresh(collection)

        logger.info("Agendamento '%s' iniciou coleta %s", job.name, collection.id)

        async def run_job():
            await pipeline.run(collection.id)

        await job_queue.enqueue_task(
            "collection",
            {"collection_id": collection.id},
            run_job,
            label=f"scheduled-{collection.id}",
        )


def _cron_days(days_csv: str) -> str:
    days = [DAY_MAP.get(part.strip().lower(), part.strip().lower()) for part in days_csv.split(",")]
    days = [day for day in days if day]
    return ",".join(days) if days else "mon-sun"


def register_job(job: ScheduledJob) -> None:
    job_id = f"scheduled_job_{job.id}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)

    if not job.enabled:
        return

    trigger = CronTrigger(
        day_of_week=_cron_days(job.days_of_week),
        hour=job.hour,
        minute=job.minute,
    )
    scheduler.add_job(
        run_scheduled_job,
        trigger=trigger,
        id=job_id,
        args=[job.id],
        replace_existing=True,
    )


async def load_scheduled_jobs() -> None:
    async with SessionLocal() as session:
        result = await session.execute(select(ScheduledJob).where(ScheduledJob.enabled.is_(True)))
        jobs = list(result.scalars().all())

    for job in jobs:
        register_job(job)

    logger.info("Agendamentos carregados: %s", len(jobs))


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.start()


def shutdown_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
