import asyncio

from app.workers.job_queue import MemoryJobQueue


async def test_memory_job_queue_executes_jobs():
    queue = MemoryJobQueue(workers=1)
    completed = asyncio.Event()

    async def job():
        completed.set()

    await queue.start()
    try:
        await queue.enqueue(job, label="test-job")
        await asyncio.wait_for(completed.wait(), timeout=1)
        await asyncio.wait_for(queue._queue.join(), timeout=1)
        assert queue.completed_jobs == 1
        assert queue.failed_jobs == 0
    finally:
        await queue.shutdown()


async def test_memory_job_queue_records_failures():
    queue = MemoryJobQueue(workers=1)

    async def failing_job():
        raise RuntimeError("expected failure")

    await queue.start()
    try:
        await queue.enqueue(failing_job, label="failing-job")
        await asyncio.wait_for(queue._queue.join(), timeout=1)
        assert queue.completed_jobs == 0
        assert queue.failed_jobs == 1
    finally:
        await queue.shutdown()
