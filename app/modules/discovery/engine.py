from __future__ import annotations

import logging
import time
from pathlib import Path

import yt_dlp

from app.config import settings
from app.modules.discovery.base import base_ytdlp_opts
from app.modules.discovery.contracts import DiscoveryResult, SourceAttempt
from app.modules.discovery.pinterest import detect_media_type
from app.modules.discovery.query_expansion import expand_query
from app.modules.discovery.registry import get_adapter, list_adapters
from app.modules.discovery.reputation import (
    allocate_per_source,
    auto_select_sources,
    default_reputation_map,
    rank_sources,
)

logger = logging.getLogger(__name__)


def _normalize_media_filter(media_filter: str | None) -> str:
    value = (media_filter or "all").strip().lower()
    return value if value in {"all", "video", "image"} else "all"


def _resolve_sources(
    sources: list[str],
    reputations: dict[str, float],
    *,
    media_filter: str = "all",
) -> list[str]:
    cleaned = [part.strip() for part in sources if part.strip()]
    media_types = None if media_filter == "all" else (media_filter,)

    if not cleaned or cleaned == ["auto"]:
        return auto_select_sources(
            reputations,
            limit=settings.discovery_auto_source_count,
            media_types=media_types,
        )

    if "auto" in cleaned:
        cleaned = [source for source in cleaned if source != "auto"]
        auto_picked = auto_select_sources(
            reputations,
            limit=settings.discovery_auto_source_count,
            media_types=media_types,
        )
        for source in auto_picked:
            if source not in cleaned:
                cleaned.append(source)

    ranked = rank_sources(cleaned, reputations)
    if media_filter == "all":
        return ranked

    filtered: list[str] = []
    for name in ranked:
        adapter = get_adapter(name)
        if not adapter:
            continue
        if media_filter in adapter.meta.media_types:
            filtered.append(name)
    return filtered


def discover_urls_detailed(
    theme: str,
    limit: int,
    sources: list[str],
    *,
    expand: bool | None = None,
    languages: list[str] | None = None,
    reputations: dict[str, float] | None = None,
    queries: list[str] | None = None,
    media_filter: str = "all",
) -> DiscoveryResult:
    from app.modules.discovery.pinterest import discover_pinterest_urls

    media_filter = _normalize_media_filter(media_filter)
    reputations = reputations or default_reputation_map()
    should_expand = settings.enable_query_expansion if expand is None else expand
    if queries is None:
        queries = expand_query(theme, languages=languages) if should_expand else [theme.strip()]
    ranked_sources = _resolve_sources(sources, reputations, media_filter=media_filter)

    if not ranked_sources:
        return DiscoveryResult(expanded_queries=queries, ranked_sources=[])

    per_source = allocate_per_source(ranked_sources, limit, reputations)
    discovered: list[dict[str, str]] = []
    attempts: list[SourceAttempt] = []
    seen: set[str] = set()

    for query in queries:
        if len(discovered) >= limit:
            break
        for source in ranked_sources:
            if len(discovered) >= limit:
                break

            adapter = get_adapter(source)
            if not adapter:
                continue

            source_limit = per_source.get(source, 1)
            started = time.perf_counter()
            error: str | None = None
            raw_results: list = []

            try:
                if source == "pinterest" and media_filter in {"video", "image"}:
                    raw_results = discover_pinterest_urls(query, source_limit, media_kind=media_filter)
                else:
                    raw_results = adapter.discover(query, source_limit)
            except Exception as exc:
                error = str(exc)
                logger.warning("Adapter %s falhou: %s", source, exc)

            latency_ms = (time.perf_counter() - started) * 1000
            attempts.append(
                SourceAttempt(
                    source=source,
                    query=query,
                    success=bool(raw_results),
                    urls_found=len(raw_results),
                    latency_ms=round(latency_ms, 2),
                    error=error,
                )
            )

            for raw in raw_results:
                if isinstance(raw, dict):
                    url = raw.get("url") or ""
                    title = raw.get("title") or ""
                    description = raw.get("description") or ""
                else:
                    url = str(raw)
                    title = ""
                    description = ""
                if not url or url in seen:
                    continue
                seen.add(url)
                discovered.append(
                    {
                        "url": url,
                        "source": source,
                        "query": query,
                        "title": title,
                        "description": description,
                    }
                )
                if len(discovered) >= limit:
                    break

    return DiscoveryResult(
        items=discovered[:limit],
        expanded_queries=queries,
        source_attempts=attempts,
        ranked_sources=ranked_sources,
    )


