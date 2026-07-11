from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

TIKTOK_HOST_RE = re.compile(
    r"(^|\.)((tiktok\.com)|(vm\.tiktok\.com)|(vt\.tiktok\.com)|(www\.tiktok\.com))$",
    re.I,
)

_last_tikwm_call = 0.0


def is_tiktok_url(url: str) -> bool:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return False
    if host.startswith("www."):
        host = host[4:]
    return bool(
        host.endswith("tiktok.com")
        or host in {"vm.tiktok.com", "vt.tiktok.com", "m.tiktok.com"}
    )


def _respect_rate_limit() -> None:
    global _last_tikwm_call
    gap = max(0.0, settings.tiktok_nowm_min_interval_seconds)
    if gap <= 0:
        return
    elapsed = time.monotonic() - _last_tikwm_call
    if elapsed < gap:
        time.sleep(gap - elapsed)
    _last_tikwm_call = time.monotonic()


def fetch_tikwm_payload(url: str) -> dict | None:
    """Resolve mídia TikTok sem watermark via API estilo SnapTik (TikWM)."""
    api = (settings.tiktok_nowm_api_url or "https://www.tikwm.com/api/").rstrip("/") + "/"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
        "Referer": "https://www.tikwm.com/",
    }
    params = {"url": url, "hd": "1" if settings.tiktok_nowm_hd else "0"}

    _respect_rate_limit()
    try:
        with httpx.Client(timeout=60.0, follow_redirects=True, headers=headers) as client:
            response = client.get(api, params=params)
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        logger.warning("TikWM falhou para %s: %s", url, exc)
        return None

    if not isinstance(payload, dict):
        return None

    code = payload.get("code")
    try:
        ok = int(code) == 0
    except (TypeError, ValueError):
        ok = False
    if not ok:
        logger.warning(
            "TikWM sem sucesso para %s: %s",
            url,
            payload.get("msg") or payload,
        )
        return None

    data = payload.get("data")
    return data if isinstance(data, dict) else None


def _download_file(file_url: str, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.tiktok.com/",
    }
    try:
        with httpx.Client(timeout=120.0, follow_redirects=True, headers=headers) as client:
            with client.stream("GET", file_url) as response:
                response.raise_for_status()
                with dest.open("wb") as handle:
                    for chunk in response.iter_bytes(chunk_size=1024 * 256):
                        if chunk:
                            handle.write(chunk)
        return dest.exists() and dest.stat().st_size > 0
    except Exception as exc:
        logger.warning("Download direto falhou (%s): %s", dest.name, exc)
        dest.unlink(missing_ok=True)
        return False


def _build_info(url: str, data: dict) -> dict:
    author = data.get("author") or {}
    stats = data.get("stats") or data.get("statistics") or {}
    return {
        "id": str(data.get("id") or data.get("video_id") or "tiktok"),
        "title": data.get("title") or data.get("desc") or "TikTok",
        "description": data.get("title") or data.get("desc"),
        "uploader": author.get("unique_id") or author.get("nickname"),
        "channel": author.get("nickname") or author.get("unique_id"),
        "webpage_url": url,
        "duration": data.get("duration"),
        "width": data.get("width"),
        "height": data.get("height"),
        "like_count": stats.get("digg_count")
        or stats.get("diggCount")
        or data.get("digg_count"),
        "view_count": stats.get("play_count")
        or stats.get("playCount")
        or data.get("play_count"),
        "comment_count": stats.get("comment_count")
        or stats.get("commentCount")
        or data.get("comment_count"),
        "repost_count": stats.get("share_count")
        or stats.get("shareCount")
        or data.get("share_count"),
        "share_count": stats.get("share_count")
        or stats.get("shareCount")
        or data.get("share_count"),
        "thumbnail": data.get("cover") or data.get("origin_cover"),
        "ext": "mp4",
        "extractor": "tikwm",
        "watermark_free": True,
    }


def download_tiktok_nowm(
    url: str,
    videos_dir: Path,
    images_dir: Path,
    *,
    download_audio: bool = True,
    save_thumbnail: bool = True,
) -> dict | None:
    """Baixa TikTok sem logo (stream play/hdplay), no estilo SnapTik."""
    if not settings.tiktok_prefer_nowm:
        return None

    data = fetch_tikwm_payload(url)
    if not data:
        return None

    media_id = str(data.get("id") or data.get("video_id") or int(time.time()))
    info = _build_info(url, data)
    images = data.get("images") or []

    # Slideshow / fotos
    if images and not (data.get("hdplay") or data.get("play")):
        images_dir.mkdir(parents=True, exist_ok=True)
        first = images[0]
        image_url = first if isinstance(first, str) else (first.get("url") if isinstance(first, dict) else None)
        if not image_url:
            return None
        file_path = images_dir / f"{media_id}.jpg"
        if not _download_file(image_url, file_path):
            return None
        thumb_path = file_path if save_thumbnail else None
        metadata_path = videos_dir / f"{media_id}.info.json"
        videos_dir.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "info": info,
            "file_path": file_path,
            "thumb_path": thumb_path,
            "subtitle_path": None,
            "audio_path": None,
            "metadata_path": metadata_path,
            "raw_metadata": metadata_path.read_text(encoding="utf-8"),
            "media_type": "image",
            "watermark_free": True,
            "download_method": "tikwm",
        }

    play_url = data.get("hdplay") or data.get("play")
    if not play_url:
        logger.warning("TikWM sem URL play para %s", url)
        return None

    videos_dir.mkdir(parents=True, exist_ok=True)
    file_path = videos_dir / f"{media_id}.mp4"
    if not _download_file(str(play_url), file_path):
        return None

    thumb_path = None
    cover = data.get("cover") or data.get("origin_cover")
    if save_thumbnail and cover:
        thumb_path = videos_dir / f"{media_id}.jpg"
        if not _download_file(str(cover), thumb_path):
            thumb_path = None

    audio_path = None
    music = data.get("music")
    if download_audio and music:
        audio_path = videos_dir / f"{media_id}.m4a"
        if not _download_file(str(music), audio_path):
            audio_path = None

    metadata_path = videos_dir / f"{media_id}.info.json"
    metadata_path.write_text(json.dumps({**info, "tikwm": data}, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "info": info,
        "file_path": file_path,
        "thumb_path": thumb_path,
        "subtitle_path": None,
        "audio_path": audio_path,
        "metadata_path": metadata_path,
        "raw_metadata": metadata_path.read_text(encoding="utf-8"),
        "media_type": "video",
        "watermark_free": True,
        "download_method": "tikwm",
    }
