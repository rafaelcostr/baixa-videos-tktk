from __future__ import annotations

from app.modules.plugins.face_clustering.plugin import FaceClusteringPlugin
from app.modules.plugins.registry import register_plugin

register_plugin(FaceClusteringPlugin())
