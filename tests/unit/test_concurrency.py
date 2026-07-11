import asyncio

from app.core.concurrency import run_cpu_bound


async def test_run_cpu_bound_executes_function_in_worker_thread():
    main_thread = await asyncio.to_thread(lambda: None)

    result = await run_cpu_bound(lambda left, right: left + right, 20, 22)

    assert main_thread is None
    assert result == 42
