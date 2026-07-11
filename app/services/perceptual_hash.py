from __future__ import annotations

import logging
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}


def _phash_image(path: Path) -> str | None:
    try:
        import imagehash
        from PIL import Image
    except ImportError:
        logger.info("imagehash/Pillow nao instalados - hash perceptual ignorado")
        return None

    try:
        with Image.open(path) as image:
            return str(imagehash.phash(image.convert("RGB")))
    except Exception as exc:
        logger.debug("Hash perceptual falhou: %s", exc)
        return None


def compute_perceptual_hash(path: Path | None) -> str | None:
    """Hash perceptual de imagem ou (fallback) primeiro frame útil de vídeo."""
    hashes = compute_perceptual_hashes(path)
    return hashes[0] if hashes else None


def compute_perceptual_hashes(path: Path | None, *, frames: int = 3) -> list[str]:
    """
    Retorna 1..N hashes.
    Para vídeo: amostras no início/meio/fim — pega reuploads com IDs diferentes.
    """
    if not path or not Path(path).exists():
        return []

    path = Path(path)
    if path.suffix.lower() in IMAGE_EXTS:
        value = _phash_image(path)
        return [value] if value else []

    from app.services.ffmpeg_utils import run_ffmpeg

    collected: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        pattern = str(Path(tmp) / "ph_%03d.jpg")
        ok = run_ffmpeg(
            [
                "-i",
                str(path),
                "-vf",
                "fps=1/2,scale=320:-1",
                "-frames:v",
                str(max(1, frames)),
                pattern,
            ],
            timeout=90,
        )
        if not ok:
            # tenta um único frame no segundo 1
            single = Path(tmp) / "ph_single.jpg"
            ok = run_ffmpeg(
                [
                    "-ss",
                    "1",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "3",
                    str(single),
                ],
                timeout=60,
            )
            if ok and single.exists():
                value = _phash_image(single)
                return [value] if value else []
            return []

        for frame in sorted(Path(tmp).glob("ph_*.jpg")):
            value = _phash_image(frame)
            if value and value not in collected:
                collected.append(value)

    return collected
