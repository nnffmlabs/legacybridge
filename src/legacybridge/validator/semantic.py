"""Semantic validator — orchestrates test generation and execution."""
from __future__ import annotations

from legacybridge.ir.models import IRDocument
from legacybridge.validator.runner import TestRunResult, TestRunner
from legacybridge.validator.test_generator import TestGenerator


class ValidationReport:
    """Report from semantic validation."""

    def __init__(
        self,
        total_tests: int,
        passed: int,
        failed: int,
        errors: list[str],
        confidence_score: float,
        test_code: str,
        run_output: str,
    ) -> None:
        self.total_tests = total_tests
        self.passed = passed
        self.failed = failed
        self.errors = errors
        self.confidence_score = confidence_score
        self.test_code = test_code
        self.run_output = run_output

    @property
    def is_passing(self) -> bool:
        return self.failed == 0 and self.total_tests > 0

    def summary(self) -> str:
        status = "✅ PASS" if self.is_passing else "❌ FAIL"
        return (
            f"{status} — {self.passed}/{self.total_tests} tests passed "
            f"(confidence: {self.confidence_score:.0%})"
        )


class SemanticValidator:
    """Generate and run tests to validate a COBOL → Python translation."""

    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout
        self.generator = TestGenerator()
        self.runner = TestRunner()

    def validate(self, ir: IRDocument, translated_code: str) -> ValidationReport:
        """Full validation pipeline: generate tests → run → report."""
        # Generate test code
        test_code = self.generator.generate(ir, translated_code)

        # Run tests
        result = self.runner.run(test_code, timeout=self.timeout)

        return ValidationReport(
            total_tests=result.total,
            passed=result.passed,
            failed=result.failed,
            errors=result.errors,
            confidence_score=result.confidence_score,
            test_code=test_code,
            run_output=result.output,
        )
