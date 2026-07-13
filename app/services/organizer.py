from pathlib import Path

from app.config import settings
from app.utils import slugify

# Nomes amigáveis das pastas por origem do download.
SOURCE_FOLDER_NAMES: dict[str, str] = {
    "tiktok": "tiktok",
    "youtube_shorts": "youtube",
    "youtube": "youtube",
    "bilibili": "bilibili",
    "instagram": "instagram",
    "pinterest": "pinterest",
    "pinterest_videos": "pinterest",
    "pinterest_images": "pinterest",
    "reddit": "reddit",
    "pexels": "pexels",
    "pixabay": "pixabay",
    "unsplash": "unsplash",
    "mixkit": "mixkit",
    "coverr": "coverr",
    "videvo": "videvo",
}

SUBDIRS = (
    "videos",
    "images",
    "normalized",
    "thumbs",
    "subtitles",
    "audio",
    "metadata",
    "scenes",
    "frames",
    "temp",
)


def source_folder_name(source: str | None) -> str:
    raw = (source or "other").strip().lower()
    if raw in SOURCE_FOLDER_NAMES:
        return SOURCE_FOLDER_NAMES[raw]
    return slugify(raw) or "other"


def get_theme_base(theme: str) -> Path:
    return settings.media_dir / slugify(theme)


def get_theme_paths(theme: str, source: str | None = None) -> dict[str, Path]:
    """
    Estrutura:
      media/{tema}/{fonte}/videos|images|normalized|...
    Ex.: media/gta-6/tiktok/videos/clip.mp4
         media/gta-6/youtube/normalized/clip_norm.mp4
    """
    theme_base = get_theme_base(theme)
    if source:
        base = theme_base / source_folder_name(source)
    else:
        base = theme_base

    paths: dict[str, Path] = {
        "theme_base": theme_base,
        "base": base,
    }
    for name in SUBDIRS:
        paths[name] = base / name
    return paths


def ensure_theme_dirs(theme: str, source: str | None = None) -> dict[str, Path]:
    paths = get_theme_paths(theme, source)
    paths["theme_base"].mkdir(parents=True, exist_ok=True)
    if source:
        for key, path in paths.items():
            if key == "theme_base":
                continue
            path.mkdir(parents=True, exist_ok=True)
    return paths
