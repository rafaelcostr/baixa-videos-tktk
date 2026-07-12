from __future__ import annotations

from uuid import uuid4

import pytest

from app.config import settings
from app.workers import redis_worker
from app.workers.job_queue import RedisJobQueue
from app.workers.jobs import JobEnvelope

pytestmark = [pytest.mark.integration, pytest.mark.redis]


@pytest.fixture
async def redis_client(monkeypatch):
    redis = pytest.importorskip("redis.asyncio")
    client = redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await client.ping()
    except Exception as exc:
        await client.aclose()
        pytest.skip(f"Redis indisponível: {exc}")

    queue_key = f"mediaos:test:{uuid4().hex}"
    monkeypatch.setattr(settings, "redis_queue_key", queue_key)
    yield client, queue_key

    keys = [
        queue_key,
        f"{queue_key}:processing",
        f"{queue_key}:delayed",
        f"{queue_key}:dead",
        f"{queue_key}:meta",
    ]
    completed = await client.keys("mediaos:job:completed:test-*")
    await client.delete(*keys, *completed)
    await client.aclose()


async def test_real_redis_publish_reserve_and_complete(redis_client, monkeypatch):
    client, queue_key = redis_client
    queue = RedisJobQueue(workers=1)
    queue._redis = client
    handled = []

    async def fake_handle(task, payload):
        handled.append((task, payload))

    monkeypatch.setattr(redis_worker, "_handle", fake_handle)
    envelope = JobEnvelope(
        task="reanalyze",
        payload={"video_id": 42},
        label="integration",
        job_id=f"test-{uuid4().hex}",
    )
    await client.lpush(queue_key, envelope.to_json())

    raw = await client.brpoplpush(queue_key, f"{queue_key}:processing", timeout=1)
    assert raw is not None
    assert await redis_worker.process_reserved_job(client, raw) == "completed"
    assert handled == [("reanalyze", {"video_id": 42})]
    assert await client.llen(f"{queue_key}:processing") == 0


async def test_real_redis_retry_release_and_dead_letter(redis_client, monkeypatch):
    client, queue_key = redis_client

    async def failing_handle(task, payload):
        raise RuntimeError("falha controlada")

    monkeypatch.setattr(redis_worker, "_handle", failing_handle)
    envelope = JobEnvelope(
        task="reanalyze",
        payload={"video_id": 99},
        label="integration-retry",
        job_id=f"test-{uuid4().hex}",
        max_attempts=2,
    )
    raw = envelope.to_json()
    await client.lpush(f"{queue_key}:processing", raw)

    assert await redis_worker.process_reserved_job(client, raw) == "retry"
    assert await client.zcard(f"{queue_key}:delayed") == 1
    assert await redis_worker.release_due_retries(client, now=10**12) == 1

    retry_raw = await client.rpoplpush(queue_key, f"{queue_key}:processing")
    assert await redis_worker.process_reserved_job(client, retry_raw) == "dead"
    assert await client.llen(f"{queue_key}:dead") == 1


async def test_real_redis_recovers_abandoned_job(redis_client):
    client, queue_key = redis_client
    raw = JobEnvelope(task="collection", payload={"collection_id": 7}).to_json()
    await client.lpush(f"{queue_key}:processing", raw)

    assert await redis_worker.recover_abandoned(client) == 1
    assert await client.llen(f"{queue_key}:processing") == 0
    assert await client.llen(queue_key) == 1
