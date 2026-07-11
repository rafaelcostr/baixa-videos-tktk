from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.services.ffmpeg_utils import find_ffmpeg, run_ffmpeg

logger = logging.getLogger(__name__)

SCENE_THRESHOLD = 0.35
MIN_SCENE_DURATION = 2.0
MAX_SCENES = 12


@dataclass
class SceneSegment:
    index: int
    start: float
    end: float
    duration: float


def detect_scene_timestamps(video_path: Path, duration: float | None) -> list[float]:
    ffmpeg = find_ffmpeg()
    if not ffmpeg or not video_path.exists():
        return _fallback_timestamps(duration)

    command = [
        ffmpeg,
        "-i",
        str(video_path),
        "-filter:v",
        f"select='gt(scene,{SCENE_THRESHOLD})',showinfo",
        "-f",
        "null",
        "-",
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        output = result.stderr
        timestamps = []
        for match in re.finditer(r"pts_time:([0-9.]+)", output):
            timestamps.append(float(match.group(1)))

        unique = sorted(set(timestamps))
        if unique:
            return unique[:MAX_SCENES]
    except Exception as exc:
        logger.debug("Deteccao de cenas falhou: %s", exc)

    return _fallback_timestamps(duration)


def _fallback_timestamps(duration: float | None, interval: float = 5.0) -> list[float]:
    if not duration or duration <= interval:
        return [0.0]

    timestamps = [0.0]
    current = interval
    while current < duration and len(timestamps) < MAX_SCENES:
        timestamps.append(current)
        current += interval
    return timestamps


def build_scene_segments(timestamps: list[float], duration: float | None) -> list[SceneSegment]:
    if not duration or duration <= 0:
        duration = (timestamps[-1] + 5.0) if timestamps else 5.0

    boundaries = sorted(set([0.0, *timestamps, duration]))
    segments: list[SceneSegment] = []

    for index in range(len(boundaries) - 1):
        start = boundaries[index]
        end = boundaries[index + 1]
        seg_duration = end - start
        if seg_duration < MIN_SCENE_DURATION:
            continue
        segments.append(
            SceneSegment(index=len(segments), start=start, end=end, duration=seg_duration)
        )

    if not segments:
        segments.append(SceneSegment(index=0, start=0.0, end=duration, duration=duration))

    return segments[:MAX_SCENES]


def export_scene_clip(
    video_path: Path,
    segment: SceneSegment,
    output_path: Path,
) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return run_ffmpeg(
        [
            "-ss",
            str(segment.start),
            "-i",
            str(video_path),
            "-t",
            str(segment.duration),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(output_path),
        ],
        timeout=300,
    )


def split_video_into_scenes(
    video_path: Path,
    scenes_dir: Path,
    *,
    duration: float | None,
    video_stem: str,
) -> list[dict]:
    timestamps = detect_scene_timestamps(video_path, duration)
    segments = build_scene_segments(timestamps, duration)
    scenes: list[dict] = []

    for segment in segments:
        output_path = scenes_dir / f"{video_stem}_scene_{segment.index:02d}.mp4"
        if not export_scene_clip(video_path, segment, output_path):
            continue

        scenes.append(
            {
                "scene_index": segment.index,
                "start_time": segment.start,
                "end_time": segment.end,
                "duration": segment.duration,
                "file_path": str(output_path),
            }
        )

    return scenes
