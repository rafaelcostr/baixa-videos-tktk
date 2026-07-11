from __future__ import annotations

from app.modules.plugins.contracts import MediaPlugin, PluginMeta

_REGISTRY: dict[str, MediaPlugin] = {}


def register_plugin(plugin: MediaPlugin) -> MediaPlugin:
    _REGISTRY[plugin.meta.name] = plugin
    return plugin


def get_plugin(name: str) -> MediaPlugin | None:
    return _REGISTRY.get(name)


def list_plugins() -> list[MediaPlugin]:
    return list(_REGISTRY.values())


def list_enabled_plugins() -> list[MediaPlugin]:
    order = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}
    enabled = [plugin for plugin in _REGISTRY.values() if plugin.enabled()]
    return sorted(enabled, key=lambda p: (order.get(p.meta.priority, 9), p.meta.name))


def plugin_status() -> list[dict]:
    items: list[dict] = []
    for plugin in list_plugins():
        meta: PluginMeta = plugin.meta
        items.append(
            {
                "name": meta.name,
                "label": meta.label,
                "description": meta.description,
                "priority": meta.priority,
                "enabled": plugin.enabled(),
                "requires_deps": list(meta.requires_deps),
            }
        )
    return items
