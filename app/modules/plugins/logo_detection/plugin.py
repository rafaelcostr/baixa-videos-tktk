from __future__ import annotations

from app.config import settings
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


class LogoDetectionPlugin:
    meta = PluginMeta(
        name="logo_detection",
        label="Detecção de Logos",
        description="Detecta marcas/logos com modelo dedicado (stub até modelo ser plugado).",
        priority="P3",
        requires_deps=("ultralytics",),
    )

    def enabled(self) -> bool:
        return settings.enable_logo_detection

    def analyze(self, ctx: PluginContext) -> PluginResult:
        # Heurística leve: se OCR/objetos já citam "logo"/"marca"
        corpus = " ".join(
            filter(
                None,
                [
                    ctx.intelligence.objects,
                    ctx.intelligence.visual_objects,
                    ctx.intelligence.visual_labels,
                    ctx.intelligence.ai_tags,
                ],
            )
        ).lower()
        hints = [token for token in ("logo", "marca", "watermark", "brand") if token in corpus]
        return PluginResult(
            name=self.meta.name,
            data={
                "logos": [],
                "heuristic_hints": hints,
                "model": "stub",
                "likely_branded": bool(hints),
            },
            tags=["logo_hint"] if hints else [],
        )
