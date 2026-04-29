"""Test runner — executes generated pytest suites."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


class TestRunResult:
    """Result of running a generated test suite. (Not a pytest test class.)"""
    __test__ = False  # Tell pytest to skip this

    def __init__(
        self,
        total: int,
        passed: int,
        failed: int,
        errors: list[str],
        output: str,
        return_code: int,
    ) -> None:
        self.total = total
        self.passed = passed
        self.failed = failed
        self.errors = errors
        self.output = output
        self.return_code = return_code

    @property
    def success(self) -> bool:
        return self.return_code == 0 and self.failed == 0

    @property
    def confidence_score(self) -> float:
        """Confidence score 0.0–1.0 based on pass rate."""
        if self.total == 0:
            return 0.0
        return self.passed / self.total


class TestRunner:
    """Run generated pytest test suites."""

    def run(self, test_code: str, timeout: int = 30) -> TestRunResult:
        """Run a test suite and return results."""
        with tempfile.TemporaryDirectory(prefix="legacybridge_") as tmpdir:
            test_file = Path(tmpdir) / "test_generated.py"
            test_file.write_text(test_code)

            try:
                result = subprocess.run(
                    ["python3", "-m", "pytest", str(test_file), "-v", "--tb=short", "-q",
                     "--override-ini=python_files=test_generated.py"],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd=tmpdir,
                    env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"},
                )
            except subprocess.TimeoutExpired:
                return TestRunResult(
                    total=0, passed=0, failed=0,
                    errors=["Test execution timed out"],
                    output="", return_code=124,
                )

            output = result.stdout + result.stderr
            total, passed, failed, errors = self._parse_output(output, result.returncode)

            return TestRunResult(
                total=total,
                passed=passed,
                failed=failed,
                errors=errors,
                output=output,
                return_code=result.returncode,
            )

    def _parse_output(self, output: str, return_code: int) -> tuple[int, int, int, list[str]]:
        """Parse pytest output for results."""
        passed = 0
        failed = 0
        errors: list[str] = []

        for line in output.split("\n"):
            line = line.strip()
            # Match pytest summary line: "2 passed in 0.01s" or "1 failed, 2 passed in 0.01s"
            # Pattern: X passed | X failed | X error
            import re
            m = re.search(r'(\d+)\s+passed', line)
            if m:
                passed = int(m.group(1))
            m = re.search(r'(\d+)\s+failed', line)
            if m:
                failed = int(m.group(1))
            m = re.search(r'(\d+)\s+error', line)
            if m:
                errors.append(f"{m.group(1)} errors")

            if line.startswith("FAILED"):
                errors.append(line)

        total = passed + failed
        return total, passed, failed, errors
