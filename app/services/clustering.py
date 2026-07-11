from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database.models import Video, VideoAnalysis
from app.modules.catalog.fingerprint import VisualFingerprint
from app.modules.catalog.similarity import fingerprint_similarity
from app.services.embeddings import cosine_similarity, embedding_from_json
from app.services.perceptual_dedup import hamming_distance

logger = logging.getLogger(__name__)

CLUSTER_SIMILARITY = 0.82
VISUAL_CLUSTER_SIMILARITY = 0.78


def _video_fingerprint(video: Video, analysis: VideoAnalysis | None) -> VisualFingerprint | None:
    stored = VisualFingerprint.from_json(getattr(video, "fingerprint_json", None))
    if stored:
        return stored
    if not analysis:
        return None
    return VisualFingerprint(
        perceptual_hash=video.perceptual_hash,
        clip_embedding=embedding_from_json(analysis.visual_embedding_json),
        object_histogram={
            item.strip().lower(): 1
            for item in ((analysis.visual_objects or analysis.objects or "").split(","))
            if item.strip()
        },
    )


async def run_clustering(session: AsyncSession) -> dict:
    result = await session.execute(
        select(Video, VideoAnalysis)
        .outerjoin(VideoAnalysis, VideoAnalysis.video_id == Video.id)
        .order_by(Video.created_at.asc())
    )
    rows = result.all()

    clusters: list[list[tuple[Video, VideoAnalysis | None]]] = []
    cluster_id = 0

    for video, analysis in rows:
        text_vector = embedding_from_json(analysis.embedding_json if analysis else None)
        fingerprint = _video_fingerprint(video, analysis)
        placed = False

        for group in clusters:
            ref_video, ref_analysis = group[0]
            ref_text = embedding_from_json(ref_analysis.embedding_json if ref_analysis else None)
            ref_fp = _video_fingerprint(ref_video, ref_analysis)

            text_ok = False
            if text_vector and ref_text:
                text_ok = cosine_similarity(text_vector, ref_text) >= CLUSTER_SIMILARITY

            visual_ok = False
            if fingerprint and ref_fp:
                scores = fingerprint_similarity(fingerprint, ref_fp)
                visual_ok = scores["total"] >= VISUAL_CLUSTER_SIMILARITY or scores["clip"] >= 0.85

            # Cross-platform: permite cluster mesmo com temas diferentes se visual for forte
            same_theme = (ref_video.theme or "") == (video.theme or "")
            if text_ok and same_theme:
                group.append((video, analysis))
                video.cluster_id = ref_video.cluster_id
                placed = True
                break
            if visual_ok:
                group.append((video, analysis))
                video.cluster_id = ref_video.cluster_id
                placed = True
                break

        if not placed:
            cluster_id += 1
            video.cluster_id = cluster_id
            clusters.append([(video, analysis)])

    await session.commit()
    return {
        "clusters": cluster_id,
        "videos_clustered": len(rows),
    }


async def find_duplicate_groups(session: AsyncSession) -> list[dict]:
    result = await session.execute(
        select(
            Video.id,
            Video.title,
            Video.theme,
            Video.source,
            Video.perceptual_hash,
            Video.thumb_path,
            Video.fingerprint_json,
        )
        .where(Video.perceptual_hash.is_not(None))
        .order_by(Video.created_at.desc())
    )
    rows = result.all()

    groups: list[dict] = []
    used: set[int] = set()

    for index, row in enumerate(rows):
        video_id, title, theme, source, phash, thumb, fingerprint_json = row
        if video_id in used:
            continue

        members = [
            {
                "video_id": video_id,
                "title": title,
                "theme": theme,
                "source": source,
                "thumb_path": thumb,
            }
        ]
        used.add(video_id)
        left_fp = VisualFingerprint.from_json(fingerprint_json)

        for other in rows[index + 1 :]:
            other_id, other_title, other_theme, other_source, other_hash, other_thumb, other_fp_json = other
            if other_id in used or not other_hash:
                continue

            is_dup = hamming_distance(phash, other_hash) <= settings.perceptual_hash_threshold
            if not is_dup and left_fp:
                right_fp = VisualFingerprint.from_json(other_fp_json)
                if right_fp:
                    scores = fingerprint_similarity(left_fp, right_fp)
                    is_dup = scores["clip"] >= 0.92 or scores["total"] >= 0.88

            if is_dup:
                members.append(
                    {
                        "video_id": other_id,
                        "title": other_title,
                        "theme": other_theme,
                        "source": other_source,
                        "thumb_path": other_thumb,
                    }
                )
                used.add(other_id)

        if len(members) > 1:
            groups.append({"hash": phash, "count": len(members), "videos": members})

    return groups
