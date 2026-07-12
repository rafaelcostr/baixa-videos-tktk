from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

_THEME_PATTERN = re.compile(r"^[\w\s\-.,áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]+$", re.UNICODE)


def validate_theme(theme: str) -> str:
    cleaned = theme.strip()
    if len(cleaned) < 2 or len(cleaned) > 255:
        raise ValueError("Tema deve ter entre 2 e 255 caracteres")
    if ".." in cleaned or "/" in cleaned or "\\" in cleaned:
        raise ValueError("Tema contém caracteres inválidos")
    if not _THEME_PATTERN.match(cleaned):
        raise ValueError("Tema contém caracteres não permitidos")
    return cleaned


def validate_external_url(url: str) -> str:
    """Bloqueia SSRF para redes privadas e hosts locais (webhooks)."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL deve usar HTTP ou HTTPS")
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError("Host inválido")

    blocked_names = {
        "localhost",
        "metadata.google.internal",
        "metadata.google",
        "0.0.0.0",
    }
    if host in blocked_names or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("URL não permitida")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("URL não permitida")
    except ValueError as exc:
        if "URL não permitida" in str(exc):
            raise
        # hostname DNS — permitido se não for bloqueado por nome

    return cleaned


def validate_resolved_external_url(url: str) -> str:
    """Valida também os IPs retornados pelo DNS antes de uma conexão externa."""
    resolve_external_url(url)
    return url.strip()


def resolve_external_url(url: str) -> tuple[str, list[str]]:
    """Valida a URL e devolve os IPs públicos aprovados para conexão fixada."""
    cleaned = validate_external_url(url)
    parsed = urlparse(cleaned)
    host = parsed.hostname or ""
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("Não foi possível resolver o host") from exc

    if not addresses:
        raise ValueError("Host não possui endereço válido")

    approved: list[str] = []
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if (
            not ip.is_global
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
        ):
            raise ValueError("URL resolve para uma rede não permitida")
        normalized = str(ip)
        if normalized not in approved:
            approved.append(normalized)
    return cleaned, approved


def is_path_under_root(path: str, root: str) -> bool:
    from pathlib import Path

    try:
        resolved = Path(path).resolve()
        base = Path(root).resolve()
        return resolved == base or base in resolved.parents
    except OSError:
        return False
