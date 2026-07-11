from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from app.config import settings

_cpu_limit = asyncio.Semaphore(max(1, settings.cpu_concurrency))

async def run_cpu_bound(function: Callable[..., Any], /, *args, **kwargs):
    """Executa trabalho pesado sem ultrapassar o limite global de CPU."""
    async with _cpu_limit:
        return await asyncio.to_thread(function, *args, **kwargs)
