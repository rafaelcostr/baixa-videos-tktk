from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ScheduleCreate, ScheduleResponse
from app.core.auth import require_api_key
from app.core.security import validate_theme
from app.database.db import get_db
from app.database.models import ScheduledJob
from app.services.scheduler_service import register_job

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


@router.post("", response_model=ScheduleResponse)
async def create_schedule(
    payload: ScheduleCreate,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    try:
        theme = validate_theme(payload.theme)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job = ScheduledJob(
        name=payload.name.strip(),
        theme=theme,
        quantity=payload.quantity,
        hour=payload.hour,
        minute=payload.minute,
        days_of_week=",".join(payload.days_of_week),
        languages=",".join(payload.languages),
        max_duration=payload.max_duration,
        sources=",".join(payload.sources),
        enabled=payload.enabled,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    register_job(job)
    return job


@router.get("", response_model=list[ScheduleResponse])
async def list_schedules(session: AsyncSession = Depends(get_db)):
    result = await session.execute(select(ScheduledJob).order_by(ScheduledJob.created_at.desc()))
    return list(result.scalars().all())


@router.patch("/{schedule_id}/toggle", response_model=ScheduleResponse)
async def toggle_schedule(
    schedule_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    job = await session.get(ScheduledJob, schedule_id)
    if not job:
        raise HTTPException(status_code=404, detail="Agendamento não encontrado")

    job.enabled = not job.enabled
    await session.commit()
    await session.refresh(job)
    register_job(job)
    return job


@router.delete("/{schedule_id}")
async def delete_schedule(
    schedule_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    job = await session.get(ScheduledJob, schedule_id)
    if not job:
        raise HTTPException(status_code=404, detail="Agendamento não encontrado")

    await session.delete(job)
    await session.commit()

    from app.services.scheduler_service import scheduler

    job_key = f"scheduled_job_{schedule_id}"
    if scheduler.get_job(job_key):
        scheduler.remove_job(job_key)

    return {"ok": True}
