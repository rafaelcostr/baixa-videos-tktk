from datetime import datetime

from pydantic import BaseModel, Field


class CollectionCreate(BaseModel):
    theme: str = Field(min_length=2, max_length=255)
    quantity: int = Field(default=50, ge=1, le=500)
    languages: list[str] = Field(default_factory=lambda: ["pt"])
    min_duration: float | None = None
    max_duration: float | None = 60
    min_resolution_w: int = 1080
    min_resolution_h: int = 1920
    skip_duplicates: bool = True
    download_subtitles: bool = True
    download_music: bool = False
    save_thumbnail: bool = True
    save_comments: bool = True
    save_stats: bool = True
    remove_watermark: bool = True
    strip_metadata: bool = True
    strip_audio: bool = False
    media_filter: str = Field(default="all", pattern="^(all|video|image)$")
    only_without_subtitles: bool = True
    skip_react_videos: bool = True
    require_theme_relevance: bool = True
    sources: list[str] = Field(default_factory=lambda: ["tiktok", "youtube_shorts"])
    # Coleta de perfil Instagram (aba Instagram)
    instagram_profile_url: str | None = None
    instagram_download_avatar: bool = False
    instagram_download_reels: bool = False
    instagram_download_posts: bool = False


class InstagramProfileCreate(BaseModel):
    profile_url: str = Field(min_length=2, max_length=512)
    # 0 = todas as mídias disponíveis (cap interno de segurança)
    quantity: int = Field(default=50, ge=0, le=500)
    download_avatar: bool = True
    download_reels: bool = True
    download_posts: bool = True
    skip_duplicates: bool = True
    save_thumbnail: bool = True
    save_comments: bool = False
    save_stats: bool = True
    remove_watermark: bool = False
    strip_metadata: bool = True
    min_resolution_w: int = 0
    min_resolution_h: int = 0
    max_duration: float | None = 600


INSTAGRAM_PROFILE_ALL_QUANTITY = 500

class CollectionResponse(BaseModel):
    id: int
    theme: str
    theme_slug: str
    quantity_requested: int
    status: str
    progress_current: int
    progress_total: int
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None

    model_config = {"from_attributes": True}


class VideoResponse(BaseModel):
    id: int
    collection_id: int | None
    theme: str | None
    title: str | None
    description: str | None
    author: str | None
    url: str | None
    source: str
    media_type: str = "video"
    duration: float | None
    fps: float | None
    width: int | None
    height: int | None
    language: str | None
    likes: int | None
    views: int | None
    shares: int | None
    comments_count: int | None
    tags: str | None
    transcription: str | None = None
    ocr_text: str | None = None
    processing_status: str | None = None
    media_score: float | None = None
    license_type: str | None = None
    file_path: str | None
    normalized_path: str | None = None
    thumb_path: str | None
    created_at: datetime

    model_config = {"from_attributes": True}



class SearchResponse(BaseModel):
    total: int
    items: list[VideoResponse]


class LibraryStats(BaseModel):
    total_videos: int
    total_collections: int
    processed_videos: int = 0
    total_scenes: int = 0
    top_themes: list[dict[str, int | str]]


class ScheduleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    theme: str = Field(min_length=2, max_length=255)
    quantity: int = Field(default=100, ge=1, le=500)
    hour: int = Field(default=8, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    days_of_week: list[str] = Field(
        default_factory=lambda: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    )
    languages: list[str] = Field(default_factory=lambda: ["pt"])
    max_duration: float | None = 60
    sources: list[str] = Field(default_factory=lambda: ["tiktok", "youtube_shorts"])
    enabled: bool = True


class ScheduleResponse(BaseModel):
    id: int
    name: str
    theme: str
    quantity: int
    hour: int
    minute: int
    days_of_week: str
    languages: str
    max_duration: float | None
    sources: str
    enabled: bool
    last_run_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class SemanticHit(BaseModel):
    type: str
    score: float
    video_id: int
    scene_id: int | None = None
    theme: str | None = None
    title: str | None = None
    source: str | None = None
    duration: float | None = None
    start_time: float | None = None
    end_time: float | None = None
    file_path: str | None = None
    description: str | None = None
    tags: str | None = None
    objects: str | None = None
    content_type: str | None = None
    emotion: str | None = None
    visual_labels: str | None = None
    thumb_path: str | None = None


class SemanticSearchResponse(BaseModel):
    total: int
    items: list[SemanticHit]


class ContentOSClipRequest(BaseModel):
    query: str = ""
    theme: str | None = None
    source: str | None = None
    language: str | None = None
    content_type: str | None = None
    emotion: str | None = None
    pace: str | None = None
    dominant_color: str | None = None
    objects: list[str] = Field(default_factory=list)
    min_duration: float | None = None
    max_duration: float | None = None
    min_width: int | None = 1080
    min_height: int | None = 1920
    min_media_score: float | None = Field(default=None, ge=0, le=100)
    license_type: str | None = None
    commercial_only: bool = False
    limit: int = Field(default=20, ge=1, le=100)


class ContentOSClipItem(BaseModel):
    video_id: int
    scene_id: int | None = None
    theme: str | None = None
    title: str | None = None
    source: str | None = None
    duration: float | None = None
    start_time: float | None = None
    end_time: float | None = None
    width: int | None = None
    height: int | None = None
    file_path: str | None = None
    thumb_path: str | None = None
    content_type: str | None = None
    emotion: str | None = None
    tags: str | None = None
    objects: str | None = None
    visual_labels: str | None = None
    description: str | None = None
    score: float = 0.0
    media_score: float | None = None
    license_type: str | None = None


class ContentOSBatchRequest(BaseModel):
    requests: list[ContentOSClipRequest] = Field(min_length=1, max_length=10)


class ContentOSBatchResponse(BaseModel):
    results: list["ContentOSClipResponse"]


class SceneResponse(BaseModel):
    id: int
    video_id: int
    scene_index: int
    start_time: float
    end_time: float
    duration: float
    file_path: str | None
    description: str | None
    tags: str | None
    objects: str | None
    visual_objects: str | None = None
    content_type: str | None
    emotion: str | None

    model_config = {"from_attributes": True}


class ContentOSClipResponse(BaseModel):
    total: int
    items: list[ContentOSClipItem]


class SyncEventItem(BaseModel):
    id: int
    event_type: str
    entity_type: str
    entity_id: int
    payload: str | None
    created_at: str | None


class SyncResponse(BaseModel):
    count: int
    events: list[SyncEventItem]


class WebhookCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    url: str = Field(min_length=8)
    secret: str | None = None
    events: list[str] = Field(default_factory=lambda: ["collection.completed", "video.indexed"])
    enabled: bool = True


class WebhookResponse(BaseModel):
    id: int
    name: str
    url: str
    secret: str | None
    events: str
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class WebhookPublicResponse(BaseModel):
    id: int
    name: str
    url: str
    events: str
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class DashboardStats(BaseModel):
    total_videos: int
    total_collections: int
    processed_videos: int = 0
    total_scenes: int = 0
    top_themes: list[dict[str, int | str]]
    sources: list[dict[str, int | str]] = Field(default_factory=list)
    clusters: int = 0
    webhooks_active: int = 0
    storage_bytes: int = 0
    storage: dict = Field(default_factory=dict)
    queue_size: int = 0
    queue_active: int = 0
    queue_completed: int = 0
    queue_failed: int = 0


class ClusterResponse(BaseModel):
    clusters: int
    videos_clustered: int


class DuplicateGroupsResponse(BaseModel):
    total: int
    groups: list[dict]


class DiscoverySourceItem(BaseModel):
    name: str
    label: str
    media_types: list[str]
    license_hint: str
    default_reputation: float
    requires_api_key: bool
    reputation_score: float
    success_rate: float
    avg_latency_ms: float
    success_count: int = 0
    failure_count: int = 0


class DiscoveryPreviewRequest(BaseModel):
    theme: str = Field(min_length=2, max_length=255)
    limit: int = Field(default=20, ge=1, le=100)
    sources: list[str] = Field(default_factory=lambda: ["auto"])
    languages: list[str] = Field(default_factory=lambda: ["pt"])
    media_filter: str = Field(default="all", pattern="^(all|video|image)$")
    persist_stats: bool = False


class DiscoveryPreviewResponse(BaseModel):
    theme: str
    total: int
    expanded_queries: list[str]
    ranked_sources: list[str]
    items: list[dict[str, str]]
    source_attempts: list[dict]


class MediaQualityResponse(BaseModel):
    video_id: int
    media_score: float | None
    license_type: str | None
    license_details: str | None
    commercial_safe: bool
    breakdown: dict


class LicenseDistributionResponse(BaseModel):
    total: int
    items: list[dict[str, int | str]]


class SimilarMediaItem(BaseModel):
    video_id: int
    title: str | None = None
    theme: str | None = None
    source: str | None = None
    media_type: str | None = None
    thumb_path: str | None = None
    media_score: float | None = None
    license_type: str | None = None
    cluster_id: int | None = None
    similarity: float
    breakdown: dict[str, float]


class SimilarMediaResponse(BaseModel):
    video_id: int
    title: str | None = None
    theme: str | None = None
    source: str | None = None
    total: int
    items: list[SimilarMediaItem]


class MediaClusterItem(BaseModel):
    cluster_id: int
    count: int
    theme: str | None = None
    videos: list[dict]


class MediaClustersResponse(BaseModel):
    total: int
    clusters: list[MediaClusterItem]


class MediaGraphResponse(BaseModel):
    video_id: int | None = None
    nodes: list[dict] = Field(default_factory=list)
    edges: list[dict] = Field(default_factory=list)
    scenes: list[dict] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)


