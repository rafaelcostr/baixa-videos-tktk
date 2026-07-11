from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import WebhookCreate, WebhookPublicResponse, WebhookResponse
from app.core.auth import require_api_key
from app.core.security import validate_external_url
from app.database.db import get_db
from app.database.models import Webhook

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("", response_model=WebhookResponse)
async def create_webhook(
    payload: WebhookCreate,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    try:
        url = validate_external_url(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    hook = Webhook(
        name=payload.name.strip(),
        url=url,
        secret=payload.secret,
        events=",".join(payload.events),
        enabled=payload.enabled,
    )
    session.add(hook)
    await session.commit()
    await session.refresh(hook)
    return hook


@router.get("", response_model=list[WebhookPublicResponse])
async def list_webhooks(
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    result = await session.execute(select(Webhook).order_by(Webhook.created_at.desc()))
    return list(result.scalars().all())


@router.delete("/{webhook_id}")
async def delete_webhook(
    webhook_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    hook = await session.get(Webhook, webhook_id)
    if not hook:
        raise HTTPException(status_code=404, detail="Webhook não encontrado")
    await session.delete(hook)
    await session.commit()
    return {"ok": True}
