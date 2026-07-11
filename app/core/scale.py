from __future__ import annotations

from app.config import settings
from app.database.db import database_dialect
from app.storage import get_storage
from app.workers.job_queue import job_queue


def scale_status() -> dict:
    storage = get_storage()
    return {
        "database": {
            "dialect": database_dialect(),
            "url_scheme": settings.database_url.split("://", 1)[0],
        },
        "storage": storage.status(),
        "queue": job_queue.status(),
        "embeddings": {
            "backend": settings.embedding_backend,
            "note": "pgvector/Qdrant reservado para escala vetorial futura",
        },
        "api": {
            "legacy": "/api/*",
            "versioned": "/api/v1/*",
        },
    }
