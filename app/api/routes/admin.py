from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ClusterResponse, DuplicateGroupsResponse
from app.core.auth import require_api_key
from app.database.db import SessionLocal, get_db
from app.database.models import Video
from app.modules.catalog import find_duplicate_groups, run_clustering
from app.modules.intelligence import reanalyze_video
from app.services.storage_policy import cleanup_old_temp_files, get_storage_usage
from app.workers.job_queue import job_queue

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/cluster", response_model=ClusterResponse)
async def cluster_library(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    result = await run_clustering(session)
    return ClusterResponse(**result)


@router.get("/duplicates", response_model=DuplicateGroupsResponse)
async def list_duplicates(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    groups = await find_duplicate_groups(session)
    return DuplicateGroupsResponse(total=len(groups), groups=groups)


@router.post("/reindex-all")
async def reindex_all(_: None = Depends(require_api_key)):
    async def job():
        async with SessionLocal() as session:
            result = await session.execute(select(Video.id))
            for video_id in result.scalars().all():
                await reanalyze_video(session, video_id)

    await job_queue.enqueue(job, label="reindex-all")
    return {"ok": True, "message": "Reindex enfileirado"}


@router.get("/queue")
async def queue_status(_: None = Depends(require_api_key)):
    return {
        "size": job_queue.queue_size,
        "active": job_queue.active_jobs,
        "completed": job_queue.completed_jobs,
        "failed": job_queue.failed_jobs,
    }


@router.get("/storage")
async def storage_status(_: None = Depends(require_api_key)):
    return get_storage_usage().as_dict()


@router.post("/storage/cleanup")
async def cleanup_storage(dry_run: bool = True, _: None = Depends(require_api_key)):
    return cleanup_old_temp_files(dry_run=dry_run)
