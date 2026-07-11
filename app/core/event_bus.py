from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import MediaEvent
from app.services.webhooks import dispatch_webhook, record_sync_event

logger = logging.getLogger(__name__)


async def emit_event(
    session: AsyncSession,
    event: MediaEvent | str,
    *,
    entity_type: str,
    entity_id: int,
    payload: dict,
    webhook: bool = True,
) -> None:
    event_name = event.value if isinstance(event, MediaEvent) else str(event)
    await record_sync_event(
        session,
        event_type=event_name,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload,
    )
    if webhook:
        await dispatch_webhook(session, event_name, payload)
    logger.debug("Evento emitido: %s (%s/%s)", event_name, entity_type, entity_id)
