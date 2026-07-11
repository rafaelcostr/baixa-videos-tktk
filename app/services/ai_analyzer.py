from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.services.ai_knowledge import AUTO_TAG_KEYWORDS, CONTENT_TYPES, EMOTIONS, OBJECTS


@dataclass
class AnalysisResult:
    subtheme: str | None = None
    emotion: str | None = None
    pace: str | None = None
    content_type: str | None = None
    dominant_color: str | None = None
    objects: list[str] = field(default_factory=list)
    ai_tags: list[str] = field(default_factory=list)
    summary: str | None = None


def _match_categories(text: str, mapping: dict[str, list[str]]) -> list[tuple[str, int]]:
    lowered = text.lower()
    scores: list[tuple[str, int]] = []
    for category, keywords in mapping.items():
        score = sum(1 for keyword in keywords if keyword in lowered)
        if score:
            scores.append((category, score))
    scores.sort(key=lambda item: item[1], reverse=True)
    return scores


def build_corpus(
    *,
    title: str | None,
    description: str | None,
    tags: str | None,
    transcription: str | None,
    ocr_text: str | None,
    theme: str | None,
) -> str:
    parts = [title, description, tags, transcription, ocr_text, theme]
    return " ".join(part for part in parts if part).strip()


def analyze_content(corpus: str, *, scene_count: int = 1, duration: float | None = None) -> AnalysisResult:
    result = AnalysisResult()

    if not corpus:
        return result

    content_scores = _match_categories(corpus, CONTENT_TYPES)
    emotion_scores = _match_categories(corpus, EMOTIONS)
    object_scores = _match_categories(corpus, OBJECTS)

    if content_scores:
        result.content_type = content_scores[0][0]
        if len(content_scores) > 1:
            result.subtheme = content_scores[1][0]

    if emotion_scores:
        result.emotion = emotion_scores[0][0]

    result.objects = [name for name, _ in object_scores[:8]]

    tag_scores = _match_categories(corpus, AUTO_TAG_KEYWORDS)
    result.ai_tags = [name for name, _ in tag_scores[:12]]

    hashtag_tags = re.findall(r"#(\w+)", corpus.lower())
    for tag in hashtag_tags[:8]:
        if tag not in result.ai_tags:
            result.ai_tags.append(tag)

    if duration and duration > 0:
        cuts_per_min = (scene_count / duration) * 60
        if cuts_per_min >= 8:
            result.pace = "rapido"
        elif cuts_per_min >= 4:
            result.pace = "medio"
        else:
            result.pace = "lento"
    else:
        result.pace = "medio"

    summary_parts = []
    if result.content_type:
        summary_parts.append(result.content_type)
    if result.emotion:
        summary_parts.append(result.emotion)
    if result.objects:
        summary_parts.append(", ".join(result.objects[:4]))
    result.summary = " · ".join(summary_parts) if summary_parts else corpus[:180]

    return result


def detect_dominant_color(frame_path: Path) -> str | None:
    try:
        from PIL import Image
    except ImportError:
        return None

    if not frame_path.exists():
        return None

    try:
        image = Image.open(frame_path).convert("RGB").resize((64, 64))
        pixels = list(image.getdata())
        avg = (
            sum(color[0] for color in pixels) / len(pixels),
            sum(color[1] for color in pixels) / len(pixels),
            sum(color[2] for color in pixels) / len(pixels),
        )

        colors = {
            "vermelho": (220, 60, 60),
            "laranja": (230, 140, 40),
            "amarelo": (230, 220, 60),
            "verde": (60, 180, 80),
            "azul": (60, 120, 220),
            "roxo": (140, 80, 200),
            "preto": (30, 30, 30),
            "branco": (230, 230, 230),
        }

        def distance(a: tuple[float, float, float], b: tuple[int, int, int]) -> float:
            return sum((a[i] - b[i]) ** 2 for i in range(3))

        return min(colors, key=lambda name: distance(avg, colors[name]))
    except Exception:
        return None
