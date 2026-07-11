from __future__ import annotations

import asyncio

from sqlalchemy import text

from app.database.db import SessionLocal
from app.services.ffmpeg_utils import find_ffmpeg, find_ffprobe
from app.services.storage_policy import get_storage_usage
from app.storage import get_storage


async def readiness_status() -> dict:
    checks = {}
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = {"ready": True}
    except Exception as exc:
        checks["database"] = {"ready": False, "detail": str(exc)}

    storage = get_storage().status()
    policy = await asyncio.to_thread(get_storage_usage)
    checks["storage"] = {
        "ready": bool(storage.get("ready")) and policy.ready,
        "detail": {**storage, "policy": policy.as_dict()},
    }
    ffmpeg, ffprobe = await asyncio.gather(
        asyncio.to_thread(find_ffmpeg), asyncio.to_thread(find_ffprobe)
    )
    checks["ffmpeg"] = {"ready": bool(ffmpeg), "ffprobe_ready": bool(ffprobe)}
    return {"ready": all(check["ready"] for check in checks.values()), "checks": checks}
