import time

from app.config import settings
from app.workers import redis_worker
from app.workers.job_queue import RedisJobQueue
from app.workers.jobs import JobEnvelope


class FakeRedis:
    def __init__(self):
        self.lists = {}
        self.sorted_sets = {}
        self.values = {}
        self.hashes = {}

    async def lpush(self, key, value):
        self.lists.setdefault(key, []).insert(0, value)

    async def rpoplpush(self, source, destination):
        values = self.lists.setdefault(source, [])
        if not values:
            return None
        value = values.pop()
        self.lists.setdefault(destination, []).insert(0, value)
        return value

    async def lrem(self, key, count, value):
        values = self.lists.setdefault(key, [])
        if value in values:
            values.remove(value)
            return 1
        return 0

    async def zadd(self, key, mapping):
        self.sorted_sets.setdefault(key, {}).update(mapping)

    async def zrangebyscore(self, key, minimum, maximum):
        return [
            value
            for value, score in self.sorted_sets.get(key, {}).items()
            if score <= float(maximum)
        ]

    async def zrem(self, key, value):
        return int(self.sorted_sets.get(key, {}).pop(value, None) is not None)

    async def exists(self, key):
        return int(key in self.values)

    async def set(self, key, value, **kwargs):
        self.values[key] = value

    async def hincrby(self, key, field, amount):
        current = self.hashes.setdefault(key, {})
        current[field] = current.get(field, 0) + amount

    async def llen(self, key):
        return len(self.lists.get(key, []))

    async def zcard(self, key):
        return len(self.sorted_sets.get(key, {}))

    async def lrange(self, key, start, end):
        values = self.lists.get(key, [])
        return values[start:] if end == -1 else values[start : end + 1]


async def test_redis_queue_publishes_named_job_without_local_execution(monkeypatch):
    client = FakeRedis()
    queue = RedisJobQueue()
    queue._redis = client
    called = False

    async def local_job():
        nonlocal called
        called = True

    await queue.enqueue_task(
        "collection", {"collection_id": 7}, local_job, label="collection-7"
    )

    raw = client.lists[settings.redis_queue_key][0]
    envelope = JobEnvelope.from_json(raw)
    assert envelope.task == "collection"
    assert envelope.payload == {"collection_id": 7}
    assert called is False


async def test_worker_acknowledges_success_and_deduplicates(monkeypatch):
    client = FakeRedis()
    job = JobEnvelope(task="collection", payload={"collection_id": 7})
    raw = job.to_json()
    processing = f"{settings.redis_queue_key}:processing"
    client.lists[processing] = [raw]
    calls = []

    async def handle(task, payload):
        calls.append((task, payload))

    monkeypatch.setattr(redis_worker, "_handle", handle)
    assert await redis_worker.process_reserved_job(client, raw) == "completed"
    assert client.lists[processing] == []
    assert calls == [("collection", {"collection_id": 7})]

    client.lists[processing] = [raw]
    assert await redis_worker.process_reserved_job(client, raw) == "duplicate"
    assert len(calls) == 1


async def test_worker_schedules_retry_then_moves_it_back(monkeypatch):
    client = FakeRedis()
    job = JobEnvelope(task="collection", payload={"collection_id": 7})
    raw = job.to_json()
    processing = f"{settings.redis_queue_key}:processing"
    delayed = f"{settings.redis_queue_key}:delayed"
    client.lists[processing] = [raw]

    async def fail(*args):
        raise RuntimeError("temporary")

    monkeypatch.setattr(redis_worker, "_handle", fail)
    assert await redis_worker.process_reserved_job(client, raw) == "retry"
    retry_raw = next(iter(client.sorted_sets[delayed]))
    assert JobEnvelope.from_json(retry_raw).attempt == 2

    released = await redis_worker.release_due_retries(client, now=time.time() + 60)
    assert released == 1
    assert retry_raw in client.lists[settings.redis_queue_key]


async def test_worker_dead_letters_invalid_and_exhausted_jobs(monkeypatch):
    client = FakeRedis()
    processing = f"{settings.redis_queue_key}:processing"
    dead = f"{settings.redis_queue_key}:dead"
    client.lists[processing] = ["invalid-json"]
    assert await redis_worker.process_reserved_job(client, "invalid-json") == "dead"
    assert "invalid-json" in client.lists[dead]

    job = JobEnvelope(
        task="collection", payload={"collection_id": 7}, attempt=3, max_attempts=3
    )
    raw = job.to_json()
    client.lists[processing] = [raw]

    async def fail(*args):
        raise RuntimeError("permanent")

    monkeypatch.setattr(redis_worker, "_handle", fail)
    assert await redis_worker.process_reserved_job(client, raw) == "dead"
    assert JobEnvelope.from_json(client.lists[dead][0]).job_id == job.job_id


async def test_worker_recovers_abandoned_jobs():
    client = FakeRedis()
    processing = f"{settings.redis_queue_key}:processing"
    client.lists[processing] = ["job-a", "job-b"]

    assert await redis_worker.recover_abandoned(client) == 2
    assert sorted(client.lists[settings.redis_queue_key]) == ["job-a", "job-b"]
    assert client.lists[processing] == []


async def test_redis_operational_status_and_dead_letter_retry():
    client = FakeRedis()
    queue = RedisJobQueue()
    queue._redis = client
    job = JobEnvelope(
        task="collection", payload={"collection_id": 7}, attempt=3, max_attempts=3
    )
    dead_key = f"{settings.redis_queue_key}:dead"
    client.lists[settings.redis_queue_key] = ["queued"]
    client.lists[f"{settings.redis_queue_key}:processing"] = ["active"]
    client.lists[dead_key] = [job.to_json(), "invalid-json"]
    client.sorted_sets[f"{settings.redis_queue_key}:delayed"] = {"later": time.time()}

    status = await queue.operational_status()
    dead = await queue.list_dead_jobs()
    retried = await queue.retry_dead_job(job.job_id)

    assert status["size"] == 1
    assert status["processing"] == 1
    assert status["delayed"] == 1
    assert status["dead"] == 2
    assert dead[0]["job_id"] == job.job_id
    assert dead[1]["invalid"] is True
    assert retried is True
    queued_job = JobEnvelope.from_json(client.lists[settings.redis_queue_key][0])
    assert queued_job.job_id == job.job_id
    assert queued_job.attempt == 1
