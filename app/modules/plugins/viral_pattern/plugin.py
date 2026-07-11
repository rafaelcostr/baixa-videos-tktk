from __future__ import annotations

from app.config import settings
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


class ViralPatternPlugin:
    meta = PluginMeta(
        name="viral_pattern",
        label="Padrão Viral",
        description="Heurística R&D de potencial viral com base em engajamento + hook + ritmo.",
        priority="P4",
    )

    def enabled(self) -> bool:
        return settings.enable_viral_pattern

    def analyze(self, ctx: PluginContext) -> PluginResult:
        views = float(ctx.views or 0)
        likes = float(ctx.likes or 0)
        shares = float(ctx.shares or 0)
        engagement = (likes + shares * 2) / views if views > 0 else 0.0

        hook = (ctx.intelligence.plugin_extras or {}).get("hook_detection", {}).get("data", {})
        hook_score = float(hook.get("hook_score") or 0.35)
        pace = (ctx.intelligence.pace or "").lower()
        pace_boost = 0.15 if pace in {"rapido", "rápido"} else 0.05

        duration = float(ctx.duration or 0)
        length_boost = 0.1 if 7 <= duration <= 45 else 0.0

        score = round(min(1.0, engagement * 8 + hook_score * 0.4 + pace_boost + length_boost), 3)
        tier = "alto" if score >= 0.65 else "medio" if score >= 0.4 else "baixo"

        return PluginResult(
            name=self.meta.name,
            data={
                "viral_score": score,
                "tier": tier,
                "engagement_rate": round(engagement, 5),
                "signals": {
                    "hook_score": hook_score,
                    "pace": pace or None,
                    "duration": duration or None,
                    "views": int(views),
                    "likes": int(likes),
                },
                "note": "Heurística experimental — não é predição calibrada",
            },
            tags=[f"viral_{tier}"],
        )
