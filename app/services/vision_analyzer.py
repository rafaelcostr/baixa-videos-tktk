from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from app.config import settings
from app.services.ffmpeg_utils import run_ffmpeg
from app.services.vision_labels import LABEL_TO_CATEGORY, VISUAL_LABELS, YOLO_TO_OBJECT

logger = logging.getLogger(__name__)

_image_embedder = None
_image_embedder_failed = False
_yolo_model = None
_yolo_failed = False

IMAGE_MODEL = "sentence-transformers/clip-ViT-B-32"


@dataclass
class VisionResult:
    visual_objects: list[str] = field(default_factory=list)
    visual_labels: list[str] = field(default_factory=list)
    content_type: str | None = None
    emotion: str | None = None
    visual_embedding_json: str | None = None
    error: str | None = None


def _get_image_embedder():
    global _image_embedder, _image_embedder_failed
    if _image_embedder_failed:
        return None
    if _image_embedder is not None:
        return _image_embedder
    try:
        from fastembed import ImageEmbedding

        _image_embedder = ImageEmbedding(model_name=IMAGE_MODEL)
        return _image_embedder
    except Exception as exc:
        logger.warning("ImageEmbedding indisponivel: %s", exc)
        _image_embedder_failed = True
        return None


def _get_yolo():
    global _yolo_model, _yolo_failed
    if _yolo_failed or not settings.enable_yolo:
        return None
    if _yolo_model is not None:
        return _yolo_model
    try:
        from ultralytics import YOLO

        _yolo_model = YOLO("yolov8n.pt")
        return _yolo_model
    except Exception as exc:
        logger.info("YOLO indisponivel (opcional): %s", exc)
        _yolo_failed = True
        return None


def extract_key_frames(video_path: Path, frames_dir: Path, count: int = 6) -> list[Path]:
    frames_dir.mkdir(parents=True, exist_ok=True)
    for existing in frames_dir.glob("vision_*.jpg"):
        existing.unlink(missing_ok=True)

    pattern = str(frames_dir / "vision_%03d.jpg")
    ok = run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vf",
            f"select='not(mod(n\\,{max(1, 30 // count)}))',scale=512:-1",
            "-frames:v",
            str(count),
            pattern,
        ],
        timeout=120,
    )
    if not ok:
        return []
    return sorted(frames_dir.glob("vision_*.jpg"))[:count]


def _embed_image(path: Path) -> list[float] | None:
    embedder = _get_image_embedder()
    if not embedder:
        return None
    try:
        vectors = list(embedder.embed([str(path)]))
        return [float(v) for v in vectors[0]] if vectors else None
    except Exception as exc:
        logger.debug("Embed imagem falhou: %s", exc)
        return None


def _average_vectors(vectors: list[list[float]]) -> list[float] | None:
    if not vectors:
        return None
    size = len(vectors[0])
    avg = [0.0] * size
    for vector in vectors:
        if len(vector) != size:
            continue
        for i, value in enumerate(vector):
            avg[i] += value
    count = len(vectors)
    return [value / count for value in avg]


def _classify_with_labels(image_vector: list[float]) -> list[str]:
    from app.services.embeddings import cosine_similarity, embed_text

    scores: list[tuple[str, float]] = []
    for label in VISUAL_LABELS:
        text_vector = embed_text(label)
        if not text_vector:
            continue
        score = cosine_similarity(image_vector, text_vector)
        if score > 0.2:
            scores.append((label, score))

    scores.sort(key=lambda item: item[1], reverse=True)
    return [label for label, _ in scores[:5]]


def _detect_yolo_objects(frame_paths: list[Path]) -> list[str]:
    model = _get_yolo()
    if not model:
        return []

    found: set[str] = set()
    for frame_path in frame_paths[:4]:
        try:
            results = model(str(frame_path), verbose=False)
            for result in results:
                names = result.names or {}
                for box in result.boxes:
                    cls_id = int(box.cls[0])
                    name = names.get(cls_id, "").lower()
                    mapped = YOLO_TO_OBJECT.get(name)
                    if mapped:
                        found.add(mapped)
                    elif name:
                        found.add(name)
        except Exception as exc:
            logger.debug("YOLO frame falhou: %s", exc)

    return sorted(found)


def analyze_video_vision(
    video_path: Path,
    *,
    frames_dir: Path,
    thumb_path: Path | None = None,
) -> VisionResult:
    from app.services.embeddings import embedding_to_json

    result = VisionResult()
    errors: list[str] = []

    frame_paths = extract_key_frames(video_path, frames_dir)
    if thumb_path and thumb_path.exists():
        frame_paths = [thumb_path, *frame_paths[:5]]

    if not frame_paths:
        result.error = "frames"
        return result

    image_vectors: list[list[float]] = []
    for frame_path in frame_paths:
        vector = _embed_image(frame_path)
        if vector:
            image_vectors.append(vector)

    avg_vector = _average_vectors(image_vectors)
    if avg_vector:
        result.visual_embedding_json = embedding_to_json(avg_vector)
        result.visual_labels = _classify_with_labels(avg_vector)

        for label in result.visual_labels:
            content_type, emotion = LABEL_TO_CATEGORY.get(label, (None, None))
            if content_type and not result.content_type:
                result.content_type = content_type
            if emotion and not result.emotion:
                result.emotion = emotion
    else:
        errors.append("visual_embedding")

    yolo_objects = _detect_yolo_objects(frame_paths)
    result.visual_objects = yolo_objects

    for frame in frame_paths:
        if frame.name.startswith("vision_"):
            frame.unlink(missing_ok=True)

    if errors:
        result.error = ", ".join(errors)

    return result


def analyze_image_vision(image_path: Path) -> VisionResult:
    from app.services.embeddings import embedding_to_json

    result = VisionResult()
    errors: list[str] = []

    if not image_path.exists():
        result.error = "image_missing"
        return result

    image_vector = _embed_image(image_path)
    if image_vector:
        result.visual_embedding_json = embedding_to_json(image_vector)
        result.visual_labels = _classify_with_labels(image_vector)

        for label in result.visual_labels:
            content_type, emotion = LABEL_TO_CATEGORY.get(label, (None, None))
            if content_type and not result.content_type:
                result.content_type = content_type
            if emotion and not result.emotion:
                result.emotion = emotion
    else:
        errors.append("visual_embedding")

    yolo_objects = _detect_yolo_objects([image_path])
    result.visual_objects = yolo_objects

    if errors:
        result.error = ", ".join(errors)

    return result
