from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.concurrency import run_cpu_bound
from app.core.event_bus import emit_event
from app.core.events import MediaEvent
from app.database.db import SessionLocal
from app.database.models import Collection, Video, VideoComment, VideoScene
from app.modules.catalog import (
    compute_file_hash,
    compute_url_hash,
    is_duplicate,
    is_perceptual_duplicate,
)
from app.modules.catalog.similarity import persist_fingerprint
from app.modules.discovery import download_video, parse_stats, parse_tags
from app.modules.intelligence import (
    persist_intelligence,
    run_intelligence_analysis,
    run_intelligence_analysis_image,
)
from app.modules.intelligence.relationships import persist_graph_and_relationships
from app.modules.intelligence.scoring import enrich_media_metadata
from app.modules.plugins.enrich import enrich_intelligence_with_plugins
from app.modules.processing import postprocess_image, postprocess_video
from app.pipeline.context import PipelineContext
from app.pipeline.errors import CollectionCancelled
from app.pipeline.stages import DiscoveryStage
from app.services.perceptual_dedup import canonical_content_key, hashes_are_similar
from app.services.perceptual_hash import compute_perceptual_hashes
from app.services.storage_policy import get_storage_usage
from app.storage import get_storage
from app.workers.cancel import clear_cancel, is_cancel_requested

logger = logging.getLogger(__name__)


