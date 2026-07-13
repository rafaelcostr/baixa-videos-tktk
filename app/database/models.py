from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme: Mapped[str] = mapped_column(String(255), nullable=False)
    theme_slug: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    quantity_requested: Mapped[int] = mapped_column(Integer, default=50)

    languages: Mapped[str] = mapped_column(Text, default="pt,en")
    min_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_resolution_w: Mapped[int] = mapped_column(Integer, default=1080)
    min_resolution_h: Mapped[int] = mapped_column(Integer, default=1920)

    skip_duplicates: Mapped[bool] = mapped_column(Boolean, default=True)
    download_subtitles: Mapped[bool] = mapped_column(Boolean, default=True)
    download_music: Mapped[bool] = mapped_column(Boolean, default=True)
    save_thumbnail: Mapped[bool] = mapped_column(Boolean, default=True)
    save_comments: Mapped[bool] = mapped_column(Boolean, default=True)
    save_stats: Mapped[bool] = mapped_column(Boolean, default=True)
    remove_watermark: Mapped[bool] = mapped_column(Boolean, default=True)
    strip_metadata: Mapped[bool] = mapped_column(Boolean, default=True)
    strip_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    media_filter: Mapped[str] = mapped_column(String(16), default="all")  # all | video | image
    only_without_subtitles: Mapped[bool] = mapped_column(Boolean, default=False)
    skip_react_videos: Mapped[bool] = mapped_column(Boolean, default=False)
    require_theme_relevance: Mapped[bool] = mapped_column(Boolean, default=True)

    # Coleta dedicada de perfil Instagram (aba Instagram).
    instagram_profile_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    instagram_download_avatar: Mapped[bool] = mapped_column(Boolean, default=False)
    instagram_download_reels: Mapped[bool] = mapped_column(Boolean, default=False)
    instagram_download_posts: Mapped[bool] = mapped_column(Boolean, default=False)

    sources: Mapped[str] = mapped_column(Text, default="tiktok,youtube_shorts")

    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    progress_current: Mapped[int] = mapped_column(Integer, default=0)
    progress_total: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    videos: Mapped[list["Video"]] = relationship(back_populates="collection")


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    collection_id: Mapped[int | None] = mapped_column(
        ForeignKey("collections.id"), nullable=True, index=True
    )

    file_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    url_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    theme: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    subtheme: Mapped[str | None] = mapped_column(String(255), nullable=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="tiktok", index=True)
    media_type: Mapped[str] = mapped_column(String(16), default="video", index=True)

    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    codec_video: Mapped[str | None] = mapped_column(String(32), nullable=True)
    codec_audio: Mapped[str | None] = mapped_column(String(32), nullable=True)

    language: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String(128), nullable=True)

    file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumb_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    subtitle_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_path: Mapped[str | None] = mapped_column(Text, nullable=True)

    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcription: Mapped[str | None] = mapped_column(Text, nullable=True)
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    perceptual_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    raw_metadata: Mapped[str | None] = mapped_column(Text, nullable=True)

    processing_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cluster_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    media_score: Mapped[float | None] = mapped_column(Float, nullable=True, index=True)
    license_type: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    license_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_score_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    fingerprint_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    graph_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    collection: Mapped[Collection | None] = relationship(back_populates="videos")
    comments: Mapped[list["VideoComment"]] = relationship(back_populates="video")
    analysis: Mapped["VideoAnalysis | None"] = relationship(back_populates="video", uselist=False)
    scenes: Mapped[list["VideoScene"]] = relationship(back_populates="video")


class VideoAnalysis(Base):
    __tablename__ = "video_analysis"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), unique=True, index=True)

    subtheme: Mapped[str | None] = mapped_column(String(255), nullable=True)
    emotion: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    pace: Mapped[str | None] = mapped_column(String(32), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    dominant_color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    objects: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_objects: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_labels: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    plugin_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    analyzed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    video: Mapped[Video] = relationship(back_populates="analysis")


class VideoScene(Base):
    __tablename__ = "video_scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), index=True)
    scene_index: Mapped[int] = mapped_column(Integer, default=0)

    start_time: Mapped[float] = mapped_column(Float, default=0)
    end_time: Mapped[float] = mapped_column(Float, default=0)
    duration: Mapped[float] = mapped_column(Float, default=0)

    file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    objects: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    emotion: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_objects: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    graph_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    video: Mapped[Video] = relationship(back_populates="scenes")


class AssetRelationship(Base):
    __tablename__ = "asset_relationships"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), index=True)
    target_video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), index=True)
    relation_type: Mapped[str] = mapped_column(String(64), index=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class VideoComment(Base):
    __tablename__ = "video_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id"), index=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    video: Mapped[Video] = relationship(back_populates="comments")


class ScheduledJob(Base):
    __tablename__ = "scheduled_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    theme: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=100)

    hour: Mapped[int] = mapped_column(Integer, default=8)
    minute: Mapped[int] = mapped_column(Integer, default=0)
    days_of_week: Mapped[str] = mapped_column(Text, default="mon,tue,wed,thu,fri,sat,sun")

    languages: Mapped[str] = mapped_column(Text, default="pt,en")
    max_duration: Mapped[float | None] = mapped_column(Float, nullable=True, default=60)
    sources: Mapped[str] = mapped_column(Text, default="tiktok,youtube_shorts")

    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Webhook(Base):
    __tablename__ = "webhooks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
    events: Mapped[str] = mapped_column(Text, default="collection.completed,video.indexed")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SyncEvent(Base):
    __tablename__ = "sync_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class SourceStats(Base):
    __tablename__ = "source_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    success_rate: Mapped[float] = mapped_column(Float, default=1.0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    reputation_score: Mapped[float] = mapped_column(Float, default=50.0, index=True)
    default_reputation: Mapped[float] = mapped_column(Float, default=50.0)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class QueryExpansion(Base):
    __tablename__ = "query_expansions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    theme: Mapped[str] = mapped_column(String(255), nullable=False)
    expanded_terms_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SemanticCache(Base):
    __tablename__ = "semantic_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    query: Mapped[str] = mapped_column(String(512), nullable=False)
    theme: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    results_json: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    hit_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    last_hit_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RelevanceFeedback(Base):
    """Memória do agente de relevância: o que foi aceito/rejeitado por tema."""

    __tablename__ = "relevance_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    theme_key: Mapped[str] = mapped_column(String(255), index=True)
    theme: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), index=True)  # accept | reject
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    embedding_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
