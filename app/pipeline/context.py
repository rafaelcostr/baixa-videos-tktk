from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class PipelineContext:
    collection_id: int
    theme: str
    sources: list[str]
    languages: list[str]
    media_filter: str
    target: int
    downloaded: int = 0
    skipped: int = 0
    seen_urls: set[str] = field(default_factory=set)
    seen_content_keys: set[str] = field(default_factory=set)
    seen_phashes: list[str] = field(default_factory=list)

    @classmethod
    def from_collection(cls, collection: Any):
        return cls(
            collection_id=collection.id,
            theme=collection.theme,
            sources=[p.strip() for p in collection.sources.split(",") if p.strip()],
            languages=[p.strip() for p in collection.languages.split(",") if p.strip()],
            media_filter=(getattr(collection, "media_filter", None) or "all").strip().lower(),
            target=max(1, int(collection.quantity_requested or 1)),
        )

    @property
    def remaining(self) -> int:
        return max(0, self.target - self.downloaded)

    def register_candidates(self, items: list[dict]) -> list[dict]:
        candidates = []
        for item in items:
            url = item.get("url")
            if url and url not in self.seen_urls:
                self.seen_urls.add(url)
                candidates.append(item)
        return candidates

    def register_saved(self):
        self.downloaded += 1

    def register_skipped(self):
        self.skipped += 1
