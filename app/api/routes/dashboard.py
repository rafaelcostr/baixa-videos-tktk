from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import DashboardStats
from app.database.db import get_db
from app.services.dashboard import get_dashboard_stats

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardStats)
async def dashboard(session: AsyncSession = Depends(get_db)):
    data = await get_dashboard_stats(session)
    return DashboardStats(**data)
