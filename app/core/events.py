from __future__ import annotations

from enum import StrEnum


class MediaEvent(StrEnum):
    DOWNLOADED = "media.downloaded"
    CLEANED = "media.cleaned"
    NORMALIZED = "media.normalized"
    ANALYZED = "media.analyzed"
    INDEXED = "media.indexed"
    CLUSTERED = "media.clustered"
    REPROCESSED = "media.reprocessed"
    DELETED = "media.deleted"
    COLLECTION_COMPLETED = "collection.completed"
    VIDEO_INDEXED = "video.indexed"
