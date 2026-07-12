import socket

import pytest

from app.core.security import (
    is_path_under_root,
    resolve_external_url,
    validate_external_url,
    validate_resolved_external_url,
    validate_theme,
)


@pytest.mark.parametrize("theme", ["futebol brasileiro", "Viagem, praia", "ação-e-reação"])
def test_validate_theme_accepts_regular_text(theme):
    assert validate_theme(f"  {theme}  ") == theme


@pytest.mark.parametrize("theme", ["a", "../segredo", "tema/pasta", "tema<script>"])
def test_validate_theme_rejects_unsafe_values(theme):
    with pytest.raises(ValueError):
        validate_theme(theme)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "http://localhost/admin",
        "http://127.0.0.1/private",
        "http://10.0.0.1/private",
        "http://169.254.169.254/metadata",
        "http://service.internal/hook",
    ],
)
def test_validate_external_url_blocks_unsafe_destinations(url):
    with pytest.raises(ValueError):
        validate_external_url(url)


def test_validate_external_url_accepts_public_https_url():
    assert validate_external_url("https://example.com/hook") == "https://example.com/hook"


def test_resolved_url_blocks_dns_pointing_to_private_ip(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))],
    )

    with pytest.raises(ValueError, match="rede não permitida"):
        validate_resolved_external_url("https://example.com/hook")


def test_resolved_url_accepts_public_dns_result(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))],
    )

    assert validate_resolved_external_url("https://example.com/hook") == "https://example.com/hook"
    assert resolve_external_url("https://example.com/hook") == (
        "https://example.com/hook",
        ["93.184.216.34"],
    )


def test_is_path_under_root(tmp_path):
    root = tmp_path / "media"
    child = root / "videos" / "clip.mp4"
    outside = tmp_path / "secret.txt"

    assert is_path_under_root(str(child), str(root)) is True
    assert is_path_under_root(str(outside), str(root)) is False
