from __future__ import annotations

import logging
from pathlib import Path

from app.config import settings
from app.services.ffmpeg_utils import run_ffmpeg

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

# Regioes comuns de logo/marca d'agua em videos verticais (proporcao da referencia 1080x1920).
WATERMARK_REGIONS_REF = [
    (760, 1780, 300, 120),
    (390, 1780, 300, 120),
    (20, 20, 260, 90),
    (800, 20, 260, 90),
]


def _scale_regions(width: int, height: int) -> list[tuple[int, int, int, int]]:
    ref_w, ref_h = 1080, 1920
    scale_x = width / ref_w
    scale_y = height / ref_h
    regions: list[tuple[int, int, int, int]] = []
    for x, y, w, h in WATERMARK_REGIONS_REF:
        sx = max(1, int(x * scale_x))
        sy = max(1, int(y * scale_y))
        sw = max(1, min(int(w * scale_x), width - sx))
        sh = max(1, min(int(h * scale_y), height - sy))
        regions.append((sx, sy, sw, sh))
    return regions


def strip_video_metadata(input_path: Path, output_path: Path) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return run_ffmpeg(
        [
            "-i",
            str(input_path),
            "-map_metadata",
            "-1",
            "-fflags",
            "+bitexact",
            "-flags:v",
            "+bitexact",
            "-flags:a",
            "+bitexact",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            str(output_path),
        ],
        timeout=300,
    )


def remove_watermark_video(input_path: Path, output_path: Path) -> bool:
    from app.services.ffmpeg_utils import probe_video

    meta = probe_video(input_path)
    if not meta:
        return False

    width = int(meta.get("width") or 1080)
    height = int(meta.get("height") or 1920)
    regions = _scale_regions(width, height)

    filters = []
    for index, (x, y, w, h) in enumerate(regions):
        filters.append(f"delogo=x={x}:y={y}:w={w}:h={h}:show=0")
    vf = ",".join(filters)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    return run_ffmpeg(
        [
            "-i",
            str(input_path),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "copy",
            str(output_path),
        ],
        timeout=600,
    )


def strip_image_metadata(input_path: Path, output_path: Path) -> bool:
    try:
        from PIL import Image
    except ImportError:
        return False

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(input_path) as image:
            cleaned = image.convert("RGB")
            cleaned.save(output_path, format="JPEG", quality=92)
        return True
    except Exception as exc:
        logger.warning("Falha ao limpar metadados da imagem %s: %s", input_path.name, exc)
        return False


def remove_watermark_image(input_path: Path, output_path: Path) -> bool:
    try:
        from PIL import Image, ImageFilter
    except ImportError:
        return False

    try:
        with Image.open(input_path) as image:
            rgb = image.convert("RGB")
            width, height = rgb.size
            regions = _scale_regions(width, height)
            for x, y, w, h in regions:
                box = (x, y, min(x + w, width), min(y + h, height))
                crop = rgb.crop(box)
                blurred = crop.filter(ImageFilter.GaussianBlur(radius=8))
                rgb.paste(blurred, box)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            rgb.save(output_path, format="JPEG", quality=92)
        return True
    except Exception as exc:
        logger.warning("Falha ao remover marca da imagem %s: %s", input_path.name, exc)
        return False


def clean_media_file(
    input_path: Path,
    output_path: Path,
    *,
    media_type: str,
    remove_watermark: bool = True,
    strip_metadata: bool = True,
) -> Path:
    if not strip_metadata and not remove_watermark:
        return input_path

    current = input_path
    temp_files: list[Path] = []

    try:
        if strip_metadata:
            temp = output_path.with_suffix(output_path.suffix + ".clean.tmp")
            temp_files.append(temp)
            if media_type == "image":
                if strip_image_metadata(current, temp):
                    current = temp
            else:
                if strip_video_metadata(current, temp):
                    current = temp

        if remove_watermark and settings.enable_watermark_removal:
            temp = output_path.with_suffix(output_path.suffix + ".wm.tmp")
            temp_files.append(temp)
            if media_type == "image":
                if remove_watermark_image(current, temp):
                    current = temp
            else:
                if remove_watermark_video(current, temp):
                    current = temp

        if current != input_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if current != output_path:
                current.replace(output_path)
            return output_path

        return input_path
    finally:
        for temp in temp_files:
            if temp.exists() and temp != output_path:
                temp.unlink(missing_ok=True)
