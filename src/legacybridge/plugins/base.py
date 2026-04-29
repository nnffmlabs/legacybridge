from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from legacybridge.ir.models import IRDocument


class ParserPlugin(ABC):
    @property
    @abstractmethod
    def language_name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def supported_extensions(self) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def parse(self, source: str, filename: str = "<input>") -> IRDocument:
        raise NotImplementedError

    def detect(self, filepath: Path) -> bool:
        return filepath.suffix.lower() in self.supported_extensions
