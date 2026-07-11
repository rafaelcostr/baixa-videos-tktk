from __future__ import annotations

from app.config import settings
from app.modules.plugins.contracts import PluginContext, PluginMeta, PluginResult


class FaceClusteringPlugin:
    meta = PluginMeta(
        name="face_clustering",
        label="Clustering de Rostos",
        description="Agrupa rostos recorrentes. Requer face_recognition (LGPD — off por default).",
        priority="P3",
        requires_deps=("face_recognition",),
    )

    def enabled(self) -> bool:
        return settings.enable_face_clustering

    def analyze(self, ctx: PluginContext) -> PluginResult:
        try:
            import face_recognition  # noqa: F401
        except ImportError:
            return PluginResult(
                name=self.meta.name,
                ok=False,
                data={"faces": [], "clusters": 0},
                error="Dependência face_recognition não instalada",
            )

        return PluginResult(
            name=self.meta.name,
            ok=False,
            data={"faces": [], "clusters": 0, "status": "not_implemented"},
            error="Plugin preparado; implementação completa pendente (LGPD)",
        )
