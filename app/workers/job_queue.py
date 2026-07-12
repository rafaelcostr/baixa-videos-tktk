from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from app.config import settings
from app.workers.jobs import JobEnvelope

logger = logging.getLogger(__name__)

JobCallable = Callable[[], Awaitable[Any]]
_STOP = object()


class JobQueueProtocol(Protocol):
    workers: int
    active_jobs: int
    completed_jobs: int
    failed_jobs: int

    async def start(self) -> None: ...

    async def shutdown(self) -> None: ...

    async def enqueue(self, job: JobCallable, *, label: str = "job") -> None: ...

    async def enqueue_task(
        self, task: str, payload: dict, local_job: JobCallable, *, label: str
    ) -> None: ...

    @property
    def queue_size(self) -> int: ...

    def status(self) -> dict: ...


class MemoryJobQueue:
    def __init__(self, workers: int = 2) -> None:
        self.workers = workers
        self._queue: asyncio.Queue[Any] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []
        self._running = False
        self.active_jobs = 0
        self.completed_jobs = 0
        self.failed_jobs = 0
        self.backend = "memory"

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        for index in range(self.workers):
            self._tasks.append(asyncio.create_task(self._worker(index)))

    async def shutdown(self) -> None:
        self._running = False
        for _ in self._tasks:
            await self._queue.put(_STOP)
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    async def enqueue(self, job: JobCallable, *, label: str = "job") -> None:
        await self._queue.put(job)
        logger.info("Job enfileirado: %s (fila=%s)", label, self._queue.qsize())

    async def enqueue_task(
        self, task: str, payload: dict, local_job: JobCallable, *, label: str
    ) -> None:
        await self.enqueue(local_job, label=label)

    @property
    def queue_size(self) -> int:
        return self._queue.qsize()

    def status(self) -> dict:
        return {
            "backend": self.backend,
            "size": self.queue_size,
            "active": self.active_jobs,
            "completed": self.completed_jobs,
            "failed": self.failed_jobs,
            "workers": self.workers,
        }

    async def operational_status(self) -> dict:
        return self.status()

    async def list_dead_jobs(self, limit: int = 50) -> list[dict]:
        return []

    async def retry_dead_job(self, job_id: str) -> bool:
        return False

    async def _worker(self, worker_id: int) -> None:
        while True:
            job = await self._queue.get()
            if job is _STOP:
                self._queue.task_done()
                break

            self.active_jobs += 1
            try:
                await job()
                self.completed_jobs += 1
            except Exception:
                self.failed_jobs += 1
                logger.exception("Job falhou no worker %s", worker_id)
            finally:
                self.active_jobs -= 1
                self._queue.task_done()


class RedisJobQueue(MemoryJobQueue):
    """Publica jobs serializáveis para workers externos quando Redis está saudável."""

    def __init__(self, workers: int = 2) -> None:
        super().__init__(workers=workers)
        self.backend = "redis"
        self._redis = None

    async def _get_redis(self):
        if self._redis is not None:
            return self._redis
        try:
            import redis.asyncio as redis
        except ImportError as exc:
            raise RuntimeError(
                "JOB_QUEUE_BACKEND=redis requer redis. Instale: pip install redis"
            ) from exc
        self._redis = redis.from_url(settings.redis_url, decode_responses=True)
        await self._redis.ping()
        return self._redis

    async def start(self) -> None:
        try:
            await self._get_redis()
            logger.info("Redis conectado: %s", settings.redis_url)
            self._running = True
        except Exception as exc:
            logger.warning("Redis indisponível (%s) — usando só fila em memória", exc)
            self.backend = "redis_fallback_memory"
            await super().start()

    async def shutdown(self) -> None:
        if self.backend == "redis_fallback_memory":
            await super().shutdown()
        else:
            self._running = False
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def enqueue(self, job: JobCallable, *, label: str = "job") -> None:
        if self.backend == "redis":
            raise RuntimeError("Backend Redis exige enqueue_task com tarefa serializável")
        await super().enqueue(job, label=label)

    async def enqueue_task(
        self, task: str, payload: dict, local_job: JobCallable, *, label: str
    ) -> None:
        if self.backend == "redis":
            await self.enqueue_named(task, payload, label=label)
            return
        await super().enqueue_task(task, payload, local_job, label=label)

    async def enqueue_named(self, task: str, payload: dict, *, label: str | None = None) -> None:
        """Publica tarefa serializável para workers Redis externos."""
        body = JobEnvelope(task=task, payload=payload, label=label or task).to_json()
        try:
            client = await self._get_redis()
            await client.lpush(settings.redis_queue_key, body)
            await client.hincrby("mediaos:queue:stats", "enqueued", 1)
            logger.info("Job Redis publicado: %s", label or task)
        except Exception as exc:
            logger.warning("Falha ao publicar no Redis: %s", exc)

    async def _publish_meta(self, label: str) -> None:
        if self._redis is None and self.backend == "redis_fallback_memory":
            return
        try:
            client = await self._get_redis()
            await client.hincrby("mediaos:queue:stats", "enqueued", 1)
            await client.lpush(
                f"{settings.redis_queue_key}:meta",
                json.dumps({"label": label}),
            )
            await client.ltrim(f"{settings.redis_queue_key}:meta", 0, 199)
        except Exception:
            pass

    def status(self) -> dict:
        data = super().status()
        data["redis_url"] = settings.redis_url
        data["redis_queue_key"] = settings.redis_queue_key
        data["processing_key"] = f"{settings.redis_queue_key}:processing"
        data["dead_key"] = f"{settings.redis_queue_key}:dead"
        return data

    async def operational_status(self) -> dict:
        data = self.status()
        if self.backend != "redis":
            return data
        client = await self._get_redis()
        queue = settings.redis_queue_key
        data.update(
            {
                "size": await client.llen(queue),
                "processing": await client.llen(f"{queue}:processing"),
                "delayed": await client.zcard(f"{queue}:delayed"),
                "dead": await client.llen(f"{queue}:dead"),
            }
        )
        return data

    async def list_dead_jobs(self, limit: int = 50) -> list[dict]:
        if self.backend != "redis":
            return []
        client = await self._get_redis()
        rows = await client.lrange(f"{settings.redis_queue_key}:dead", 0, max(0, limit - 1))
        jobs = []
        for raw in rows:
            try:
                jobs.append(json.loads(raw))
            except json.JSONDecodeError:
                jobs.append({"job_id": None, "raw": raw, "invalid": True})
        return jobs

    async def retry_dead_job(self, job_id: str) -> bool:
        if self.backend != "redis":
            return False
        client = await self._get_redis()
        dead_key = f"{settings.redis_queue_key}:dead"
        for raw in await client.lrange(dead_key, 0, -1):
            try:
                job = JobEnvelope.from_json(raw)
            except (ValueError, TypeError, json.JSONDecodeError):
                continue
            if job.job_id != job_id:
                continue
            if not await client.lrem(dead_key, 1, raw):
                return False
            retry = JobEnvelope(
                task=job.task,
                payload=job.payload,
                label=job.label,
                job_id=job.job_id,
                attempt=1,
                max_attempts=job.max_attempts,
                created_at=job.created_at,
            )
            await client.lpush(settings.redis_queue_key, retry.to_json())
            return True
        return False


def create_job_queue() -> MemoryJobQueue:
    backend = (settings.job_queue_backend or "memory").strip().lower()
    workers = settings.worker_concurrency
    if backend == "redis":
        return RedisJobQueue(workers=workers)
    return MemoryJobQueue(workers=workers)


job_queue: MemoryJobQueue = create_job_queue()
