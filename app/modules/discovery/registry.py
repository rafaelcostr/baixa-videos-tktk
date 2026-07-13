from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.modules.discovery.bilibili import discover_bilibili_items
from app.modules.discovery.contracts import SourceAdapter, SourceMeta
from app.modules.discovery.extra import discover_coverr_urls, discover_mixkit_urls
from app.modules.discovery.instagram import discover_instagram_items
from app.modules.discovery.pinterest import discover_pinterest_urls
from app.modules.discovery.reddit import discover_reddit_urls
from app.modules.discovery.stock import discover_pexels_urls, discover_pixabay_urls
from app.modules.discovery.tiktok import discover_tiktok_items
from app.modules.discovery.unsplash import discover_unsplash_urls
from app.modules.discovery.videvo import discover_videvo_urls
from app.modules.discovery.youtube import discover_youtube_shorts_urls


@dataclass
class CallableAdapter:
    meta: SourceMeta
    _discover: object

    def discover(self, theme: str, limit: int) -> list[str]:
        return self._discover(theme, limit)  # type: ignore[operator]


_REGISTRY: dict[str, SourceAdapter] = {}


def _register(adapter: SourceAdapter) -> SourceAdapter:
    _REGISTRY[adapter.meta.name] = adapter
    return adapter


def register_adapter(adapter: SourceAdapter) -> SourceAdapter:
    return _register(adapter)


def get_adapter(name: str) -> SourceAdapter | None:
    return _REGISTRY.get(name)


def list_adapters() -> list[SourceAdapter]:
    return list(_REGISTRY.values())


def list_source_names() -> list[str]:
    return list(_REGISTRY.keys())


def _build_default_registry() -> None:
    if _REGISTRY:
        return

    adapters = [
        CallableAdapter(
            meta=SourceMeta("tiktok", "TikTok", ("video",), "restricted", 95.0),
            _discover=discover_tiktok_items,
        ),
        CallableAdapter(
            meta=SourceMeta("youtube_shorts", "YouTube Shorts", ("video",), "restricted", 90.0),
            _discover=discover_youtube_shorts_urls,
        ),
        CallableAdapter(
            meta=SourceMeta("bilibili", "Bilibili", ("video",), "restricted", 85.0),
            _discover=discover_bilibili_items,
        ),
        CallableAdapter(
            meta=SourceMeta("instagram", "Instagram", ("video",), "restricted", 88.0),
            _discover=discover_instagram_items,
        ),
        CallableAdapter(
            meta=SourceMeta("pexels", "Pexels", ("video", "image"), "royalty_free", 100.0, True),
            _discover=lambda theme, limit: discover_pexels_urls(theme, limit, settings.pexels_api_key),
        ),
        CallableAdapter(
            meta=SourceMeta("pixabay", "Pixabay", ("video", "image"), "royalty_free", 95.0, True),
            _discover=lambda theme, limit: discover_pixabay_urls(theme, limit, settings.pixabay_api_key),
        ),
        CallableAdapter(
            meta=SourceMeta("mixkit", "Mixkit", ("video",), "royalty_free", 92.0),
            _discover=discover_mixkit_urls,
        ),
        CallableAdapter(
            meta=SourceMeta("coverr", "Coverr", ("video",), "royalty_free", 88.0),
            _discover=discover_coverr_urls,
        ),
        CallableAdapter(
            meta=SourceMeta("pinterest", "Pinterest", ("video", "image"), "unknown", 60.0),
            _discover=discover_pinterest_urls,
        ),
        CallableAdapter(
            meta=SourceMeta("unsplash", "Unsplash", ("image",), "royalty_free", 98.0, True),
            _discover=lambda theme, limit: discover_unsplash_urls(theme, limit, settings.unsplash_api_key),
        ),
        CallableAdapter(
            meta=SourceMeta("videvo", "Videvo", ("video",), "royalty_free", 85.0),
            _discover=discover_videvo_urls,
        ),
        CallableAdapter(
            meta=SourceMeta("reddit", "Reddit", ("video", "image"), "unknown", 70.0),
            _discover=discover_reddit_urls,
        ),
    ]

    for adapter in adapters:
        _register(adapter)


_build_default_registry()
