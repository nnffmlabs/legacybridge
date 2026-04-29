"""Tests for Phase 1d — Semantic Validator."""
from __future__ import annotations

import pytest

from legacybridge.ir.models import (
    IRAssignment,
    IRCondition,
    IRDataSection,
    IRDocument,
    IRField,
    IRMetadata,
    IRProcedure,
    IRRecord,
    IRStatement,
    IRVariable,
)
from legacybridge.validator.semantic import SemanticValidator, ValidationReport
from legacybridge.validator.test_generator import TestGenerator
from legacybridge.validator.runner import TestRunner, TestRunResult


# ── Test Generator ──────────────────────────────────────────


class TestTestGenerator:
    def setup_method(self):
        self.gen = TestGenerator()

    def test_generates_imports(self):
        ir = IRDocument()
        code = self.gen.generate(ir, "# translated code")
        assert "from __future__ import annotations" in code
        assert "import pytest" in code
        assert "from decimal import Decimal" in code

    def test_includes_translated_code(self):
        ir = IRDocument()
        code = self.gen.generate(ir, "def hello(): pass")
        assert "def hello(): pass" in code

    def test_generates_procedure_test(self):
        ir = IRDocument(
            procedures=[
                IRProcedure(
                    name="CALC-INTEREST",
                    body=[
                        IRAssignment(
                            target=IRVariable(name="RESULT"),
                            source="AMOUNT * RATE / 100",
                        ),
                    ],
                ),
            ],
        )
        code = self.gen.generate(ir, "# code")
        assert "test_calc_interest_arithmetic" in code
        assert "RESULT" in code

    def test_generates_condition_test(self):
        ir = IRDocument(
            procedures=[
                IRProcedure(
                    name="CHECK-VALUE",
                    body=[
                        IRCondition(
                            expression="X > 5",
                            then_body=[],
                            else_body=[],
                        ),
                    ],
                ),
            ],
        )
        code = self.gen.generate(ir, "# code")
        assert "test_check_value_conditions" in code

    def test_generates_record_test(self):
        ir = IRDocument(
            data_sections=[
                IRDataSection(
                    section_name="WORKING-STORAGE",
                    records=[
                        IRRecord(name="CUSTOMER", level=1),
                    ],
                ),
            ],
        )
        code = self.gen.generate(ir, "# code")
        assert "test_customer_definition" in code

    def test_generates_smoke_test_for_empty_program(self):
        ir = IRDocument()
        code = self.gen.generate(ir, "# code")
        assert "test_smoke" in code

    def test_py_func_name(self):
        assert TestGenerator._py_func_name("CALC-TAX") == "calc_tax"
        assert TestGenerator._py_func_name("MAIN-PROGRAM") == "main_program"

    def test_py_class_name(self):
        assert TestGenerator._py_class_name("CALC-TAX") == "CalcTax"


# ── Test Runner ─────────────────────────────────────────────


class TestTestRunner:
    def test_run_passing_tests(self):
        runner = TestRunner()
        code = '''
def test_addition():
    assert 1 + 1 == 2

def test_string():
    assert "hello".upper() == "HELLO"
'''
        result = runner.run(code, timeout=10)
        assert result.total == 2
        assert result.passed == 2
        assert result.failed == 0
        assert result.success
        assert result.confidence_score == 1.0

    def test_run_failing_tests(self):
        runner = TestRunner()
        code = '''
def test_will_fail():
    assert 1 == 2
'''
        result = runner.run(code, timeout=10)
        assert result.total == 1
        assert result.failed == 1
        assert not result.success
        assert result.confidence_score == 0.0

    def test_run_syntax_error(self):
        runner = TestRunner()
        code = "this is not valid python"
        result = runner.run(code, timeout=10)
        # Should handle gracefully
        assert result is not None

    def test_confidence_score_partial(self):
        result = TestRunResult(
            total=4, passed=3, failed=1, errors=[],
            output="", return_code=1,
        )
        assert result.confidence_score == 0.75


# ── Semantic Validator ──────────────────────────────────────


class TestSemanticValidator:
    def test_validate_with_procedures(self):
        validator = SemanticValidator()
        ir = IRDocument(
            procedures=[
                IRProcedure(
                    name="CALC",
                    body=[
                        IRAssignment(
                            target=IRVariable(name="X"),
                            source="1 + 2",
                        ),
                    ],
                ),
            ],
        )
        # Simple translated code that the generated tests can reference
        translated = '''
def calc():
    x = 1 + 2
    return x
'''
        report = validator.validate(ir, translated)
        assert isinstance(report, ValidationReport)
        assert report.total_tests >= 1
        assert report.confidence_score >= 0.0

    def test_validate_empty_program(self):
        validator = SemanticValidator()
        ir = IRDocument()
        report = validator.validate(ir, "pass")
        assert isinstance(report, ValidationReport)
        assert report.test_code  # Should have generated test code

    def test_report_summary(self):
        report = ValidationReport(
            total_tests=5, passed=4, failed=1,
            errors=["test_x failed"],
            confidence_score=0.8,
            test_code="def test_x(): pass",
            run_output="...",
        )
        assert "4/5" in report.summary()
        assert "80%" in report.summary()
        assert not report.is_passing  # has failures

    def test_report_passing(self):
        report = ValidationReport(
            total_tests=3, passed=3, failed=0,
            errors=[],
            confidence_score=1.0,
            test_code="",
            run_output="",
        )
        assert report.is_passing
        assert "✅" in report.summary()
