from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from app.core.text import merge_csv_field
from app.services.ai_analyzer import analyze_content, build_corpus, detect_dominant_color
from app.services.embeddings import build_search_document, embed_text, embedding_to_json
from app.services.scene_splitter import split_video_into_scenes
from app.services.vision_analyzer import analyze_image_vision, analyze_video_vision

logger = logging.getLogger(__name__)


_merge_objects = merge_csv_field


@dataclass
class SceneResult:
    scene_index: int
    start_time: float
    end_time: float
    duration: float
    file_path: str
    description: str | None = None
    tags: str | None = None
    objects: str | None = None
    content_type: str | None = None
    emotion: str | None = None
    embedding_json: str | None = None
    visual_objects: str | None = None
    visual_embedding_json: str | None = None


@dataclass
class IntelligenceResult:
    subtheme: str | None = None
    emotion: str | None = None
    pace: str | None = None
    content_type: str | None = None
    dominant_color: str | None = None
    objects: str | None = None
    ai_tags: str | None = None
    summary: str | None = None
    embedding_json: str | None = None
    visual_objects: str | None = None
    visual_labels: str | None = None
    visual_embedding_json: str | None = None
    scenes: list[SceneResult] = field(default_factory=list)
    plugin_extras: dict = field(default_factory=dict)
    error: str | None = None



def run_intelligence_analysis(
    *,
    theme: str,
    video_stem: str,
    video_path: Path,
    duration: float | None,
    title: str | None,
    description: str | None,
    tags: str | None,
    transcription: str | None,
    ocr_text: str | None,
    thumb_path: Path | None,
    paths: dict[str, Path],
) -> IntelligenceResult:
    result = IntelligenceResult()
    errors: list[str] = []

    scenes_dir = paths.get("scenes") or paths["base"] / "scenes"
    frames_dir = paths.get("frames") or paths["base"] / "frames"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    vision = analyze_video_vision(
        video_path,
        frames_dir=frames_dir / video_stem,
        thumb_path=thumb_path,
    )
    if vision.error:
        errors.append(vision.error)

    result.visual_objects = ",".join(vision.visual_objects) if vision.visual_objects else None
    result.visual_labels = ",".join(vision.visual_labels) if vision.visual_labels else None
    result.visual_embedding_json = vision.visual_embedding_json

    try:
        raw_scenes = split_video_into_scenes(
            video_path,
            scenes_dir,
            duration=duration,
            video_stem=video_stem,
        )
    except Exception as exc:
        logger.warning("Divisao em cenas falhou: %s", exc)
        raw_scenes = []
        errors.append("cenas")

    corpus = build_corpus(
        title=title,
        description=description,
        tags=tags,
        transcription=transcription,
        ocr_text=ocr_text,
        theme=theme,
    )

    analysis = analyze_content(
        corpus,
        scene_count=max(len(raw_scenes), 1),
        duration=duration,
    )

    result.subtheme = analysis.subtheme
    result.emotion = vision.emotion or analysis.emotion
    result.pace = analysis.pace
    result.content_type = vision.content_type or analysis.content_type
    result.objects = _merge_objects(
        ",".join(analysis.objects) if analysis.objects else None,
        result.visual_objects,
    )
    result.ai_tags = ",".join(analysis.ai_tags) if analysis.ai_tags else None
    if vision.visual_labels:
        visual_tags = [label.split()[0] for label in vision.visual_labels[:5]]
        result.ai_tags = _merge_objects(result.ai_tags, ",".join(visual_tags))
    result.summary = analysis.summary

    if thumb_path:
        result.dominant_color = detect_dominant_color(thumb_path)

    video_document = build_search_document(
        title=title,
        description=description,
        theme=theme,
        tags=tags,
        transcription=transcription,
        ocr_text=ocr_text,
        content_type=result.content_type,
        emotion=result.emotion,
        ai_tags=result.ai_tags,
        objects=result.objects,
        summary=result.summary,
    )
    result.embedding_json = embedding_to_json(embed_text(video_document))

    for scene in raw_scenes:
        scene_corpus = f"{corpus} cena {scene['scene_index']} {scene['start_time']}-{scene['end_time']}"
        scene_analysis = analyze_content(scene_corpus, scene_count=1, duration=scene["duration"])

        scene_tags = ",".join(scene_analysis.ai_tags) if scene_analysis.ai_tags else None
        scene_objects = _merge_objects(
            ",".join(scene_analysis.objects) if scene_analysis.objects else None,
            result.visual_objects,
        )
        scene_description = scene_analysis.summary

        scene_document = build_search_document(
            title=title,
            description=description or scene_description,
            theme=theme,
            tags=scene_tags,
            transcription=transcription,
            ocr_text=ocr_text,
            content_type=scene_analysis.content_type or result.content_type,
            emotion=scene_analysis.emotion or result.emotion,
            ai_tags=scene_tags,
            objects=scene_objects,
            summary=scene_description,
        )

        result.scenes.append(
            SceneResult(
                scene_index=scene["scene_index"],
                start_time=scene["start_time"],
                end_time=scene["end_time"],
                duration=scene["duration"],
                file_path=scene["file_path"],
                description=scene_description,
                tags=scene_tags,
                objects=scene_objects,
                content_type=scene_analysis.content_type or result.content_type,
                emotion=scene_analysis.emotion or result.emotion,
                embedding_json=embedding_to_json(embed_text(scene_document)),
                visual_objects=result.visual_objects,
                visual_embedding_json=result.visual_embedding_json,
            )
        )

    if errors:
        result.error = ", ".join(errors)

    return result


def run_intelligence_analysis_image(
    *,
    theme: str,
    image_path: Path,
    title: str | None,
    description: str | None,
    tags: str | None,
    ocr_text: str | None,
    thumb_path: Path | None,
) -> IntelligenceResult:
    result = IntelligenceResult()
    errors: list[str] = []

    source_path = thumb_path if thumb_path and thumb_path.exists() else image_path
    vision = analyze_image_vision(source_path)
    if vision.error:
        errors.append(vision.error)

    result.visual_objects = ",".join(vision.visual_objects) if vision.visual_objects else None
    result.visual_labels = ",".join(vision.visual_labels) if vision.visual_labels else None
    result.visual_embedding_json = vision.visual_embedding_json

    corpus = build_corpus(
        title=title,
        description=description,
        tags=tags,
        transcription=None,
        ocr_text=ocr_text,
        theme=theme,
    )

    analysis = analyze_content(corpus, scene_count=1, duration=None)

    result.subtheme = analysis.subtheme
    result.emotion = vision.emotion or analysis.emotion
    result.pace = analysis.pace
    result.content_type = vision.content_type or analysis.content_type or "image"
    result.objects = _merge_objects(
        ",".join(analysis.objects) if analysis.objects else None,
        result.visual_objects,
    )
    result.ai_tags = ",".join(analysis.ai_tags) if analysis.ai_tags else None
    if vision.visual_labels:
        visual_tags = [label.split()[0] for label in vision.visual_labels[:5]]
        result.ai_tags = _merge_objects(result.ai_tags, ",".join(visual_tags))
    result.summary = analysis.summary

    if source_path:
        result.dominant_color = detect_dominant_color(source_path)

    video_document = build_search_document(
        title=title,
        description=description,
        theme=theme,
        tags=tags,
        transcription=None,
        ocr_text=ocr_text,
        content_type=result.content_type,
        emotion=result.emotion,
        ai_tags=result.ai_tags,
        objects=result.objects,
        summary=result.summary,
    )
    result.embedding_json = embedding_to_json(embed_text(video_document))

    if errors:
        result.error = ", ".join(errors)

    return result
