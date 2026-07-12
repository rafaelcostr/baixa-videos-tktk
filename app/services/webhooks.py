from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import resolve_external_url
from app.database.models import Webhook

logger = logging.getLogger(__name__)


async def dispatch_webhook(
    session: AsyncSession,
    event: str,
    payload: dict,
) -> None:
    result = await session.execute(
        select(Webhook).where(Webhook.enabled.is_(True))
    )
    hooks = list(result.scalars().all())

    for hook in hooks:
        events = {part.strip() for part in hook.events.split(",") if part.strip()}
        if event not in events and "*" not in events:
            continue
        await _send_webhook(hook.url, event, payload, hook.secret)


async def _send_webhook(url: str, event: str, payload: dict, secret: str | None) -> None:
    try:
        cleaned_url, approved_ips = await asyncio.to_thread(resolve_external_url, url)
    except ValueError as exc:
        logger.warning("Webhook bloqueado (URL inválida) %s: %s", url, exc)
        return

    timestamp = datetime.now(timezone.utc).isoformat()
    body = {
        "event": event,
        "timestamp": timestamp,
        "payload": payload,
    }
    headers = {"Content-Type": "application/json"}
    if secret:
        encoded = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        headers["X-MediaOS-Timestamp"] = timestamp
        headers["X-MediaOS-Signature"] = "sha256=" + hmac.new(
            secret.encode(), encoded, hashlib.sha256
        ).hexdigest()

    parsed = urlsplit(cleaned_url)
    host = parsed.hostname or ""
    default_port = 443 if parsed.scheme == "https" else 80
    port = parsed.port or default_port
    host_header = host if port == default_port else f"{host}:{port}"
    headers["Host"] = host_header

    last_error = None
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
        for ip in approved_ips:
            ip_host = f"[{ip}]" if ":" in ip else ip
            pinned_url = urlunsplit(
                (parsed.scheme, f"{ip_host}:{port}", parsed.path, parsed.query, "")
            )
            try:
                response = await client.post(
                    pinned_url,
                    json=body,
                    headers=headers,
                    extensions={"sni_hostname": host.encode("ascii")},
                )
                response.raise_for_status()
                return
            except httpx.TransportError as exc:
                last_error = exc
                continue
            except Exception as exc:
                logger.warning("Webhook falhou para %s: %s", url, exc)
                return
    logger.warning("Webhook falhou para %s: %s", url, last_error)


async def record_sync_event(
    session: AsyncSession,
    *,
    event_type: str,
    entity_type: str,
    entity_id: int,
    payload: dict,
) -> None:
    from app.database.models import SyncEvent

    session.add(
        SyncEvent(
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload_json=json.dumps(payload, ensure_ascii=False),
        )
    )
    await session.flush()
