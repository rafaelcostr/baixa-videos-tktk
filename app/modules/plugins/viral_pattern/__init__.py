from __future__ import annotations

from app.modules.plugins.registry import register_plugin
from app.modules.plugins.viral_pattern.plugin import ViralPatternPlugin

register_plugin(ViralPatternPlugin())
