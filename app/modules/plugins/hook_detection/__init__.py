from __future__ import annotations

from app.modules.plugins.hook_detection.plugin import HookDetectionPlugin
from app.modules.plugins.registry import register_plugin

register_plugin(HookDetectionPlugin())
