"""Translation pipeline — orchestrates parse → translate → validate."""
from __future__ import annotations

from pathlib import Path

from legacybridge.config import Config
from legacybridge.ir.models import IRDocument
from legacybridge.plugins.registry import PluginRegistry
from legacybridge.translator.engine import TranslationEngine, TranslationResult
from legacybridge.validator.semantic import SemanticValidator, ValidationReport


class PipelineResult:
    """Complete result of a pipeline run."""

    def __init__(
        self,
        ir: IRDocument,
        translation: TranslationResult,
        validation: ValidationReport | None,
    ) -> None:
        self.ir = ir
        self.translation = translation
        self.validation = validation


class TranslationPipeline:
    """Full translation pipeline: Parse → Translate → Validate."""

    def __init__(self, config: Config | None = None, registry: PluginRegistry | None = None) -> None:
        self.config = config or Config.load()
        self.registry = registry or PluginRegistry()
        self.engine = TranslationEngine(self.config)
        self.validator = SemanticValidator(timeout=self.config.validation_timeout)

    def run(
        self,
        source: Path | str,
        validate: bool = True,
    ) -> PipelineResult:
        """Run the full pipeline."""
        if isinstance(source, str):
            source = Path(source)

        # Detect and parse
        plugin = self.registry.detect(source)
        source_text = source.read_text(encoding="utf-8")
        ir = plugin.parse(source_text, filename=str(source))

        # Translate
        translation = self.engine.translate(ir)

        # Validate
        validation = None
        if validate and self.config.auto_validate:
            validation = self.validator.validate(ir, translation.source_code)

        return PipelineResult(
            ir=ir,
            translation=translation,
            validation=validation,
        )
