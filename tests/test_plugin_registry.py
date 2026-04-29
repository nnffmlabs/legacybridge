from __future__ import annotations

from pathlib import Path

import pytest

from legacybridge.ir.models import IRDocument
from legacybridge.plugins.base import ParserPlugin
from legacybridge.plugins.registry import PluginRegistry


class MockPlugin(ParserPlugin):
    def __init__(self, language_name: str, supported_extensions: list[str]) -> None:
        self._language_name = language_name
        self._supported_extensions = supported_extensions

    @property
    def language_name(self) -> str:
        return self._language_name

    @property
    def supported_extensions(self) -> list[str]:
        return self._supported_extensions

    def parse(self, source: str, filename: str = "<input>") -> IRDocument:
        return IRDocument(source_language=self.language_name, source_file=filename)


def test_register_and_get_plugin() -> None:
    registry = PluginRegistry()
    plugin = MockPlugin("mock", [".mock"])

    registry.register(plugin)

    assert registry.get("mock") is plugin


def test_list_plugins() -> None:
    registry = PluginRegistry()
    registry.register(MockPlugin("alpha", [".a"]))
    registry.register(MockPlugin("beta", [".b"]))

    assert sorted(registry.list_plugins()) == ["alpha", "beta"]


def test_get_unknown_raises() -> None:
    registry = PluginRegistry()

    with pytest.raises(KeyError):
        registry.get("unknown")


def test_detect_by_extension() -> None:
    registry = PluginRegistry()
    plugin = MockPlugin("cobol", [".cbl"])
    registry.register(plugin)

    assert registry.detect(Path("interest.cbl")) is plugin


def test_detect_unknown_extension() -> None:
    registry = PluginRegistry()
    registry.register(MockPlugin("cobol", [".cbl"]))

    with pytest.raises(KeyError):
        registry.detect(Path("program.xyz"))
