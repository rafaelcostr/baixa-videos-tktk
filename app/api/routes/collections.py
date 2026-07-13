from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    INSTAGRAM_PROFILE_ALL_QUANTITY,
    CollectionCreate,
    CollectionResponse,
    InstagramProfileCreate,
)
from app.core.auth import require_api_key
from app.core.security import validate_theme
from app.database.db import get_db
from app.database.models import Collection
from app.modules.discovery.instagram import parse_instagram_username
from app.utils import slugify
from app.workers.cancel import clear_cancel, request_cancel
from app.workers.job_queue import job_queue
from app.workers.pipeline import pipeline

router = APIRouter(prefix="/api/collections", tags=["collections"])


@router.post("", response_model=CollectionResponse)
async def create_collection(
    payload: CollectionCreate,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    try:
        theme = validate_theme(payload.theme)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    collection = Collection(
        theme=theme,
        theme_slug=slugify(theme),
        quantity_requested=payload.quantity,
        languages=",".join(payload.languages),
        min_duration=payload.min_duration,
        max_duration=payload.max_duration,
        min_resolution_w=payload.min_resolution_w,
        min_resolution_h=payload.min_resolution_h,
        skip_duplicates=payload.skip_duplicates,
        download_subtitles=payload.download_subtitles,
        download_music=payload.download_music,
        save_thumbnail=payload.save_thumbnail,
        save_comments=payload.save_comments,
        save_stats=payload.save_stats,
        remove_watermark=payload.remove_watermark,
        strip_metadata=payload.strip_metadata,
        strip_audio=payload.strip_audio,
        media_filter=payload.media_filter,
        only_without_subtitles=payload.only_without_subtitles,
        skip_react_videos=payload.skip_react_videos,
        require_theme_relevance=payload.require_theme_relevance,
        sources=",".join(payload.sources),
        instagram_profile_url=payload.instagram_profile_url,
        instagram_download_avatar=payload.instagram_download_avatar,
        instagram_download_reels=payload.instagram_download_reels,
        instagram_download_posts=payload.instagram_download_posts,
        status="pending",
    )
    session.add(collection)
    await session.commit()
    await session.refresh(collection)

    # SQLite pode reutilizar o ID após DELETE — limpa flag de "Parar" antiga.
    clear_cancel(collection.id)

    async def job():
        await pipeline.run(collection.id)

    await job_queue.enqueue_task(
        "collection",
        {"collection_id": collection.id},
        job,
        label=f"collection-{collection.id}",
    )
    return collection


@router.post("/instagram-profile", response_model=CollectionResponse)
async def create_instagram_profile_collection(
    payload: InstagramProfileCreate,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    username = parse_instagram_username(payload.profile_url)
    if not username:
        raise HTTPException(status_code=400, detail="Link/usuário de perfil Instagram inválido")
    if not (payload.download_avatar or payload.download_reels or payload.download_posts):
        raise HTTPException(
            status_code=400,
            detail="Marque ao menos: foto do perfil, Reels ou Posts",
        )

    theme = f"@{username}"
    quantity = (
        INSTAGRAM_PROFILE_ALL_QUANTITY
        if int(payload.quantity or 0) <= 0
        else int(payload.quantity)
    )
    collection = Collection(
        theme=theme,
        theme_slug=slugify(f"instagram-{username}"),
        quantity_requested=quantity,
        languages="pt",
        min_duration=None,
        max_duration=payload.max_duration,
        min_resolution_w=payload.min_resolution_w or 0,
        min_resolution_h=payload.min_resolution_h or 0,
        skip_duplicates=payload.skip_duplicates,
        download_subtitles=False,
        download_music=False,
        save_thumbnail=payload.save_thumbnail,
        save_comments=payload.save_comments,
        save_stats=payload.save_stats,
        remove_watermark=payload.remove_watermark,
        strip_metadata=payload.strip_metadata,
        strip_audio=False,
        media_filter="all",
        only_without_subtitles=False,
        skip_react_videos=False,
        require_theme_relevance=False,
        sources="instagram",
        instagram_profile_url=f"https://www.instagram.com/{username}/",
        instagram_download_avatar=payload.download_avatar,
        instagram_download_reels=payload.download_reels,
        instagram_download_posts=payload.download_posts,
        status="pending",
    )
    session.add(collection)
    await session.commit()
    await session.refresh(collection)
    clear_cancel(collection.id)

    async def job():
        await pipeline.run(collection.id)

    await job_queue.enqueue_task(
        "collection",
        {"collection_id": collection.id},
        job,
        label=f"instagram-profile-{collection.id}",
    )
    return collection


@router.get("", response_model=list[CollectionResponse])
async def list_collections(session: AsyncSession = Depends(get_db)):
    result = await session.execute(
        select(Collection).order_by(Collection.created_at.desc()).limit(100)
    )
    return list(result.scalars().all())


@router.get("/{collection_id}", response_model=CollectionResponse)
async def get_collection(collection_id: int, session: AsyncSession = Depends(get_db)):
    collection = await session.get(Collection, collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Coleta não encontrada")
    return collection


@router.post("/{collection_id}/stop", response_model=CollectionResponse)
async def stop_collection(
    collection_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    collection = await session.get(Collection, collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Coleta não encontrada")

    if collection.status in {"completed", "failed", "cancelled"}:
        return collection

    request_cancel(collection_id)
    collection.status = "cancelled"
    collection.error_message = "Coleta parada pelo usuário"
    from datetime import datetime, timezone

    collection.completed_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(collection)
    return collection


@router.post("/{collection_id}/restart", response_model=CollectionResponse)
async def restart_collection(
    collection_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    from app.workers.cancel import clear_cancel

    collection = await session.get(Collection, collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Coleta não encontrada")

    if collection.status in {"pending", "searching", "processing"}:
        raise HTTPException(
            status_code=400,
            detail="Coleta ainda em andamento. Pare antes de reiniciar.",
        )

    clear_cancel(collection_id)
    collection.status = "pending"
    collection.progress_current = 0
    collection.progress_total = collection.quantity_requested
    collection.error_message = None
    collection.completed_at = None
    await session.commit()
    await session.refresh(collection)

    async def job():
        await pipeline.run(collection.id)

    await job_queue.enqueue_task(
        "collection",
        {"collection_id": collection.id},
        job,
        label=f"collection-{collection.id}-restart",
    )
    return collection


@router.delete("/{collection_id}")
async def delete_collection(
    collection_id: int,
    session: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
):
    collection = await session.get(Collection, collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Coleta não encontrada")

    if collection.status in {"pending", "searching", "processing"}:
        request_cancel(collection_id)

    await session.delete(collection)
    await session.commit()
    # Sempre limpa: senão a próxima coleta pode reutilizar o ID e nascer cancelada.
    clear_cancel(collection_id)
    return {"ok": True, "id": collection_id}