def discover_urls(
    theme: str,
    limit: int,
    sources: list[str],
    *,
    expand: bool | None = None,
    languages: list[str] | None = None,
    media_filter: str = "all",
) -> list[dict[str, str]]:
    result = discover_urls_detailed(
        theme,
        limit,
        sources,
        expand=expand,
        languages=languages,
        media_filter=media_filter,
    )
    return result.items


def preview_discovery(
    theme: str,
    limit: int,
    sources: list[str],
    *,
    languages: list[str] | None = None,
    media_filter: str = "all",
) -> DiscoveryResult:
    return discover_urls_detailed(
        theme,
        limit,
        sources,
        languages=languages,
        media_filter=media_filter,
    )


def download_media(
    url: str,
    videos_dir,
    images_dir,
    *,
    download_subtitles: bool = True,
    download_audio: bool = True,
    save_thumbnail: bool = True,
    max_duration: float | None = None,
    max_filesize_mb: float = 80.0,
) -> dict | None:
    from app.modules.discovery.tiktok_nowm import download_tiktok_nowm, is_tiktok_url
    from app.services.ffmpeg_utils import find_ffmpeg

    videos_dir = Path(videos_dir) if not hasattr(videos_dir, "mkdir") else videos_dir
    images_dir = Path(images_dir) if not hasattr(images_dir, "mkdir") else images_dir
    audio_dir = videos_dir.parent / "audio"
    metadata_dir = videos_dir.parent / "metadata"
    thumbs_dir = videos_dir.parent / "thumbs"
    videos_dir.mkdir(parents=True, exist_ok=True)
    images_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)
    metadata_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    # TikTok: prioriza stream sem logo (estilo SnapTik)
    if is_tiktok_url(url):
        nowm = download_tiktok_nowm(
            url,
            videos_dir,
            images_dir,
            download_audio=download_audio,
            save_thumbnail=save_thumbnail,
        )
        if nowm:
            logger.info("TikTok sem watermark via TikWM: %s", url)
            return nowm
        logger.info("TikWM indisponível — fallback yt-dlp sem watermark para %s", url)

    output_template = str(videos_dir / "%(id)s.%(ext)s")
    ffmpeg = find_ffmpeg()
    is_bilibili = "bilibili.com" in url.lower()

    # Evita baixar filme enorme sem limite; Bilibili pode ir até ~500MB.
    if is_bilibili:
        format_selector = (
            "bestvideo[height<=1080][filesize<500M]+bestaudio/"
            "best[height<=1080][filesize<500M]/"
            "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best"
        )
    else:
        format_selector = (
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/"
            "best[ext=mp4]/best"
        )
    if is_tiktok_url(url):
        format_selector = (
            "best[format_note!~=(?i)watermark]/best[format_id!*=download_addr]/"
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/"
            "best[ext=mp4]/best"
        )

    max_bytes = int(max_filesize_mb * 1024 * 1024) if max_filesize_mb else None

    def _match_filter(info, *, incomplete=False):
        duration = info.get("duration")
        if max_duration and duration and float(duration) > float(max_duration):
            return f"duração {duration}s > limite {max_duration}s"
        size = info.get("filesize") or info.get("filesize_approx")
        if max_bytes and size and int(size) > max_bytes:
            return f"arquivo {int(size) // (1024 * 1024)}MB > limite {int(max_filesize_mb)}MB"
        return None

    opts: dict = {
        **base_ytdlp_opts(),
        "outtmpl": output_template,
        "format": format_selector,
        "merge_output_format": "mp4",
        "writethumbnail": save_thumbnail,
        "writeinfojson": True,
        "writesubtitles": download_subtitles and not is_tiktok_url(url),
        "writeautomaticsub": download_subtitles and not is_tiktok_url(url),
        "subtitleslangs": ["pt", "en", "es", "pt-BR"],
        "socket_timeout": 30,
        "retries": 2,
        "fragment_retries": 2,
        "match_filter": _match_filter,
    }
    if ffmpeg:
        opts["ffmpeg_location"] = str(Path(ffmpeg).parent)

    # Extrai faixa separada SEM apagar o vídeo (keepvideo=True).
    if download_audio:
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "m4a",
                "preferredquality": "192",
                "keepvideo": True,
            }
        ]

    video_exts = {".mp4", ".webm", ".mkv", ".mov", ".avi"}
    image_exts = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
    audio_exts = {".m4a", ".mp3", ".aac", ".wav", ".opus", ".ogg"}

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                return None

            media_id = info.get("id") or "media"

            # Se ficou vídeo e áudio separados (sem merge), tenta juntar com FFmpeg.
            video_parts = sorted(
                [
                    p
                    for p in videos_dir.glob(f"{media_id}.f*.*")
                    if p.suffix.lower() in video_exts and p.stat().st_size > 0
                ],
                key=lambda p: p.stat().st_size,
                reverse=True,
            )
            audio_parts = [
                p
                for p in videos_dir.glob(f"{media_id}.*")
                if p.suffix.lower() in audio_exts and p.stat().st_size > 0
            ]
            merged = videos_dir / f"{media_id}.mp4"
            if video_parts and audio_parts and ffmpeg and not merged.exists():
                from app.services.ffmpeg_utils import run_ffmpeg

                ok = run_ffmpeg(
                    [
                        "-i",
                        str(video_parts[0]),
                        "-i",
                        str(audio_parts[0]),
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-shortest",
                        "-movflags",
                        "+faststart",
                        str(merged),
                    ],
                    timeout=600,
                )
                if ok and merged.exists():
                    for part in video_parts:
                        part.unlink(missing_ok=True)

            candidates = [
                candidate
                for candidate in videos_dir.glob(f"{media_id}.*")
                if candidate.suffix.lower() in video_exts
                and candidate.stem == media_id
                and candidate.stat().st_size > 0
            ]
            if not candidates:
                candidates = [
                    candidate
                    for candidate in videos_dir.glob(f"{media_id}.*")
                    if candidate.suffix.lower() in video_exts and candidate.stat().st_size > 0
                ]
            if not candidates:
                # Imagens baixadas no diretório de vídeos
                candidates = [
                    candidate
                    for candidate in videos_dir.glob(f"{media_id}.*")
                    if candidate.suffix.lower() in image_exts and candidate.stat().st_size > 0
                ]

            if not candidates:
                logger.warning(
                    "Download sem arquivo de vídeo/imagem útil para %s (só áudio/lixo?)",
                    url,
                )
                for orphan in videos_dir.glob(f"{media_id}.*"):
                    if orphan.suffix.lower() in audio_exts:
                        target = audio_dir / orphan.name
                        orphan.replace(target)
                return None

            file_path = max(candidates, key=lambda p: p.stat().st_size)
            # Renomeia id.f401.mp4 -> id.mp4 quando for o único vídeo
            if file_path.stem != media_id and file_path.stem.startswith(f"{media_id}."):
                clean = videos_dir / f"{media_id}{file_path.suffix}"
                if not clean.exists():
                    file_path.replace(clean)
                    file_path = clean

            media_type = detect_media_type(info, file_path)
            if media_type == "audio":
                target = audio_dir / file_path.name
                if file_path != target:
                    file_path.replace(target)
                logger.warning("Ignorando download só-áudio: %s", url)
                return None

            if media_type == "image":
                target = images_dir / file_path.name
                if file_path != target:
                    file_path.replace(target)
                    file_path = target

            # Sidecars: áudio -> audio/, json -> metadata/, thumbs -> thumbs/
            audio_path = None
            for audio_file in list(videos_dir.glob(f"{media_id}.*")):
                if audio_file.suffix.lower() not in audio_exts:
                    continue
                target = audio_dir / f"{media_id}{audio_file.suffix.lower()}"
                if audio_file != target:
                    audio_file.replace(target)
                audio_path = target

            for thumb in list(videos_dir.glob(f"{media_id}.*")):
                if thumb.suffix.lower() not in image_exts:
                    continue
                if media_type == "image" and thumb == file_path:
                    continue
                target = thumbs_dir / thumb.name
                if thumb != target:
                    thumb.replace(target)

            metadata_path = videos_dir / f"{media_id}.info.json"
            if metadata_path.exists():
                target = metadata_dir / metadata_path.name
                if metadata_path != target:
                    metadata_path.replace(target)
                metadata_path = target
            else:
                metadata_path = metadata_dir / f"{media_id}.info.json"
                if not metadata_path.exists():
                    metadata_path = None

            thumb_candidates = [
                candidate
                for candidate in thumbs_dir.glob(f"{media_id}.*")
                if candidate.suffix.lower() in image_exts
            ]
            if not thumb_candidates and media_type == "image":
                thumb_candidates = [file_path]
            thumb_path = thumb_candidates[0] if thumb_candidates else None

            subtitle_candidates = list(videos_dir.glob(f"{media_id}.*.vtt")) + list(
                videos_dir.glob(f"{media_id}.*.srt")
            )
            subtitle_path = subtitle_candidates[0] if subtitle_candidates else None

            raw_metadata = None
            if metadata_path and metadata_path.exists():
                raw_metadata = metadata_path.read_text(encoding="utf-8")

            format_note = str((info.get("format_note") or "")).lower()
            format_id = str((info.get("format_id") or "")).lower()
            watermark_free = (
                is_tiktok_url(url)
                and "watermark" not in format_note
                and "download_addr" not in format_id
            )

            return {
                "info": info,
                "file_path": file_path,
                "thumb_path": thumb_path,
                "subtitle_path": subtitle_path if media_type == "video" else None,
                "audio_path": audio_path if media_type == "video" and download_audio else None,
                "metadata_path": metadata_path if metadata_path and metadata_path.exists() else None,
                "raw_metadata": raw_metadata,
                "media_type": media_type,
                "watermark_free": watermark_free,
                "download_method": "yt-dlp",
            }
    except Exception as exc:
        logger.warning("Falha ao baixar %s: %s", url, exc)
        return None


