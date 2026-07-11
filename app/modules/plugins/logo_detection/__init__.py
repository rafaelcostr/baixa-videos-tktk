from __future__ import annotations

from app.modules.plugins.logo_detection.plugin import LogoDetectionPlugin
from app.modules.plugins.registry import register_plugin

register_plugin(LogoDetectionPlugin())
