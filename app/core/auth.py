from __future__ import annotations

import secrets

from fastapi import Header, HTTPException

from app.config import settings


def _configured_key() -> str:
    return (settings.contentos_api_key or "").strip()


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-Api-Key")) -> None:
    """Exige API key quando configurada ou quando REQUIRE_API_KEY=true."""
    key = _configured_key()
    if not key and not settings.require_api_key:
        return
    if not key:
        raise HTTPException(status_code=503, detail="API key não configurada no servidor")
    if not x_api_key or not secrets.compare_digest(x_api_key, key):
        raise HTTPException(status_code=401, detail="API key inválida")


def optional_api_key(x_api_key: str | None = Header(default=None, alias="X-Api-Key")) -> None:
    """Valida API key apenas se o cliente enviar ou se a chave estiver configurada."""
    key = _configured_key()
    if not key:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, key):
        raise HTTPException(status_code=401, detail="API key inválida")