class MediaRelationshipItem(BaseModel):
    relation_type: str
    score: float
    target_video_id: int
    title: str | None = None
    theme: str | None = None
    source: str | None = None
    thumb_path: str | None = None
    media_score: float | None = None
    metadata: str | None = None


class MediaRelationshipsResponse(BaseModel):
    video_id: int
    total: int
    by_type: dict[str, int] = Field(default_factory=dict)
    items: list[MediaRelationshipItem] = Field(default_factory=list)


class MediaRecommendRequest(BaseModel):
    query: str = Field(min_length=1, max_length=512)
    theme: str | None = None
    limit: int = Field(default=20, ge=1, le=100)
    commercial_only: bool = False


class MediaRecommendResponse(BaseModel):
    query: str
    theme: str | None = None
    total: int
    suggested_themes: list[str] = Field(default_factory=list)
    expanded_queries: list[str] = Field(default_factory=list)
    items: list[dict] = Field(default_factory=list)


class MediaObjectsResponse(BaseModel):
    total_objects: int
    objects: list[dict] = Field(default_factory=list)
    matches: list[dict] = Field(default_factory=list)
    filter: str | None = None


class MediaStylesResponse(BaseModel):
    content_types: list[dict] = Field(default_factory=list)
    emotions: list[dict] = Field(default_factory=list)
    paces: list[dict] = Field(default_factory=list)
    dominant_colors: list[dict] = Field(default_factory=list)


class MediaReprocessRequest(BaseModel):
    video_ids: list[int] = Field(default_factory=list)
    theme: str | None = None


class MediaReprocessResponse(BaseModel):
    ok: bool
    queued: int
    video_ids: list[int] = Field(default_factory=list)


class MediaPluginStatusItem(BaseModel):
    name: str
    label: str
    description: str
    priority: str
    enabled: bool
    requires_deps: list[str] = Field(default_factory=list)


class MediaPluginsResponse(BaseModel):
    total: int
    enabled_count: int
    plugins: list[MediaPluginStatusItem]


class MediaPluginResultsResponse(BaseModel):
    video_id: int
    plugins: dict = Field(default_factory=dict)
