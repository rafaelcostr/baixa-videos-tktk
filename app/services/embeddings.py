from __future__ import annotations

import json
import logging
import math

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CLIP_MODEL = "sentence-transformers/clip-ViT-B-32"
_embedder = None
_embedder_failed = False
_clip_text_embedder = None
_clip_text_failed = False


def _get_embedder():
    global _embedder, _embedder_failed
    if _embedder_failed:
        return None
    if _embedder is not None:
        return _embedder

    try:
        from fastembed import TextEmbedding

        _embedder = TextEmbedding(model_name=EMBEDDING_MODEL)
        return _embedder
    except Exception as exc:
        logger.warning("FastEmbed indisponivel: %s", exc)
        _embedder_failed = True
        return None


def embed_text(text: str) -> list[float] | None:
    if not text or not text.strip():
        return None

    embedder = _get_embedder()
    if not embedder:
        return None

    try:
        vectors = list(embedder.embed([text.strip()]))
        if not vectors:
            return None
        return [float(value) for value in vectors[0]]
    except Exception as exc:
        logger.warning("Falha ao gerar embedding: %s", exc)
        return None


def embed_clip_text(text: str) -> list[float] | None:
    global _clip_text_embedder, _clip_text_failed
    if _clip_text_failed:
        return None
    if _clip_text_embedder is None:
        try:
            from fastembed import TextEmbedding

            _clip_text_embedder = TextEmbedding(model_name=CLIP_MODEL)
        except Exception as exc:
            logger.warning("CLIP TextEmbedding indisponivel: %s", exc)
            _clip_text_failed = True
            return None

    try:
        vectors = list(_clip_text_embedder.embed([text.strip()]))
        return [float(value) for value in vectors[0]] if vectors else None
    except Exception as exc:
        logger.warning("Falha ao gerar CLIP text embedding: %s", exc)
        return None


def hybrid_score(
    text_vector: list[float] | None,
    visual_vector: list[float] | None,
    query_text_vector: list[float] | None,
    query_clip_vector: list[float] | None,
    *,
    visual_weight: float = 0.45,
) -> float:
    text_score = cosine_similarity(query_text_vector, text_vector) if text_vector and query_text_vector else 0.0
    visual_score = cosine_similarity(query_clip_vector, visual_vector) if visual_vector and query_clip_vector else 0.0

    if text_score and visual_score:
        return (1 - visual_weight) * text_score + visual_weight * visual_score
    return text_score or visual_score


def embedding_to_json(vector: list[float] | None) -> str | None:
    if not vector:
        return None
    return json.dumps(vector)


def embedding_from_json(payload: str | None) -> list[float] | None:
    if not payload:
        return None
    try:
        return [float(value) for value in json.loads(payload)]
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0

    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def build_search_document(
    *,
    title: str | None,
    description: str | None,
    theme: str | None,
    tags: str | None,
    transcription: str | None,
    ocr_text: str | None,
    content_type: str | None = None,
    emotion: str | None = None,
    ai_tags: str | None = None,
    objects: str | None = None,
    summary: str | None = None,
) -> str:
    parts = [
        title,
        description,
        theme,
        tags,
        transcription,
        ocr_text,
        content_type,
        emotion,
        ai_tags,
        objects,
        summary,
    ]
    return " ".join(part for part in parts if part).strip()
