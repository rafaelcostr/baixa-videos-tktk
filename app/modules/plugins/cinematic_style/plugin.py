from __future__ import annotations

from app.config import settings
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


class CinematicStylePlugin:
    meta = PluginMeta(
        name="cinematic_style",
        label="Estilo Cinematográfico",
        description="Heurística de estilo a partir de ritmo, cor e movimento (sem modelo treinado).",
        priority="P3",
    )

    def enabled(self) -> bool:
        return settings.enable_cinematic_style

    def analyze(self, ctx: PluginContext) -> PluginResult:
        intel = ctx.intelligence
        pace = (intel.pace or "").lower()
        color = (intel.dominant_color or "").lower()
        content = (intel.content_type or "").lower()
        motion = (intel.plugin_extras or {}).get("motion_analysis", {}).get("data", {})
        motion_label = motion.get("motion_label") or "desconhecido"

        style = "documentary"
        if pace in {"rapido", "rápido"} and motion_label in {"dinamico", "muito_dinamico"}:
            style = "action_trailer"
        elif color in {"preto", "black", "azul", "blue", "roxo", "purple"} and pace in {"lento", "médio", "medio"}:
            style = "moody_cinematic"
        elif content in {"gameplay", "gaming"}:
            style = "gameplay"
        elif content in {"vlog", "talking_head", "pessoa"}:
            style = "ugc"
        elif pace == "lento":
            style = "lifestyle_slow"

        return PluginResult(
            name=self.meta.name,
            data={
                "style": style,
                "signals": {
                    "pace": pace or None,
                    "dominant_color": color or None,
                    "content_type": content or None,
                    "motion_label": motion_label,
                },
                "model": "heuristic_v1",
            },
            tags=[f"style_{style}", "cinematic"],
        )
