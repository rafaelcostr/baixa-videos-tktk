from __future__ import annotations

import re
import subprocess
from pathlib import Path

from app.config import settings
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


def _probe_has_audio(path: Path) -> bool:
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_type",
                "-of",
                "csv=p=0",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return "audio" in (proc.stdout or "").lower()
    except Exception:
        return False


def _volume_stats(path: Path) -> dict:
    """Usa ffmpeg volumedetect — sem librosa."""
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-i",
                str(path),
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        text = (proc.stderr or "") + (proc.stdout or "")
        mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", text)
        max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", text)
        mean_db = float(mean_m.group(1)) if mean_m else None
        max_db = float(max_m.group(1)) if max_m else None
        return {"mean_volume_db": mean_db, "max_volume_db": max_db}
    except Exception:
        return {"mean_volume_db": None, "max_volume_db": None}


def _energy_label(mean_db: float | None) -> str:
    if mean_db is None:
        return "desconhecido"
    if mean_db < -40:
        return "silencioso"
    if mean_db < -25:
        return "baixo"
    if mean_db < -15:
        return "medio"
    return "alto"


class MusicIntelligencePlugin:
    meta = PluginMeta(
        name="music_intelligence",
        label="Inteligência Musical",
        description="Detecta áudio e energia sonora via ffmpeg (librosa opcional no futuro).",
        priority="P2",
        requires_deps=("ffmpeg",),
    )

    def enabled(self) -> bool:
        return settings.enable_music_intelligence

    def analyze(self, ctx: PluginContext) -> PluginResult:
        source = ctx.audio_path if ctx.audio_path and ctx.audio_path.exists() else ctx.media_path
        if ctx.media_type == "image" or not source or not source.exists():
            return PluginResult(
                name=self.meta.name,
                data={"has_audio": False, "energy": "nenhum"},
                tags=["sem_audio"],
            )

        has_audio = _probe_has_audio(source)
        if not has_audio:
            return PluginResult(
                name=self.meta.name,
                data={"has_audio": False, "energy": "nenhum", "source": str(source)},
                tags=["sem_audio"],
            )

        stats = _volume_stats(source)
        energy = _energy_label(stats.get("mean_volume_db"))
        # BPM real exige librosa; marca como estimado/nulo
        return PluginResult(
            name=self.meta.name,
            data={
                "has_audio": True,
                "energy": energy,
                "bpm": None,
                "bpm_method": "pending_librosa",
                "source": str(source),
                **stats,
            },
            tags=["com_audio", f"audio_{energy}"],
        )
