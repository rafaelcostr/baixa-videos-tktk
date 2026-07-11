from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

_FFMPEG_CACHE: str | None | bool = False
_FFPROBE_CACHE: str | None | bool = False


def _candidate_bins(name: str) -> list[Path]:
    home = Path.home()
    local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    return [
        local / "Microsoft" / "WinGet" / "Links" / name,
        Path(r"C:\ffmpeg\bin") / name,
        Path(r"C:\Program Files\ffmpeg\bin") / name,
        Path(r"C:\Program Files\Gyan\FFmpeg\bin") / name,
        home / "scoop" / "shims" / name,
        home / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / name,
    ]


def _resolve_binary(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found

    # PATH do processo pode estar desatualizado após instalar via winget.
    for key in ("Path", "PATH"):
        machine = os.environ.get(key, "")
        break
    else:
        machine = ""

    try:
        import winreg

        parts: list[str] = []
        for root, sub in (
            (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
            (winreg.HKEY_CURRENT_USER, r"Environment"),
        ):
            try:
                with winreg.OpenKey(root, sub) as key:
                    value, _ = winreg.QueryValueEx(key, "Path")
                    if value:
                        parts.append(str(value))
            except OSError:
                continue
        search_path = os.pathsep.join([*parts, machine, os.environ.get("PATH", "")])
        found = shutil.which(name, path=search_path)
        if found:
            return found
    except Exception:
        pass

    for candidate in _candidate_bins(f"{name}.exe" if os.name == "nt" else name):
        if candidate.exists():
            return str(candidate)

    return None


def find_ffmpeg() -> str | None:
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is False:
        _FFMPEG_CACHE = _resolve_binary("ffmpeg")
        if _FFMPEG_CACHE:
            logger.info("FFmpeg encontrado: %s", _FFMPEG_CACHE)
        else:
            logger.warning("FFmpeg nao encontrado no PATH")
    return _FFMPEG_CACHE or None


def find_ffprobe() -> str | None:
    global _FFPROBE_CACHE
    if _FFPROBE_CACHE is False:
        _FFPROBE_CACHE = _resolve_binary("ffprobe")
        if not _FFPROBE_CACHE:
            ffmpeg = find_ffmpeg()
            if ffmpeg:
                sibling = Path(ffmpeg).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
                if sibling.exists():
                    _FFPROBE_CACHE = str(sibling)
    return _FFPROBE_CACHE or None


def run_ffmpeg(args: list[str], *, timeout: int = 600) -> bool:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False

    command = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode != 0:
            logger.warning("FFmpeg falhou: %s", result.stderr.strip())
            return False
        return True
    except subprocess.TimeoutExpired:
        logger.warning("FFmpeg excedeu timeout")
        return False
    except OSError as exc:
        logger.warning("Erro ao executar FFmpeg: %s", exc)
        return False


def probe_video(path: Path) -> dict | None:
    ffprobe = find_ffprobe()
    if not ffprobe or not path.exists():
        return None

    command = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,r_frame_rate,codec_name",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode != 0:
            return None

        import json

        data = json.loads(result.stdout)
        stream = (data.get("streams") or [{}])[0]
        fmt = data.get("format") or {}

        fps = None
        rate = stream.get("r_frame_rate")
        if rate and "/" in rate:
            num, den = rate.split("/", 1)
            if float(den):
                fps = float(num) / float(den)

        return {
            "width": stream.get("width"),
            "height": stream.get("height"),
            "fps": fps,
            "codec_video": stream.get("codec_name"),
            "duration": float(fmt.get("duration") or 0) or None,
        }
    except (OSError, ValueError, json.JSONDecodeError):
        return None