def download_video(
    url: str,
    output_dir,
    *,
    download_subtitles: bool = True,
    download_audio: bool = True,
    save_thumbnail: bool = True,
    max_duration: float | None = None,
    max_filesize_mb: float = 80.0,
) -> dict | None:
    images_dir = output_dir.parent / "images"
    return download_media(
        url,
        output_dir,
        images_dir,
        download_subtitles=download_subtitles,
        download_audio=download_audio,
        save_thumbnail=save_thumbnail,
        max_duration=max_duration,
        max_filesize_mb=max_filesize_mb,
    )


def parse_stats(info: dict, *, enabled: bool = True) -> dict:
    if not enabled:
        return {"likes": None, "views": None, "shares": None, "comments_count": None}
    return {
        "likes": info.get("like_count"),
        "views": info.get("view_count"),
        "shares": info.get("repost_count") or info.get("share_count"),
        "comments_count": info.get("comment_count"),
    }


def parse_tags(info: dict) -> str | None:
    tags = info.get("tags") or []
    hashtags = info.get("hashtags") or []
    combined = []
    for item in tags + hashtags:
        if isinstance(item, str):
            combined.append(item.lstrip("#"))
        elif isinstance(item, dict):
            name = item.get("name") or item.get("tag")
            if name:
                combined.append(str(name).lstrip("#"))

    if not combined:
        description = info.get("description") or ""
        combined = [word.lstrip("#") for word in description.split() if word.startswith("#")]

    return ",".join(dict.fromkeys(combined)) if combined else None


def list_available_sources() -> list[dict]:

    items = []
    for adapter in list_adapters():
        items.append(
            {
                "name": adapter.meta.name,
                "label": adapter.meta.label,
                "media_types": list(adapter.meta.media_types),
                "license_hint": adapter.meta.license_hint,
                "default_reputation": adapter.meta.default_reputation,
                "requires_api_key": adapter.meta.requires_api_key,
            }
        )
    return items
