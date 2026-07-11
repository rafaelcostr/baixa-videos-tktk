"""Catálogo: busca, deduplicação, clustering, fingerprint e similaridade."""

from app.modules.catalog.agent_api import (
    list_object_explorer,
    list_style_distribution,
    recommend_media,
)
from app.modules.catalog.fingerprint import VisualFingerprint, build_visual_fingerprint
from app.modules.catalog.semantic_cache import (
    clear_expired_cache,
    get_cache_stats,
    get_cached_search,
    set_cached_search,
)
from app.modules.catalog.similarity import (
    find_similar_videos,
    fingerprint_similarity,
    list_media_clusters,
    persist_fingerprint,
)
from app.services.clustering import find_duplicate_groups, run_clustering
from app.services.dedup import compute_file_hash, compute_url_hash, is_duplicate
from app.services.perceptual_dedup import is_perceptual_duplicate
from app.services.perceptual_hash import compute_perceptual_hash
from app.services.search import index_video_fts, search_videos
from app.services.semantic_search import semantic_search

__all__ = [
    "VisualFingerprint",
    "build_visual_fingerprint",
    "clear_expired_cache",
    "compute_file_hash",
    "compute_url_hash",
    "find_duplicate_groups",
    "find_similar_videos",
    "fingerprint_similarity",
    "get_cache_stats",
    "get_cached_search",
    "index_video_fts",
    "is_duplicate",
    "is_perceptual_duplicate",
    "compute_perceptual_hash",
    "list_media_clusters",
    "list_object_explorer",
    "list_style_distribution",
    "persist_fingerprint",
    "recommend_media",
    "run_clustering",
    "search_videos",
    "semantic_search",
    "set_cached_search",
]
