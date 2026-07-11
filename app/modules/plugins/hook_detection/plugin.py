from __future__ import annotations

from app.config import settings
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


class HookDetectionPlugin:
    meta = PluginMeta(
        name="hook_detection",
        label="Detecção de Hook",
        description="Identifica o gancho inicial (primeiros segundos / primeira cena).",
        priority="P2",
    )

    def enabled(self) -> bool:
        return settings.enable_hook_detection

    def analyze(self, ctx: PluginContext) -> PluginResult:
        intelligence = ctx.intelligence
        scenes = intelligence.scenes or []
        duration = float(ctx.duration or 0)

        hook_window = min(3.0, duration) if duration > 0 else 3.0
        first_scene = scenes[0] if scenes else None

        early_cuts = sum(1 for scene in scenes if scene.start_time <= hook_window)
        pace = (intelligence.pace or "").lower()
        pace_boost = {"rapido": 0.25, "médio": 0.1, "medio": 0.1, "lento": 0.0}.get(pace, 0.05)

        cut_score = min(1.0, early_cuts / 3.0) if scenes else 0.35
        emotion_boost = 0.1 if intelligence.emotion and intelligence.emotion.lower() not in {"neutro", "neutral"} else 0.0
        score = round(min(1.0, 0.4 * cut_score + pace_boost + emotion_boost + (0.2 if first_scene else 0.1)), 3)

        hook_end = float(first_scene.end_time) if first_scene and first_scene.end_time <= hook_window + 1 else hook_window
        strength = "forte" if score >= 0.7 else "moderado" if score >= 0.45 else "fraco"

        tags = ["hook", f"hook_{strength}"]
        return PluginResult(
            name=self.meta.name,
            data={
                "hook_start": 0.0,
                "hook_end": round(hook_end, 2),
                "hook_score": score,
                "hook_strength": strength,
                "early_scene_cuts": early_cuts,
                "first_scene_index": first_scene.scene_index if first_scene else None,
                "suggested_trim": f"0-{hook_end:.1f}s",
            },
            tags=tags,
        )
