from __future__ import annotations

from app.modules.plugins.cinematic_style.plugin import CinematicStylePlugin
from app.modules.plugins.registry import register_plugin

register_plugin(CinematicStylePlugin())
