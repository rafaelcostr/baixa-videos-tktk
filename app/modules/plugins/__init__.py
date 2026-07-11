from __future__ import annotations

# Carrega plugins builtin (registro via side-effect)
from app.modules.plugins import (  # noqa: E402, F401
    cinematic_style,
    face_clustering,
    hook_detection,
    logo_detection,
    motion_analysis,
    music_intelligence,
    viral_pattern,
)
from app.modules.plugins.contracts import MediaPlugin, PluginContext, PluginMeta, PluginResult
from app.modules.plugins.enrich import enrich_intelligence_with_plugins, plugin_extras_to_json
from app.modules.plugins.registry import (
    get_plugin,
    list_enabled_plugins,
    list_plugins,
    plugin_status,
    register_plugin,
)
from app.modules.plugins.runner import apply_plugins

__all__ = [
    "MediaPlugin",
    "PluginContext",
    "PluginMeta",
    "PluginResult",
    "apply_plugins",
    "enrich_intelligence_with_plugins",
    "get_plugin",
    "list_enabled_plugins",
    "list_plugins",
    "plugin_extras_to_json",
    "plugin_status",
    "register_plugin",
]
