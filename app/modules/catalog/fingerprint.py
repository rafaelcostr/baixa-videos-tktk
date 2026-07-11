from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.services.embeddings import embedding_from_json
from app.services.perceptual_hash import compute_perceptual_hash

logger = logging.getLogger(__name__)

COLOR_BINS = 8


@dataclass
class VisualFingerprint:
    perceptual_hash: str | None = None
    clip_embedding: list[float] | None = None
    color_histogram: list[float] = field(default_factory=list)
    dominant_colors: list[str] = field(default_factory=list)
    object_histogram: dict[str, int] = field(default_factory=dict)
    motion_score: float = 0.0
    frame_signature: str | None = None

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, payload: str | None) -> VisualFingerprint | None:
        if not payload:
            return None
        try:
            data = json.loads(payload)
            return cls(
                perceptual_hash=data.get("perceptual_hash"),
                clip_embedding=data.get("clip_embedding"),
                color_histogram=data.get("color_histogram") or [],
                dominant_colors=data.get("dominant_colors") or [],
                object_histogram=data.get("object_histogram") or {},
                motion_score=float(data.get("motion_score") or 0.0),
                frame_signature=data.get("frame_signature"),
            )
        except (TypeError, ValueError, json.JSONDecodeError):
            return None


def _color_histogram(image_path: Path) -> list[float]:
    try:
        from PIL import Image
    except ImportError:
        return []

    if not image_path.exists():
        return []

    try:
        image = Image.open(image_path).convert("RGB").resize((64, 64))
        pixels = list(image.getdata())
        bins = [0] * (COLOR_BINS * 3)
        step = 256 / COLOR_BINS
        for r, g, b in pixels:
            bins[int(r / step)] += 1
            bins[COLOR_BINS + int(g / step)] += 1
            bins[COLOR_BINS * 2 + int(b / step)] += 1
        total = float(sum(bins)) or 1.0
        return [value / total for value in bins]
    except Exception as exc:
        logger.debug("Histograma de cores falhou: %s", exc)
        return []


def _dominant_colors(image_path: Path, top_n: int = 3) -> list[str]:
    try:
        from PIL import Image
    except ImportError:
        return []

    if not image_path.exists():
        return []

    palette = {
        "vermelho": (220, 60, 60),
        "laranja": (230, 140, 40),
        "amarelo": (230, 220, 60),
        "verde": (60, 180, 80),
        "azul": (60, 120, 220),
        "roxo": (140, 80, 200),
        "rosa": (220, 100, 160),
        "ciano": (40, 180, 200),
        "preto": (30, 30, 30),
        "branco": (230, 230, 230),
        "cinza": (140, 140, 140),
        "marrom": (140, 90, 50),
    }

    try:
        image = Image.open(image_path).convert("RGB").resize((48, 48))
        pixels = list(image.getdata())
        scores: dict[str, int] = {name: 0 for name in palette}

        for pixel in pixels:
            best = min(
                palette,
                key=lambda name: sum((pixel[i] - palette[name][i]) ** 2 for i in range(3)),
            )
            scores[best] += 1

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return [name for name, count in ranked[:top_n] if count > 0]
    except Exception as exc:
        logger.debug("Cores dominantes falharam: %s", exc)
        return []


def _object_histogram(objects_csv: str | None, visual_objects: str | None) -> dict[str, int]:
    counts: dict[str, int] = {}
    for part in (objects_csv, visual_objects):
        if not part:
            continue
        for item in part.split(","):
            name = item.strip().lower()
            if not name:
                continue
            counts[name] = counts.get(name, 0) + 1
    return counts


def _motion_score(video_path: Path | None, media_type: str) -> float:
    if media_type == "image" or not video_path or not video_path.exists():
        return 0.0

    try:
        import tempfile

        from app.services.ffmpeg_utils import run_ffmpeg

        with tempfile.TemporaryDirectory() as tmp:
            pattern = str(Path(tmp) / "m_%03d.jpg")
            ok = run_ffmpeg(
                [
                    "-i",
                    str(video_path),
                    "-vf",
                    "fps=2,scale=160:-1",
                    "-frames:v",
                    "6",
                    pattern,
                ],
                timeout=60,
            )
            if not ok:
                return 0.3

            frames = sorted(Path(tmp).glob("m_*.jpg"))
            if len(frames) < 2:
                return 0.1

            import math

            from PIL import Image

            diffs: list[float] = []
            prev = list(Image.open(frames[0]).convert("L").resize((80, 80)).getdata())
            for frame in frames[1:]:
                current = list(Image.open(frame).convert("L").resize((80, 80)).getdata())
                if len(current) != len(prev):
                    continue
                mse = sum((a - b) ** 2 for a, b in zip(prev, current)) / len(prev)
                diffs.append(math.sqrt(mse) / 255.0)
                prev = current

            if not diffs:
                return 0.2
            return round(min(1.0, sum(diffs) / len(diffs) * 4.0), 4)
    except Exception as exc:
        logger.debug("Motion score falhou: %s", exc)
        return 0.25


def build_visual_fingerprint(
    *,
    thumb_path: Path | None,
    media_path: Path | None,
    media_type: str,
    perceptual_hash: str | None = None,
    visual_embedding_json: str | None = None,
    objects: str | None = None,
    visual_objects: str | None = None,
) -> VisualFingerprint:
    image_ref = thumb_path if thumb_path and thumb_path.exists() else media_path
    phash = perceptual_hash or compute_perceptual_hash(image_ref)
    clip = embedding_from_json(visual_embedding_json)

    fingerprint = VisualFingerprint(
        perceptual_hash=phash,
        clip_embedding=clip,
        color_histogram=_color_histogram(image_ref) if image_ref else [],
        dominant_colors=_dominant_colors(image_ref) if image_ref else [],
        object_histogram=_object_histogram(objects, visual_objects),
        motion_score=_motion_score(media_path if media_type == "video" else None, media_type),
        frame_signature=phash,
    )
    return fingerprint
