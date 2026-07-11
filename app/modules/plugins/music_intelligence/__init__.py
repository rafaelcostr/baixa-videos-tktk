from __future__ import annotations

from app.modules.plugins.music_intelligence.plugin import MusicIntelligencePlugin
from app.modules.plugins.registry import register_plugin

register_plugin(MusicIntelligencePlugin())
