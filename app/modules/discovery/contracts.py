from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class SourceMeta:
    name: str
    label: str
    media_types: tuple[str, ...]
    license_hint: str
    default_reputation: float
    requires_api_key: bool = False


class SourceAdapter(Protocol):
    meta: SourceMeta

    def discover(self, theme: str, limit: int) -> list[str]: ...


@dataclass
class SourceAttempt:
    source: str
    query: str
    success: bool
    urls_found: int
    latency_ms: float
    error: str | None = None


@dataclass
class DiscoveryResult:
    items: list[dict[str, str]] = field(default_factory=list)
    expanded_queries: list[str] = field(default_factory=list)
    source_attempts: list[SourceAttempt] = field(default_factory=list)
    ranked_sources: list[str] = field(default_factory=list)
