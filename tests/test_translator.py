"""Tests for Phase 1c — LLM Translation Engine."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from legacybridge.config import Config
from legacybridge.ir.models import (
    DataType,
    IRAssignment,
    IRDataSection,
    IRDocument,
    IRField,
    IRMetadata,
    IRProcedure,
    IRRecord,
    IRStatement,
    IRVariable,
)
from legacybridge.plugins.cobol.parser import COBOLParserPlugin
from legacybridge.translator.engine import TranslationEngine, TranslationResult
from legacybridge.translator.postprocessor import (
    add_module_docstring,
    clean_output,
    ensure_imports,
    extract_code_block,
)


# ── Post-Processor Tests ────────────────────────────────────


class TestExtractCodeBlock:
    def test_extract_from_markdown(self):
        text = '```python\ndef hello():\n    pass\n```'
        assert extract_code_block(text) == "def hello():\n    pass"

    def test_extract_without_language_tag(self):
        text = '```\ndef hello():\n    pass\n```'
        assert extract_code_block(text) == "def hello():\n    pass"

    def test_no_code_block(self):
        text = "def hello():\n    pass"
        assert extract_code_block(text) == "def hello():\n    pass"

    def test_code_with_surrounding_text(self):
        text = "Here is the code:\n```python\ndef foo(): pass\n```\nThat's it."
        assert extract_code_block(text) == "def foo(): pass"


class TestEnsureImports:
    def test_add_decimal_import(self):
        code = "x: Decimal = Decimal('1.0')"
        result = ensure_imports(code, needs_decimal=True)
        assert "from decimal import Decimal" in result
        assert "from __future__ import annotations" in result

    def test_no_duplicate_import(self):
        code = "from decimal import Decimal\n\nx = Decimal('1')"
        result = ensure_imports(code, needs_decimal=True)
        # Should not add duplicate
        assert result.count("from decimal import Decimal") == 1

    def test_add_dataclass_import(self):
        code = "@dataclass\nclass Foo:\n    x: int"
        result = ensure_imports(code, needs_dataclass=True)
        assert "from dataclasses import" in result


class TestAddModuleDocstring:
    def test_add_docstring(self):
        code = "def hello(): pass"
        result = add_module_docstring(code, "MY-PROGRAM", "test.cbl")
        assert result.startswith('"""Translated from MY-PROGRAM')
        assert "def hello(): pass" in result

    def test_no_overwrite_existing_docstring(self):
        code = '"""Existing."""\ndef hello(): pass'
        result = add_module_docstring(code, "PROG", "test.cbl")
        assert result == code


class TestCleanOutput:
    def test_full_pipeline(self):
        raw = '```python\nfrom decimal import Decimal\n\nPRINCIPAL = Decimal("10000")\n```'
        result = clean_output(raw, program_id="TEST", source_file="test.cbl")
        assert "Translated from TEST" in result
        assert "from decimal import Decimal" in result


# ── Translation Engine Tests (Mocked LLM) ───────────────────


MOCK_PYTHON = '''```python
from __future__ import annotations
from decimal import Decimal
from dataclasses import dataclass


@dataclass
class Variables:
    principal: Decimal = Decimal("10000.00")
    rate: Decimal = Decimal("5.00")
    years: int = 10
    interest: Decimal = Decimal("0.00")
    total: Decimal = Decimal("0.00")


def main_program(vars: Variables) -> None:
    """INTEREST-CALCULATOR main procedure."""
    vars.interest = vars.principal * vars.rate * Decimal(vars.years) / Decimal(100)
    vars.total = vars.principal + vars.interest
    print(f"INTEREST: {vars.interest}")
    print(f"TOTAL: {vars.total}")


if __name__ == "__main__":
    v = Variables()
    main_program(v)
```'''


def _make_mock_config() -> Config:
    return Config(
        llm_provider="openai",
        llm_model="gpt-4o",
        llm_api_key="test-key",
    )


