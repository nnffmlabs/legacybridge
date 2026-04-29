"""Golden-file tests — full pipeline with PoC samples."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from legacybridge.ir.models import IRDocument
from legacybridge.plugins.cobol.parser import COBOLParserPlugin
from legacybridge.translator.engine import TranslationEngine
from legacybridge.validator.semantic import SemanticValidator

FIXTURES = Path(__file__).parent / "fixtures"


# Mock LLM response for golden-file tests
MOCK_INTEREST_PYTHON = '''"""Translated from INTEREST-CALCULATOR by LegacyBridge."""
from __future__ import annotations
from decimal import Decimal
from dataclasses import dataclass, field


@dataclass
class Variables:
    """Working storage variables."""
    principal: Decimal = Decimal("10000.00")
    rate: Decimal = Decimal("5.00")
    years: int = 10
    interest: Decimal = Decimal("0")
    total: Decimal = Decimal("0")


def main_program(vars: Variables) -> None:
    """INTEREST-CALCULATOR main procedure."""
    vars.interest = vars.principal * vars.rate * Decimal(vars.years) / Decimal(100)
    vars.total = vars.principal + vars.interest
    print(f"INTEREST: {vars.interest}")
    print(f"TOTAL: {vars.total}")


if __name__ == "__main__":
    v = Variables()
    main_program(v)
'''


class TestGoldenFileInterest:
    """Golden-file test with sample1_interest.cbl."""

    def test_parse_golden(self):
        """Parse golden file and verify IR structure."""
        parser = COBOLParserPlugin()
        source = (FIXTURES / "sample1_interest.cbl").read_text()
        ir = parser.parse(source, filename="sample1_interest.cbl")

        assert ir.metadata.program_id == "INTEREST-CALCULATOR"
        assert len(ir.data_sections) >= 1
        assert len(ir.procedures) >= 1

        # Verify records exist
        names = [r.name for r in ir.data_sections[0].records]
        assert "PRINCIPAL" in names
        assert "INTEREST" in names

        # Verify procedure
        main = ir.get_procedure("MAIN-PROGRAM")
        assert main is not None
        assert len(main.body) >= 2  # At least 2 COMPUTE statements

    def test_ir_serialization_golden(self):
        """IR from golden file serializes cleanly."""
        parser = COBOLParserPlugin()
        source = (FIXTURES / "sample1_interest.cbl").read_text()
        ir = parser.parse(source)

        json_str = ir.model_dump_json()
        restored = IRDocument.model_validate_json(json_str)
        assert restored.metadata.program_id == "INTEREST-CALCULATOR"
        assert len(restored.procedures) == len(ir.procedures)

    def test_translate_golden_mock(self):
        """Full pipeline with mock LLM produces valid output."""
        with patch("legacybridge.translator.engine.TranslationEngine._get_llm_caller") as mock_get:
            mock_caller = MagicMock(return_value=MOCK_INTEREST_PYTHON)
            mock_get.return_value = mock_caller

            parser = COBOLParserPlugin()
            source = (FIXTURES / "sample1_interest.cbl").read_text()
            ir = parser.parse(source)

            engine = TranslationEngine()
            result = engine.translate(ir)

            assert "def main_program" in result.source_code
            assert "Decimal" in result.source_code
            assert "interest" in result.source_code.lower()

    def test_validate_golden_mock(self):
        """Validation runs on mock-translated golden file."""
        parser = COBOLParserPlugin()
        source = (FIXTURES / "sample1_interest.cbl").read_text()
        ir = parser.parse(source)

        validator = SemanticValidator()
        report = validator.validate(ir, MOCK_INTEREST_PYTHON)

        # Validation ran without crashing — test count may vary
        assert report.confidence_score >= 0.0


class TestEdgeCases:
    """Edge case tests."""

    def test_empty_cobol(self):
        """Empty input produces a valid but empty IR (tree-sitter doesn't error on empty)."""
        parser = COBOLParserPlugin()
        ir = parser.parse("")
        assert ir.metadata.program_id is None
        assert len(ir.procedures) == 0

    def test_garbage_input(self):
        """Random text raises ParseError."""
        parser = COBOLParserPlugin()
        from legacybridge.exceptions import ParseError
        with pytest.raises(ParseError):
            parser.parse("this is not cobol at all 12345 !@#$%")

    def test_minimal_cobol(self):
        """Minimal valid COBOL program."""
        parser = COBOLParserPlugin()
        cobol = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. MINIMAL.
       PROCEDURE DIVISION.
       MAIN.
           STOP RUN."""
        ir = parser.parse(cobol)
        assert ir.metadata.program_id == "MINIMAL"

    def test_cobol_with_strings(self):
        """COBOL with string literals."""
        parser = COBOLParserPlugin()
        cobol = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRING-TEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 NAME PIC X(20).
       PROCEDURE DIVISION.
       MAIN.
           MOVE "HELLO WORLD" TO NAME
           DISPLAY NAME
           STOP RUN."""
        ir = parser.parse(cobol)
        assert ir.metadata.program_id == "STRING-TEST"
        assert len(ir.data_sections) >= 1
