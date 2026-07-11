from __future__ import annotations

import re
from pathlib import Path

from app.services.ffmpeg_utils import find_ffmpeg, run_ffmpeg


def _clean_cue_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ")
    return " ".join(text.split())


def parse_subtitle_file(path: Path) -> str | None:
    if not path or not path.exists():
        return None

    content = path.read_text(encoding="utf-8", errors="ignore")
    suffix = path.suffix.lower()

    if suffix == ".vtt":
        lines = []
        for line in content.splitlines():
            if not line.strip():
                continue
            if line.startswith("WEBVTT"):
                continue
            if "-->" in line:
                continue
            if line.strip().isdigit():
                continue
            lines.append(_clean_cue_text(line))
        text = " ".join(lines).strip()
        return text or None

    if suffix == ".srt":
        blocks = re.split(r"\n\s*\n", content.strip())
        lines = []
        for block in blocks:
            parts = block.splitlines()
            if len(parts) < 2:
                continue
            for line in parts[1:]:
                if "-->" in line:
                    continue
                lines.append(_clean_cue_text(line))
        text = " ".join(lines).strip()
        return text or None

    return None


def extract_audio_for_transcription(video_path: Path, output_path: Path) -> bool:
    if not find_ffmpeg():
        return False

    output_path.parent.mkdir(parents=True, exist_ok=True)
    return run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            str(output_path),
        ],
        timeout=300,
    )


def transcribe_with_whisper(audio_path: Path) -> str | None:
    try:
        import whisper
    except ImportError:
        return None

    if not audio_path.exists():
        return None

    try:
        model = whisper.load_model("base")
        result = model.transcribe(str(audio_path), fp16=False)
        text = (result.get("text") or "").strip()
        return text or None
    except Exception:
        return None


def transcribe_video(
    *,
    subtitle_path: Path | None,
    video_path: Path,
    temp_dir: Path,
    use_whisper: bool = False,
) -> str | None:
    if subtitle_path:
        from_subtitle = parse_subtitle_file(subtitle_path)
        if from_subtitle:
            return from_subtitle

    wav_path = temp_dir / f"{video_path.stem}_transcribe.wav"
    if not extract_audio_for_transcription(video_path, wav_path):
        return None

    if not use_whisper:
        wav_path.unlink(missing_ok=True)
        return None

    text = transcribe_with_whisper(wav_path)
    wav_path.unlink(missing_ok=True)
    return text
