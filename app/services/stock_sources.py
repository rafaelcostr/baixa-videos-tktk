"""Compatibilidade: use app.modules.discovery.stock."""

from app.modules.discovery.stock import discover_pexels_urls, discover_pixabay_urls

__all__ = ["discover_pexels_urls", "discover_pixabay_urls"]
