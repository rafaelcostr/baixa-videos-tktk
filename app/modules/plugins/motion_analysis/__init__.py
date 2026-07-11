from __future__ import annotations

from app.modules.plugins.motion_analysis.plugin import MotionAnalysisPlugin
from app.modules.plugins.registry import register_plugin

register_plugin(MotionAnalysisPlugin())
