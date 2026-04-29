from __future__ import annotations

from pathlib import Path

from legacybridge.plugins.base import ParserPlugin


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, ParserPlugin] = {}

    def register(self, plugin: ParserPlugin) -> None:
        self._plugins[plugin.language_name.lower()] = plugin

    def get(self, language: str) -> ParserPlugin:
        key = language.lower()
        if key not in self._plugins:
            raise KeyError(f"No parser plugin registered for language: {language}")
        return self._plugins[key]

    def detect(self, filepath: Path) -> ParserPlugin:
        for plugin in self._plugins.values():
            if plugin.detect(filepath):
                return plugin
        raise KeyError(f"No parser plugin found for file extension: {filepath.suffix}")

    def list_plugins(self) -> list[str]:
        return list(self._plugins.keys())
