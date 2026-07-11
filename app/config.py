from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Media Collector"
    debug: bool = False

    base_dir: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = base_dir / "data"
    # Pasta onde os downloads são salvos (pode sobrescrever com MEDIA_DIR no .env)
    media_dir: Path = Path(r"D:\MediaOS\media")

    # Vazio = SQLite local automático. Ex.: postgresql+asyncpg://user:pass@localhost/mediaos
    database_url: str = ""

    default_max_duration: int = 60
    default_min_resolution_w: int = 1080
    default_min_resolution_h: int = 1920

    host: str = "127.0.0.1"
    port: int = 8765

    target_width: int = 1080
    target_height: int = 1920
    target_fps: int = 30
    enable_whisper: bool = False
    enable_yolo: bool = True

    pexels_api_key: str = ""
    pixabay_api_key: str = ""
    unsplash_api_key: str = ""

    enable_query_expansion: bool = True
    query_expansion_max_terms: int = 12
    discovery_use_reputation: bool = True
    discovery_min_reputation: float = 40.0
    discovery_auto_source_count: int = 5

    perceptual_hash_threshold: int = 12
    relevance_min_score: float = 0.42
    enable_relevance_agent: bool = True
    hybrid_search_visual_weight: float = 0.45
    similarity_clip_weight: float = 0.55
    similarity_phash_weight: float = 0.20
    similarity_color_weight: float = 0.12
    similarity_object_weight: float = 0.08
    similarity_motion_weight: float = 0.05
    similarity_min_score: float = 0.35
    enable_semantic_cache: bool = True
    semantic_cache_ttl_seconds: int = 3600
    enable_watermark_removal: bool = True
    enable_hook_detection: bool = False
    enable_motion_analysis: bool = False
    enable_music_intelligence: bool = False
    enable_cinematic_style: bool = False
    enable_face_clustering: bool = False
    enable_logo_detection: bool = False
    enable_viral_pattern: bool = False
    require_api_key: bool = False
    max_request_body_bytes: int = 1_048_576
    max_storage_gb: float = 100.0
    min_free_disk_gb: float = 5.0
    temp_retention_hours: int = 24
    worker_concurrency: int = 2
    cpu_concurrency: int = 1
    contentos_api_key: str = ""

    # TikTok sem watermark (estilo SnapTik via TikWM)
    tiktok_prefer_nowm: bool = True
    tiktok_nowm_api_url: str = "https://www.tikwm.com/api"
    tiktok_nowm_hd: bool = True
    tiktok_nowm_min_interval_seconds: float = 1.05

    # --- Fase 7: escala ---
    storage_backend: str = "local"  # local | s3
    s3_endpoint_url: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "mediaos"
    s3_region: str = "us-east-1"
    s3_public_base_url: str = ""

    job_queue_backend: str = "memory"  # memory | redis
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_queue_key: str = "mediaos:jobs"
    embedding_backend: str = "json"  # json | pgvector (reservado)

    @field_validator("debug", mode="before")
    @classmethod
    def normalize_debug(cls, value):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"release", "production", "prod"}:
                return False
            if normalized in {"development", "develop", "dev"}:
                return True
        return value


settings = Settings()

settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.media_dir.mkdir(parents=True, exist_ok=True)

if not settings.database_url.strip():
    db_path = settings.data_dir / "media_collector.db"
    settings.database_url = f"sqlite+aiosqlite:///{db_path.as_posix()}"
