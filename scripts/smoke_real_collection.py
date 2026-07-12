"""Executa uma coleta real mínima: py scripts/smoke_real_collection.py."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.db import SessionLocal, init_db  # noqa: E402
from app.database.models import Collection, Video  # noqa: E402
from app.pipeline.contracts import StageResult  # noqa: E402
from app.utils import slugify  # noqa: E402
from app.workers.pipeline import CollectionPipeline, pipeline  # noqa: E402


class DirectUrlDiscovery:
    def __init__(self, url: str) -> None:
        self.url = url

    async def run(self, session, context, **kwargs):
        return StageResult.success(
            [{"url": self.url, "source": "smoke", "title": "Smoke test video"}]
        )


async def run(theme: str, source: str, url: str | None) -> int:
    await init_db()
    async with SessionLocal() as session:
        before = await session.scalar(select(func.count()).select_from(Video)) or 0
        collection = Collection(
            theme=theme,
            theme_slug=slugify(theme),
            quantity_requested=1,
            languages="pt,en",
            min_duration=1,
            max_duration=60,
            min_resolution_w=320,
            min_resolution_h=240,
            skip_duplicates=False,
            download_subtitles=False,
            download_music=False,
            save_thumbnail=True,
            save_comments=False,
            save_stats=True,
            remove_watermark=False,
            strip_metadata=False,
            strip_audio=False,
            media_filter="video",
            only_without_subtitles=False,
            skip_react_videos=False,
            require_theme_relevance=False,
            sources=source,
            status="pending",
        )
        session.add(collection)
        await session.commit()
        await session.refresh(collection)
        collection_id = collection.id

    print(f"smoke_collection_id={collection_id}")
    runner = CollectionPipeline(discovery_stage=DirectUrlDiscovery(url)) if url else pipeline
    await runner.run(collection_id)

    async with SessionLocal() as session:
        collection = await session.get(Collection, collection_id)
        after = await session.scalar(select(func.count()).select_from(Video)) or 0
        video = await session.scalar(
            select(Video).where(Video.collection_id == collection_id).order_by(Video.id.desc())
        )
        print(f"status={collection.status}")
        print(f"progress={collection.progress_current}/{collection.progress_total}")
        print(f"error={collection.error_message}")
        print(f"videos_before={before} videos_after={after}")
        if video:
            print(f"video_id={video.id}")
            print(f"file_path={video.file_path}")
            print(f"media_score={video.media_score}")
            print(f"license_type={video.license_type}")
            print(f"file_exists={bool(video.file_path and Path(video.file_path).is_file())}")

        success = bool(
            collection.status == "completed"
            and collection.progress_current >= 1
            and video
            and video.file_path
            and Path(video.file_path).is_file()
        )
        return 0 if success else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--theme", default="natureza paisagem")
    parser.add_argument("--source", default="youtube_shorts")
    parser.add_argument("--url", help="URL pública direta para testar o pipeline sem discovery")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.theme, args.source, args.url)))


if __name__ == "__main__":
    main()