class CollectionPipeline:
    def __init__(self, *, discovery_stage: DiscoveryStage | None = None) -> None:
        self.discovery_stage = discovery_stage or DiscoveryStage()

    async def run(self, collection_id: int) -> None:
        async with SessionLocal() as session:
            collection = await session.get(Collection, collection_id)
            if not collection:
                clear_cancel(collection_id)
                return

            # Coleta nova/reiniciada: limpa flag de Parar de um ID reutilizado no SQLite.
            if collection.status == "pending":
                clear_cancel(collection_id)

            if collection.status == "cancelled" or is_cancel_requested(collection_id):
                collection.status = "cancelled"
                collection.error_message = "Coleta parada pelo usuário"
                collection.completed_at = datetime.now(timezone.utc)
                await session.commit()
                clear_cancel(collection_id)
                return

            try:
                await self._execute(session, collection)
            except CollectionCancelled:
                collection.status = "cancelled"
                collection.error_message = "Coleta parada pelo usuário"
                collection.completed_at = datetime.now(timezone.utc)
                await session.commit()
            except Exception as exc:
                logger.exception("Erro na coleta %s", collection_id)
                collection.status = "failed"
                collection.error_message = str(exc)
                await session.commit()
            finally:
                clear_cancel(collection_id)

    async def _ensure_not_cancelled(self, session: AsyncSession, collection: Collection) -> None:
        if is_cancel_requested(collection.id):
            raise CollectionCancelled()
        # Só lê o status no banco — refresh() apagava progress_total/current ainda não commitados.
        db_status = await session.scalar(
            select(Collection.status).where(Collection.id == collection.id)
        )
        if db_status == "cancelled":
            collection.status = "cancelled"
            raise CollectionCancelled()

    async def _set_status(self, session: AsyncSession, collection: Collection, status: str) -> None:
        await self._ensure_not_cancelled(session, collection)
        collection.status = status
        await session.commit()

    async def _execute(self, session: AsyncSession, collection: Collection) -> None:
        usage = await asyncio.to_thread(get_storage_usage)
        if not usage.ready:
            raise RuntimeError("Armazenamento indisponível: limite atingido ou espaço livre insuficiente")

        profile_url = (getattr(collection, "instagram_profile_url", None) or "").strip()
        if profile_url:
            await self._execute_instagram_profile(session, collection)
            return

        await self._set_status(session, collection, "searching")

        context = PipelineContext.from_collection(collection)
        target = context.target

        collection.progress_total = target
        collection.progress_current = 0
        await session.commit()

        # Garante só a pasta do tema; subpastas por fonte são criadas no download.
        get_storage().ensure_theme_dirs(collection.theme)
        downloaded = 0
        skipped = 0
        max_rounds = 8
        # Busca candidatos a mais: muitos serão filtrados (resolução, legenda, etc.)
        # Cap menor evita travar em fontes lentas (Bilibili).
        fetch_limit = min(60, max(target * 4, target + 10))

        await self._set_status(session, collection, "processing")
        collection.error_message = "Buscando candidatos..."
        await session.commit()

        for round_idx in range(max_rounds):
            if downloaded >= target:
                break

            await self._ensure_not_cancelled(session, collection)
            need = target - downloaded
            round_limit = min(60, max(fetch_limit, need * 6))
            collection.error_message = f"Buscando (rodada {round_idx + 1})..."
            await session.commit()

            try:
                stage_result = await self.discovery_stage.run(
                    session,
                    context,
                    limit=round_limit,
                    require_theme_relevance=bool(
                        getattr(collection, "require_theme_relevance", True)
                    ),
                )
            except Exception as exc:
                logger.exception("Discovery falhou na coleta %s: %s", collection.id, exc)
                collection.error_message = f"Falha na busca: {exc}"
                await session.commit()
                break

            if not stage_result.ok:
                collection.error_message = stage_result.reason
                await session.commit()
                break
            candidates = stage_result.value or []

            if not candidates:
                logger.info(
                    "Coleta %s: sem novos candidatos na rodada %s (salvos %s/%s)",
                    collection.id,
                    round_idx + 1,
                    downloaded,
                    target,
                )
                break

            logger.info(
                "Coleta %s: rodada %s com %s candidatos novos (faltam %s)",
                collection.id,
                round_idx + 1,
                len(candidates),
                need,
            )
            collection.error_message = f"Baixando... {downloaded}/{target}"
            await session.commit()

            for index, item in enumerate(candidates, start=1):
                if downloaded >= target:
                    break
                await self._ensure_not_cancelled(session, collection)
                title_hint = (item.get("title") or item.get("url") or "")[:70]
                collection.error_message = (
                    f"Baixando {downloaded + 1}/{target} · tentativa {index}/{len(candidates)} · {title_hint}"
                )
                await session.commit()

                source_name = item.get("source") or "other"
                paths = get_storage().ensure_theme_dirs(collection.theme, source_name)
                saved = await self._try_save_item(
                    session,
                    collection,
                    item=item,
                    paths=paths,
                    media_filter=context.media_filter,
                    seen_content_keys=context.seen_content_keys,
                    seen_phashes=context.seen_phashes,
                )
                if saved:
                    downloaded += 1
                    collection.progress_current = downloaded
                    collection.error_message = f"Salvos {downloaded}/{target} · continuando..."
                    await session.commit()
                else:
                    skipped += 1
                    collection.error_message = (
                        f"Salvos {downloaded}/{target} · ignorados {skipped} · tentando próximo..."
                    )
                    await session.commit()

        collection.status = "completed"
        collection.completed_at = datetime.now(timezone.utc)
        if downloaded == 0:
            collection.error_message = (
                f"Não encontrou mídia que atendesse aos filtros. Tentativas filtradas: {skipped}."
            )
        elif downloaded < target:
            collection.error_message = (
                f"Encontrou apenas {downloaded} de {target} solicitados. "
                f"Filtrados/ignorados: {skipped}."
            )
        else:
            collection.error_message = None

        await emit_event(
            session,
            MediaEvent.COLLECTION_COMPLETED,
            entity_type="collection",
            entity_id=collection.id,
            payload={
                "collection_id": collection.id,
                "theme": collection.theme,
                "downloaded": downloaded,
                "skipped": skipped,
                "total": collection.progress_total,
            },
        )
        await session.commit()

    async def _execute_instagram_profile(
        self, session: AsyncSession, collection: Collection
    ) -> None:
        """Coleta dedicada: avatar + reels + posts de um perfil Instagram."""
        from app.modules.discovery.instagram import (
            discover_instagram_profile_items,
            download_instagram_avatar,
            parse_instagram_username,
        )

        profile_url = str(collection.instagram_profile_url or "")
        username = parse_instagram_username(profile_url)
        if not username:
            raise RuntimeError("Perfil Instagram inválido")

        await self._set_status(session, collection, "processing")
        target = max(1, int(collection.quantity_requested or 1))
        collection.progress_total = target
        collection.progress_current = 0
        collection.error_message = f"Instagram @{username}: preparando..."
        await session.commit()

        paths = get_storage().ensure_theme_dirs(collection.theme, "instagram")
        downloaded = 0
        skipped = 0
        seen_content_keys: set[str] = set()
        seen_phashes: list[str] = []

        if bool(getattr(collection, "instagram_download_avatar", False)):
            collection.error_message = f"Baixando foto de perfil @{username}..."
            await session.commit()
            avatar = await asyncio.to_thread(
                download_instagram_avatar, username, paths["images"]
            )
            if avatar:
                collection.error_message = f"Foto de perfil salva: {avatar.name}"
            else:
                collection.error_message = (
                    "Foto de perfil não disponível sem login — seguindo para mídias..."
                )
            await session.commit()

        want_reels = bool(getattr(collection, "instagram_download_reels", False))
        want_posts = bool(getattr(collection, "instagram_download_posts", False))
        if not want_reels and not want_posts:
            collection.status = "completed"
            collection.completed_at = datetime.now(timezone.utc)
            if not collection.error_message:
                collection.error_message = "Nenhuma opção de Reels/Posts marcada."
            await session.commit()
            return

        collection.error_message = f"Buscando mídias de @{username}..."
        await session.commit()
        items = await asyncio.to_thread(
            discover_instagram_profile_items,
            username,
            download_reels=want_reels,
            download_posts=want_posts,
            limit=target,
        )
        for item in items:
            item["source"] = "instagram"
            item["query"] = f"profile:{username}"

        if not items:
            collection.status = "completed"
            collection.completed_at = datetime.now(timezone.utc)
            collection.error_message = (
                f"Nenhum Reel/post público encontrado para @{username}. "
                "O Instagram limita listagens sem login."
            )
            await session.commit()
            return

        collection.progress_total = max(target, len(items))
        await session.commit()

        for index, item in enumerate(items, start=1):
            if downloaded >= target:
                break
            await self._ensure_not_cancelled(session, collection)
            title_hint = (item.get("title") or item.get("url") or "")[:70]
            collection.error_message = (
                f"@{username} · baixando {downloaded + 1}/{target} · "
                f"{index}/{len(items)} · {title_hint}"
            )
            await session.commit()

            saved = await self._try_save_item(
                session,
                collection,
                item=item,
                paths=paths,
                media_filter=getattr(collection, "media_filter", None) or "all",
                seen_content_keys=seen_content_keys,
                seen_phashes=seen_phashes,
            )
            if saved:
                downloaded += 1
                collection.progress_current = downloaded
                await session.commit()
            else:
                skipped += 1

        collection.status = "completed"
        collection.completed_at = datetime.now(timezone.utc)
        if downloaded == 0:
            collection.error_message = (
                f"@{username}: nenhum arquivo salvo. Ignorados/filtrados: {skipped}."
            )
        elif downloaded < target:
            collection.error_message = (
                f"@{username}: {downloaded}/{target} salvos · ignorados {skipped}."
            )
        else:
            collection.error_message = f"@{username}: {downloaded} mídias salvas."

        await emit_event(
            session,
            MediaEvent.COLLECTION_COMPLETED,
            entity_type="collection",
            entity_id=collection.id,
            payload={
                "collection_id": collection.id,
                "theme": collection.theme,
                "downloaded": downloaded,
                "skipped": skipped,
                "total": collection.progress_total,
                "instagram_profile": username,
            },
        )
        await session.commit()

    async def _try_save_item(
        self,
        session: AsyncSession,
        collection: Collection,
        *,
        item: dict,
        paths: dict,
        media_filter: str,
        seen_content_keys: set[str] | None = None,
        seen_phashes: list[str] | None = None,
    ) -> bool:
        """Baixa e indexa um item. True = salvo na biblioteca."""
        url = item["url"]
        source = item["source"]
        seen_content_keys = seen_content_keys if seen_content_keys is not None else set()
        seen_phashes = seen_phashes if seen_phashes is not None else []

        url_hash = compute_url_hash(url)

        if collection.skip_duplicates and await is_duplicate(session, url_hash=url_hash):
            return False

        languages = [
            part.strip()
            for part in str(getattr(collection, "languages", "") or "").split(",")
            if part.strip()
        ]

        # Idioma pelo título da descoberta (ex.: só PT → rejeita título claramente EN).
        # Bilibili é majoritariamente CN/EN — não bloqueia pelo título da plataforma.
        # Perfil Instagram: baixa o que o usuário pediu, sem filtro de idioma.
        if languages and source != "bilibili" and not getattr(
            collection, "instagram_profile_url", None
        ):
            from app.modules.discovery.language_filter import should_skip_for_language

            if should_skip_for_language(
                info={
                    "title": item.get("title"),
                    "description": item.get("description"),
                },
                languages=languages,
            ):
                logger.info(
                    "Ignorando por idioma antes do download: %s",
                    item.get("title") or url,
                )
                return False

        # React pelo título da descoberta — evita baixar split-screen/facecam.
        if bool(getattr(collection, "skip_react_videos", False)):
            from app.modules.discovery.react_filter import text_looks_like_react

            preview_info = {
                "title": item.get("title"),
                "description": item.get("description"),
            }
            if text_looks_like_react(preview_info):
                logger.info(
                    "Ignorando react antes do download: %s",
                    item.get("title") or url,
                )
                return False

        # Agente de relevância: filtra pelo título da descoberta antes de baixar.
        if (
            settings.enable_relevance_agent
            and bool(getattr(collection, "require_theme_relevance", True))
            and (item.get("title") or item.get("description"))
        ):
            from app.modules.discovery.relevance_agent import (
                load_learning_embeddings,
                record_relevance_feedback,
                score_relevance,
            )

            accepted_emb, rejected_emb = await load_learning_embeddings(
                session, collection.theme
            )
            pre = score_relevance(
                collection.theme,
                title=item.get("title"),
                description=item.get("description"),
                accepted_embeddings=accepted_emb,
                rejected_embeddings=rejected_emb,
            )
            if not pre.accepted:
                await record_relevance_feedback(
                    session,
                    theme=collection.theme,
                    decision="reject",
                    title=item.get("title"),
                    description=item.get("description"),
                    url=url,
                    source=source,
                    score=pre.score,
                    reason=pre.reason,
                )
                await session.commit()
                logger.info(
                    "Agente relevância rejeitou antes do download (%s): %s",
                    pre.reason,
                    item.get("title") or url,
                )
                return False

        # Bilibili: vídeos longos/horizontais e com texto CN na tela — não aplicar
        # os mesmos cortes de Shorts (60s / legenda queimada).
        is_bilibili = source == "bilibili"
        effective_max_duration = collection.max_duration
        if is_bilibili:
            # Permite até 20 min no Bilibili (docs/clips), sem ficar preso em 60s.
            effective_max_duration = max(float(collection.max_duration or 0), 1200.0)

        result = await asyncio.to_thread(
            lambda: download_video(
                url,
                paths["videos"],
                download_subtitles=bool(collection.download_subtitles)
                and not bool(getattr(collection, "only_without_subtitles", False)),
                download_audio=bool(collection.download_music)
                and not bool(getattr(collection, "strip_audio", False)),
                save_thumbnail=collection.save_thumbnail,
                max_duration=effective_max_duration,
                max_filesize_mb=500.0 if is_bilibili else 120.0,
            )
        )

        if not result:
            return False

        file_path = result["file_path"]
        file_hash = await asyncio.to_thread(compute_file_hash, file_path)

        if collection.skip_duplicates and await is_duplicate(session, file_hash=file_hash):
            file_path.unlink(missing_ok=True)
            return False

        info = result["info"]
        content_key = canonical_content_key(url, info)
        if content_key:
            # Mesmo post TikTok/YouTube (mesmo ID) mesmo com URL diferente
            url_hash = compute_url_hash(content_key)
            if content_key in seen_content_keys:
                logger.info("Ignorando %s (conteúdo repetido na coleta)", url)
                file_path.unlink(missing_ok=True)
                return False
            if collection.skip_duplicates and await is_duplicate(session, url_hash=url_hash):
                file_path.unlink(missing_ok=True)
                return False

        media_type = result.get("media_type") or "video"
        if media_filter in {"video", "image"} and media_type != media_filter:
            logger.info(
                "Ignorando %s (tipo %s, filtro=%s)",
                url,
                media_type,
                media_filter,
            )
            file_path.unlink(missing_ok=True)
            return False

        if languages and media_type in {"video", "image"} and source != "bilibili":
            from app.modules.discovery.language_filter import should_skip_for_language

            if should_skip_for_language(info=info, languages=languages, extra_text=item.get("title")):
                logger.info("Ignorando %s (idioma fora do permitido: %s)", url, languages)
                file_path.unlink(missing_ok=True)
                return False

        if bool(getattr(collection, "only_without_subtitles", False)) and media_type == "video":
            # Bilibili quase sempre tem texto/hardsub CN — OCR marcaria tudo como legenda.
            if source != "bilibili":
                from app.modules.discovery.subtitle_filter import should_skip_for_no_subtitles

                skip_subs = await asyncio.to_thread(
                    should_skip_for_no_subtitles,
                    info=info,
                    file_path=file_path,
                    media_type=media_type,
                    check_burned_in=True,
                )
                if skip_subs:
                    logger.info("Ignorando %s (tem legenda)", url)
                    file_path.unlink(missing_ok=True)
                    return False

        if bool(getattr(collection, "skip_react_videos", False)) and media_type == "video":
            from app.modules.discovery.react_filter import should_skip_react_video

            skip_react = await asyncio.to_thread(
                should_skip_react_video,
                info=info,
                file_path=file_path,
                check_vision=True,
            )
            if skip_react:
                logger.info("Ignorando %s (react / pessoa na frente)", url)
                file_path.unlink(missing_ok=True)
                return False

        if settings.enable_relevance_agent and bool(
            getattr(collection, "require_theme_relevance", True)
        ):
            from app.modules.discovery.relevance_agent import (
                load_learning_embeddings,
                record_relevance_feedback,
                score_relevance,
            )

            accepted_emb, rejected_emb = await load_learning_embeddings(
                session, collection.theme
            )
            verdict = score_relevance(
                collection.theme,
                title=info.get("title") or item.get("title"),
                description=info.get("description") or item.get("description"),
                tags=parse_tags(info) if info else None,
                accepted_embeddings=accepted_emb,
                rejected_embeddings=rejected_emb,
            )
            if not verdict.accepted:
                await record_relevance_feedback(
                    session,
                    theme=collection.theme,
                    decision="reject",
                    title=info.get("title"),
                    description=info.get("description"),
                    url=url,
                    source=source,
                    score=verdict.score,
                    reason=verdict.reason,
                )
                await session.commit()
                logger.info(
                    "Agente relevância rejeitou (%s): %s",
                    verdict.reason,
                    info.get("title") or url,
                )
                file_path.unlink(missing_ok=True)
                return False

        stats = parse_stats(info, enabled=collection.save_stats)

        if media_type == "video" and collection.min_duration and info.get("duration"):
            if info["duration"] < collection.min_duration:
                file_path.unlink(missing_ok=True)
                return False

        if media_type == "video" and effective_max_duration and info.get("duration"):
            if info["duration"] > effective_max_duration:
                file_path.unlink(missing_ok=True)
                return False

        width = info.get("width")
        height = info.get("height")
        if width and height:
            min_w = collection.min_resolution_w
            min_h = collection.min_resolution_h
            if width < min_w or height < min_h:
                if not (width >= min_h and height >= min_w):
                    file_path.unlink(missing_ok=True)
                    return False

        # Dedup visual cedo (antes de normalizar/analisar) — pega reuploads iguais.
        if collection.skip_duplicates and media_type in {"video", "image"}:
            early_hashes = await run_cpu_bound(
                compute_perceptual_hashes, file_path, frames=3
            )
            if early_hashes:
                if any(
                    hashes_are_similar(early_hashes, [existing])
                    for existing in seen_phashes
                ):
                    logger.info("Ignorando %s (visualmente igual na coleta)", url)
                    file_path.unlink(missing_ok=True)
                    return False
                if await is_perceptual_duplicate(session, early_hashes):
                    logger.info("Ignorando %s (visualmente igual na biblioteca)", url)
                    file_path.unlink(missing_ok=True)
                    return False

        thumb_path = result.get("thumb_path")
        if thumb_path and collection.save_thumbnail:
            target = paths["thumbs"] / thumb_path.name
            if thumb_path != target and thumb_path.exists():
                thumb_path.replace(target)
                thumb_path = target

        subtitle_path = result.get("subtitle_path")
        if subtitle_path and collection.download_subtitles:
            target = paths["subtitles"] / subtitle_path.name
            if subtitle_path != target and subtitle_path.exists():
                subtitle_path.replace(target)
                subtitle_path = target

        strip_audio = bool(getattr(collection, "strip_audio", False))
        want_audio_file = bool(collection.download_music) and not strip_audio

        audio_path = result.get("audio_path")
        if audio_path and want_audio_file:
            target = paths["audio"] / audio_path.name
            if audio_path != target and audio_path.exists():
                audio_path.replace(target)
                audio_path = target
        else:
            audio_path = None

        metadata_path = result.get("metadata_path")
        if metadata_path and metadata_path.exists():
            target = paths["metadata"] / metadata_path.name
            if metadata_path != target:
                metadata_path.replace(target)

        apply_delogo = bool(collection.remove_watermark) and not bool(
            result.get("watermark_free")
        )

        processed = await run_cpu_bound(
            postprocess_image if media_type == "image" else postprocess_video,
            **(
                {
                    "image_stem": file_path.stem,
                    "raw_path": file_path,
                    "paths": paths,
                    "remove_watermark": apply_delogo,
                    "strip_metadata": collection.strip_metadata,
                }
                if media_type == "image"
                else {
                    "theme": collection.theme,
                    "video_stem": file_path.stem,
                    "raw_path": file_path,
                    "subtitle_path": subtitle_path,
                    "thumb_path": thumb_path,
                    "paths": paths,
                    "remove_watermark": apply_delogo,
                    "strip_metadata": collection.strip_metadata,
                    "strip_audio": strip_audio,
                }
            ),
        )

        if collection.skip_duplicates and processed.perceptual_hash:
            phash_list = [
                part for part in str(processed.perceptual_hash).split("|") if part
            ]
            if any(hashes_are_similar(phash_list, [existing]) for existing in seen_phashes):
                logger.info("Ignorando %s (duplicata visual pós-processamento)", url)
                file_path.unlink(missing_ok=True)
                return False
            if await is_perceptual_duplicate(session, phash_list):
                file_path.unlink(missing_ok=True)
                return False

        video = Video(
            collection_id=collection.id,
            file_hash=file_hash,
            url_hash=url_hash,
            theme=collection.theme,
            title=info.get("title"),
            description=info.get("description"),
            author=info.get("uploader") or info.get("channel"),
            url=info.get("webpage_url") or url,
            source=source,
            media_type=media_type,
            duration=processed.duration or info.get("duration"),
            fps=processed.fps or info.get("fps"),
            width=processed.width or width,
            height=processed.height or height,
            codec_video=processed.codec_video or (info.get("vcodec") or "")[:32] or None,
            codec_audio=(
                None
                if strip_audio
                else (processed.codec_audio or (info.get("acodec") or "")[:32] or None)
            ),
            language=info.get("language"),
            file_path=str(file_path),
            normalized_path=processed.normalized_path,
            thumb_path=str(thumb_path) if thumb_path else None,
            subtitle_path=str(subtitle_path) if subtitle_path else None,
            audio_path=str(audio_path) if audio_path else None,
            likes=stats["likes"],
            views=stats["views"],
            shares=stats["shares"],
            comments_count=stats["comments_count"],
            tags=parse_tags(info),
            transcription=processed.transcription,
            ocr_text=processed.ocr_text,
            perceptual_hash=processed.perceptual_hash,
            raw_metadata=result.get("raw_metadata"),
            processing_status="completed" if not processed.error else "partial",
            processing_error=processed.error,
            processed_at=datetime.now(timezone.utc),
            indexed_at=datetime.now(timezone.utc),
        )

        session.add(video)
        await session.flush()

        await emit_event(
            session,
            MediaEvent.DOWNLOADED,
            entity_type="video",
            entity_id=video.id,
            payload={
                "video_id": video.id,
                "theme": video.theme,
                "source": video.source,
                "media_type": media_type,
                "url": video.url,
            },
            webhook=False,
        )
        await emit_event(
            session,
            MediaEvent.CLEANED,
            entity_type="video",
            entity_id=video.id,
            payload={
                "video_id": video.id,
                "normalized_path": video.normalized_path,
                "processing_error": processed.error,
            },
            webhook=False,
        )

        source_video = (
            Path(processed.normalized_path) if processed.normalized_path else file_path
        )
        if media_type == "image":
            intelligence = await run_cpu_bound(
                run_intelligence_analysis_image,
                theme=collection.theme,
                image_path=source_video,
                title=video.title,
                description=video.description,
                tags=video.tags,
                ocr_text=video.ocr_text,
                thumb_path=thumb_path,
            )
        else:
            intelligence = await run_cpu_bound(
                run_intelligence_analysis,
                theme=collection.theme,
                video_stem=file_path.stem,
                video_path=source_video,
                duration=video.duration,
                title=video.title,
                description=video.description,
                tags=video.tags,
                transcription=video.transcription,
                ocr_text=video.ocr_text,
                thumb_path=thumb_path,
                paths=paths,
            )
        await run_cpu_bound(
            enrich_intelligence_with_plugins,
            intelligence,
            media_path=source_video,
            media_type=media_type,
            duration=video.duration,
            audio_path=audio_path,
            thumb_path=thumb_path,
            title=video.title,
            theme=video.theme,
            likes=video.likes,
            views=video.views,
            shares=video.shares,
            perceptual_hash=video.perceptual_hash,
        )
        await persist_intelligence(session, video, intelligence)

        await emit_event(
            session,
            MediaEvent.ANALYZED,
            entity_type="video",
            entity_id=video.id,
            payload={
                "video_id": video.id,
                "theme": video.theme,
                "error": intelligence.error,
            },
            webhook=False,
        )

        enrich_media_metadata(
            video,
            source=source,
            info=info,
            raw_metadata=result.get("raw_metadata"),
            intelligence=intelligence,
        )
        await persist_fingerprint(session, video, intelligence=intelligence)
        await persist_graph_and_relationships(session, video, intelligence=intelligence)

        storage = get_storage()
        if storage.name == "s3":
            for path_str in filter(
                None,
                [
                    video.file_path,
                    video.normalized_path,
                    video.thumb_path,
                    video.audio_path,
                ],
            ):
                try:
                    await asyncio.to_thread(storage.persist_file, Path(path_str))
                except Exception as exc:
                    logger.warning("Upload S3 falhou (%s): %s", path_str, exc)

        if intelligence.error:
            video.processing_status = "partial"
            video.processing_error = ", ".join(
                filter(None, [processed.error, intelligence.error])
            )
        else:
            video.processing_status = "completed"
            video.processing_error = processed.error

        if collection.save_comments and info.get("comments"):
            for comment in info.get("comments") or []:
                if not isinstance(comment, dict):
                    continue
                session.add(
                    VideoComment(
                        video_id=video.id,
                        author=comment.get("author"),
                        text=comment.get("text") or "",
                        likes=comment.get("like_count"),
                    )
                )

        await emit_event(
            session,
            MediaEvent.INDEXED,
            entity_type="video",
            entity_id=video.id,
            payload={
                "theme": video.theme,
                "title": video.title,
                "source": video.source,
                "duration": video.duration,
                "file_path": video.normalized_path or video.file_path,
            },
            webhook=False,
        )
        await emit_event(
            session,
            MediaEvent.VIDEO_INDEXED,
            entity_type="video",
            entity_id=video.id,
            payload={
                "video_id": video.id,
                "theme": video.theme,
                "title": video.title,
                "source": video.source,
            },
        )
        await session.commit()
        if content_key:
            seen_content_keys.add(content_key)
        if processed.perceptual_hash:
            for part in str(processed.perceptual_hash).split("|"):
                if part and part not in seen_phashes:
                    seen_phashes.append(part)
        if settings.enable_relevance_agent:
            from app.modules.discovery.relevance_agent import record_relevance_feedback

            await record_relevance_feedback(
                session,
                theme=collection.theme,
                decision="accept",
                title=video.title,
                description=video.description,
                url=video.url,
                source=video.source,
                score=None,
                reason="salvo",
            )
            await session.commit()
        return True


pipeline = CollectionPipeline()


async def get_library_stats(session: AsyncSession) -> dict:
    total_videos = await session.scalar(select(func.count()).select_from(Video))
    total_collections = await session.scalar(select(func.count()).select_from(Collection))
    processed = await session.scalar(
        select(func.count()).select_from(Video).where(Video.processing_status == "completed")
    )
    total_scenes = await session.scalar(select(func.count()).select_from(VideoScene))
    themes_result = await session.execute(
        select(Video.theme, func.count())
        .where(Video.theme.is_not(None))
        .group_by(Video.theme)
        .order_by(func.count().desc())
        .limit(10)
    )
    themes = [{"theme": row[0], "count": row[1]} for row in themes_result.all()]

    return {
        "total_videos": total_videos or 0,
        "total_collections": total_collections or 0,
        "processed_videos": processed or 0,
        "total_scenes": total_scenes or 0,
        "top_themes": themes,
    }
