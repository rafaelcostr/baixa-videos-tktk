from __future__ import annotations

from app.config import settings
from app.modules.catalog.fingerprint import _motion_score
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


def _label(score: float) -> str:
    if score < 0.2:
        return "estatico"
    if score < 0.45:
        return "moderado"
    if score < 0.7:
        return "dinamico"
    return "muito_dinamico"


class MotionAnalysisPlugin:
    meta = PluginMeta(
        name="motion_analysis",
        label="Análise de Movimento",
        description="Estima energia de movimento via amostragem de frames (ffmpeg + Pillow).",
        priority="P2",
    )

    def enabled(self) -> bool:
        return settings.enable_motion_analysis

    def analyze(self, ctx: PluginContext) -> PluginResult:
        if ctx.media_type == "image":
            return PluginResult(
                name=self.meta.name,
                data={"motion_score": 0.0, "motion_label": "estatico", "media_type": "image"},
                tags=["motion_estatico"],
            )

        score = _motion_score(ctx.media_path, ctx.media_type)
        label = _label(score)
        return PluginResult(
            name=self.meta.name,
            data={
                "motion_score": score,
                "motion_label": label,
                "method": "frame_mse",
            },
            tags=[f"motion_{label}", "motion"],
        )
