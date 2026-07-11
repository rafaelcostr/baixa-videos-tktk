"""Compatibilidade: use app.modules.discovery.extra."""

from app.modules.discovery.extra import discover_coverr_urls, discover_mixkit_urls

__all__ = ["discover_coverr_urls", "discover_mixkit_urls"]
