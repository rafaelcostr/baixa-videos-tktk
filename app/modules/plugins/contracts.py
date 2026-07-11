from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from app.services.intelligence import IntelligenceResult


@dataclass
class PluginMeta:
    name: str
    label: str
    description: str
    priority: str = "P2"
    requires_deps: tuple[str, ...] = ()


@dataclass
class PluginContext:
    media_path: Path
    media_type: str
    duration: float | None
    intelligence: IntelligenceResult
    audio_path: Path | None = None
    thumb_path: Path | None = None
    title: str | None = None
    theme: str | None = None
    likes: int | None = None
    views: int | None = None
    shares: int | None = None
    perceptual_hash: str | None = None


@dataclass
class PluginResult:
    name: str
    ok: bool = True
    data: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ok": self.ok,
            "data": self.data,
            "tags": self.tags,
            "error": self.error,
        }


class MediaPlugin(Protocol):
    meta: PluginMeta

    def enabled(self) -> bool: ...

    def analyze(self, ctx: PluginContext) -> PluginResult: ...
