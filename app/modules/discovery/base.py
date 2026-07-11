from __future__ import annotations


def base_ytdlp_opts() -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
        "noplaylist": True,
    }
