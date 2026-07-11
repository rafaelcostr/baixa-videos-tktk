from __future__ import annotations

import logging
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def info_has_soft_subtitles(info: dict | None) -> bool:
    """True se a plataforma expõe legendas/captions nativas (arquivo)."""
    if not info:
        return False

    for key in ("subtitles", "automatic_captions", "requested_subtitles"):
        value = info.get(key)
        if isinstance(value, dict) and any(value.values()):
            return True
        if isinstance(value, list) and value:
            return True

    if info.get("subtitle") or info.get("subtitles_url"):
        return True

    for key in ("subtitle_infos", "subtitle_list", "captions"):
        value = info.get(key)
        if value:
            return True

    return False


def likely_burned_in_subtitles(video_path: Path, *, frames: int = 3) -> bool:
    """OCR em faixas inferior e central — captions TikTok/Shorts e overlays."""
    if not video_path or not video_path.exists():
        return False

    try:
        import pytesseract
        from PIL import Image

        from app.services.ffmpeg_utils import run_ffmpeg
        from app.services.tesseract_utils import configure_tesseract

        if not configure_tesseract():
            return False

        with tempfile.TemporaryDirectory() as tmp:
            pattern = str(Path(tmp) / "cap_%03d.jpg")
            ok = run_ffmpeg(
                [
                    "-i",
                    str(video_path),
                    "-vf",
                    "fps=1,scale=480:-1",
                    "-frames:v",
                    str(max(2, frames)),
                    pattern,
                ],
                timeout=60,
            )
            if not ok:
                return False

            hits = 0
            for frame in sorted(Path(tmp).glob("cap_*.jpg")):
                image = Image.open(frame).convert("L")
                width, height = image.size
                bands = [
                    image.crop((0, int(height * 0.62), width, height)),  # inferior
                    image.crop((0, int(height * 0.35), width, int(height * 0.62))),  # meio
                ]
                for band in bands:
                    text = (pytesseract.image_to_string(band, lang="eng+por") or "").strip()
                    words = [w for w in text.replace("\n", " ").split() if len(w) > 1]
                    if len(words) >= 3:
                        hits += 1
                        break
            return hits >= 1
    except Exception as exc:
        logger.debug("Detecção de legenda queimada falhou: %s", exc)
        return False


def should_skip_for_no_subtitles(
    *,
    info: dict | None,
    file_path: Path | None,
    media_type: str,
    check_burned_in: bool = True,
) -> bool:
    """True = descartar (tem legenda). Só aplica a vídeos."""
    if media_type != "video":
        return False
    if info_has_soft_subtitles(info):
        return True
    if check_burned_in and file_path is not None:
        return likely_burned_in_subtitles(file_path)
    return False
