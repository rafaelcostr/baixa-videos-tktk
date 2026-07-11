from __future__ import annotations

import logging
from pathlib import Path

from app.services.ffmpeg_utils import run_ffmpeg

logger = logging.getLogger(__name__)

OCR_FRAME_COUNT = 5


def extract_frames(video_path: Path, frames_dir: Path, count: int = OCR_FRAME_COUNT) -> list[Path]:
    frames_dir.mkdir(parents=True, exist_ok=True)
    for existing in frames_dir.glob("frame_*.jpg"):
        existing.unlink(missing_ok=True)

    pattern = str(frames_dir / "frame_%03d.jpg")
    ok = run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vf",
            f"fps={max(count, 1)}",
            "-frames:v",
            str(count),
            pattern,
        ],
        timeout=120,
    )
    if not ok:
        return []

    return sorted(frames_dir.glob("frame_*.jpg"))


def ocr_frames(frame_paths: list[Path]) -> str | None:
    if not frame_paths:
        return None

    try:
        import pytesseract
        from PIL import Image

        from app.services.tesseract_utils import configure_tesseract
    except ImportError:
        logger.info("pytesseract/Pillow nao instalados - OCR ignorado")
        return None

    if not configure_tesseract():
        return None

    texts: list[str] = []
    for frame_path in frame_paths:
        try:
            image = Image.open(frame_path)
            text = pytesseract.image_to_string(image, lang="por+eng").strip()
            if text:
                texts.append(text)
        except Exception as exc:
            logger.debug("OCR falhou em %s: %s", frame_path.name, exc)

    combined = " ".join(dict.fromkeys(" ".join(texts).split()))
    return combined or None


def ocr_video(video_path: Path, frames_dir: Path) -> str | None:
    frames = extract_frames(video_path, frames_dir)
    text = ocr_frames(frames)

    for frame in frames:
        frame.unlink(missing_ok=True)

    return text
