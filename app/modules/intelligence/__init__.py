"""Inteligência: análise IA, visão, cenas, embeddings, score, licença e grafo."""

from app.modules.intelligence.license import LicenseType, detect_license, is_commercial_safe
from app.modules.intelligence.media_score import MediaScoreBreakdown, compute_media_score
from app.modules.intelligence.quality_service import get_license_distribution, get_media_quality
from app.modules.intelligence.relationships import (
    get_video_graph,
    get_video_relationships,
    persist_graph_and_relationships,
)
from app.modules.intelligence.scene_graph import build_media_graph, build_scene_graph
from app.modules.intelligence.scoring import enrich_media_metadata
from app.services.ai_analyzer import analyze_content, build_corpus, detect_dominant_color
from app.services.embeddings import build_search_document, embed_text, embedding_to_json
from app.services.intelligence import (
    IntelligenceResult,
    run_intelligence_analysis,
    run_intelligence_analysis_image,
)
from app.services.intelligence_store import persist_intelligence
from app.services.reanalyze import reanalyze_video
from app.services.scene_splitter import split_video_into_scenes
from app.services.vision_analyzer import analyze_image_vision, analyze_video_vision

__all__ = [
    "IntelligenceResult",
    "LicenseType",
    "MediaScoreBreakdown",
    "analyze_content",
    "analyze_image_vision",
    "analyze_video_vision",
    "build_corpus",
    "build_media_graph",
    "build_scene_graph",
    "build_search_document",
    "compute_media_score",
    "detect_dominant_color",
    "detect_license",
    "embed_text",
    "embedding_to_json",
    "enrich_media_metadata",
    "get_license_distribution",
    "get_media_quality",
    "get_video_graph",
    "get_video_relationships",
    "is_commercial_safe",
    "persist_graph_and_relationships",
    "persist_intelligence",
    "reanalyze_video",
    "run_intelligence_analysis",
    "run_intelligence_analysis_image",
    "split_video_into_scenes",
]