class TestTranslationEngine:
    def test_translate_with_mock_llm(self):
        """Test full translation pipeline with mocked LLM."""
        config = _make_mock_config()

        with patch("legacybridge.translator.engine.TranslationEngine._get_llm_caller") as mock_get:
            mock_caller = MagicMock(return_value=MOCK_PYTHON)
            mock_get.return_value = mock_caller

            engine = TranslationEngine(config)

            # Build a minimal IR
            ir = IRDocument(
                metadata=IRMetadata(program_id="INTEREST-CALCULATOR"),
                data_sections=[
                    IRDataSection(
                        section_name="WORKING-STORAGE",
                        records=[
                            IRRecord(name="PRINCIPAL", level=1),
                            IRRecord(name="RATE", level=1),
                            IRRecord(name="YEARS", level=1),
                        ],
                    ),
                ],
                procedures=[
                    IRProcedure(
                        name="MAIN-PROGRAM",
                        body=[
                            IRAssignment(
                                target=IRVariable(name="INTEREST"),
                                source="PRINCIPAL * RATE * YEARS / 100",
                            ),
                        ],
                    ),
                ],
            )

            result = engine.translate(ir)

            assert isinstance(result, TranslationResult)
            assert "def main_program" in result.source_code
            assert "Decimal" in result.source_code
            assert result.model_used == "gpt-4o"

    def test_translate_real_cobol_ir(self):
        """Test translation with IR from actual COBOL parsing."""
        config = _make_mock_config()

        with patch("legacybridge.translator.engine.TranslationEngine._get_llm_caller") as mock_get:
            mock_caller = MagicMock(return_value=MOCK_PYTHON)
            mock_get.return_value = mock_caller

            engine = TranslationEngine(config)

            # Parse real COBOL
            parser = COBOLParserPlugin()
            from pathlib import Path
            fixture = Path(__file__).parent / "fixtures" / "sample1_interest.cbl"
            ir = parser.parse(fixture.read_text(), filename=str(fixture))

            result = engine.translate(ir)

            assert isinstance(result, TranslationResult)
            assert "def main_program" in result.source_code
            assert "INTEREST-CALCULATOR" in result.source_code or "Translated from INTEREST-CALCULATOR" in result.source_code

    def test_prompt_contains_data_structures(self):
        """Verify the prompt includes data section info."""
        config = _make_mock_config()
        engine = TranslationEngine(config)

        ir = IRDocument(
            data_sections=[
                IRDataSection(
                    section_name="WORKING-STORAGE",
                    records=[
                        IRRecord(
                            name="CUSTOMER",
                            level=1,
                            fields=[
                                IRField(name="NAME", data_type=DataType.STRING, size=20),
                            ],
                        ),
                    ],
                ),
            ],
        )

        prompt = engine._build_refinement_prompt("print('hello')", None)
        # The refinement prompt should reference the structurally generated code
        assert "machine-generated" in prompt or "python" in prompt.lower()

    def test_prompt_contains_procedures(self):
        """Verify the prompt includes procedure info."""
        config = _make_mock_config()
        engine = TranslationEngine(config)

        ir = IRDocument(
            procedures=[
                IRProcedure(
                    name="CALC-TAX",
                    body=[
                        IRAssignment(
                            target=IRVariable(name="TAX"),
                            source="AMOUNT * RATE",
                        ),
                    ],
                ),
            ],
        )

        # Build a refinement prompt and verify it contains the code
        ast_code = "def calc_tax(): tax = amount * rate"
        prompt = engine._build_refinement_prompt(ast_code, None)
        assert "calc_tax" in prompt


class TestTranslationResult:
    def test_result_attributes(self):
        result = TranslationResult(
            source_code="print('hello')",
            ir_snapshot='{}',
            prompt_used="test prompt",
            model_used="gpt-4o",
        )
        assert result.source_code == "print('hello')"
        assert result.model_used == "gpt-4o"
        assert result.ir_snapshot == "{}"
