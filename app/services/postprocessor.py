from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.services.cleaner import clean_media_file
from app.services.image_processor import get_image_metadata, normalize_image
from app.services.normalizer import get_normalized_metadata, normalize_video
from app.services.ocr import ocr_frames
from app.services.perceptual_hash import compute_perceptual_hash, compute_perceptual_hashes
from app.services.transcriber import transcribe_video

logger = logging.getLogger(__name__)


@dataclass
class PostProcessResult:
    normalized_path: str | None = None
    transcription: str | None = None
    ocr_text: str | None = None
    perceptual_hash: str | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    codec_video: str | None = None
    codec_audio: str | None = None
    duration: float | None = None
    error: str | None = None


def postprocess_video(
    *,
    theme: str,
    video_stem: str,
    raw_path: Path,
    subtitle_path: Path | None,
    thumb_path: Path | None,
    paths: dict[str, Path],
    remove_watermark: bool = True,
    strip_metadata: bool = True,
    strip_audio: bool = False,
) -> PostProcessResult:
    result = PostProcessResult()
    errors: list[str] = []

    normalized_dir = paths.get("normalized") or paths["base"] / "normalized"
    frames_dir = paths.get("frames") or paths["base"] / "frames"
    temp_dir = paths.get("temp") or paths["base"] / "temp"

    normalized_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    cleaned_path = temp_dir / f"{video_stem}_clean{raw_path.suffix}"
    working_path = clean_media_file(
        raw_path,
        cleaned_path,
        media_type="video",
        remove_watermark=remove_watermark,
        strip_metadata=strip_metadata,
    )

    normalized_path = normalized_dir / f"{video_stem}_norm.mp4"
    if normalize_video(working_path, normalized_path, strip_audio=strip_audio):
        result.normalized_path = str(normalized_path)
        meta = get_normalized_metadata(normalized_path)
        if meta:
            result.width = meta.get("width")
            result.height = meta.get("height")
            result.fps = meta.get("fps")
            result.codec_video = meta.get("codec_video")
            result.codec_audio = None if strip_audio else meta.get("codec_audio")
            result.duration = meta.get("duration")
    else:
        errors.append("normalizacao")

    source_for_analysis = normalized_path if normalized_path.exists() else working_path

    try:
        result.transcription = transcribe_video(
            subtitle_path=subtitle_path,
            video_path=source_for_analysis,
            temp_dir=temp_dir,
            use_whisper=settings.enable_whisper,
        )
    except Exception as exc:
        logger.warning("Transcricao falhou para %s: %s", video_stem, exc)
        errors.append("transcricao")

    try:
        from app.services.ocr import ocr_video

        result.ocr_text = ocr_video(source_for_analysis, frames_dir / video_stem)
    except Exception as exc:
        logger.warning("OCR falhou para %s: %s", video_stem, exc)
        errors.append("ocr")

    result.perceptual_hash = None
    # Prefere frames do vídeo (thumb sozinho falha em reuploads).
    hash_source = None
    if normalized_path.exists():
        hash_source = normalized_path
    elif Path(source_for_analysis).exists():
        hash_source = Path(source_for_analysis)
    elif thumb_path and Path(thumb_path).exists():
        hash_source = Path(thumb_path)

    if hash_source:
        hashes = compute_perceptual_hashes(hash_source, frames=3)
        if hashes:
            result.perceptual_hash = "|".join(hashes)

    if errors:
        result.error = ", ".join(errors)

    return result


def postprocess_image(
    *,
    image_stem: str,
    raw_path: Path,
    paths: dict[str, Path],
    remove_watermark: bool = True,
    strip_metadata: bool = True,
) -> PostProcessResult:
    result = PostProcessResult()
    errors: list[str] = []

    images_dir = paths.get("images") or paths["base"] / "images"
    normalized_dir = paths.get("normalized") or paths["base"] / "normalized"
    temp_dir = paths.get("temp") or paths["base"] / "temp"
    images_dir.mkdir(parents=True, exist_ok=True)
    normalized_dir.mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    cleaned_path = temp_dir / f"{image_stem}_clean.jpg"
    working_path = clean_media_file(
        raw_path,
        cleaned_path,
        media_type="image",
        remove_watermark=remove_watermark,
        strip_metadata=strip_metadata,
    )

    normalized_path = normalized_dir / f"{image_stem}_norm.jpg"
    if normalize_image(working_path, normalized_path):
        result.normalized_path = str(normalized_path)
        meta = get_image_metadata(normalized_path)
        if meta:
            result.width = meta.get("width")
            result.height = meta.get("height")
            result.codec_video = meta.get("codec_video")
    else:
        errors.append("normalizacao_imagem")

    try:
        result.ocr_text = ocr_frames([normalized_path if normalized_path.exists() else working_path])
    except Exception as exc:
        logger.warning("OCR imagem falhou: %s", exc)
        errors.append("ocr")

    result.perceptual_hash = compute_perceptual_hash(
        normalized_path if normalized_path.exists() else working_path
    )

    if errors:
        result.error = ", ".join(errors)

    return result
