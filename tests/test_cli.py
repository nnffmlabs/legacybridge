"""Tests for Phase 1e — CLI."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from legacybridge.cli import app
from legacybridge.translator.engine import TranslationEngine


runner = CliRunner()

FIXTURES = Path(__file__).parent / "fixtures"

MOCK_PYTHON_OUTPUT = '''"""Translated from INTEREST-CALCULATOR."""
from decimal import Decimal


def main_program():
    principal = Decimal("10000.00")
    rate = Decimal("5.00")
    years = 10
    interest = principal * rate * years / 100
    total = principal + interest
    print(f"INTEREST: {interest}")
    print(f"TOTAL: {total}")
'''


class TestTranslateCommand:
    def _mock_llm(self):
        """Create a mock that patches _get_llm_caller for CLI tests."""
        return patch.object(TranslationEngine, "_get_llm_caller", return_value=lambda prompt: MOCK_PYTHON_OUTPUT)

    def test_translate_stdout(self, tmp_path):
        """Test basic translation to stdout."""
        source = FIXTURES / "sample1_interest.cbl"
        with self._mock_llm():
            result = runner.invoke(app, ["translate", str(source), "--no-validate"])
        assert result.exit_code == 0

    def test_translate_to_file(self, tmp_path):
        """Test translation with output file."""
        source = FIXTURES / "sample1_interest.cbl"
        output = tmp_path / "output.py"
        with self._mock_llm():
            result = runner.invoke(app, ["translate", str(source), "-o", str(output), "--no-validate"])
        assert result.exit_code == 0
        assert output.exists()
        content = output.read_text()
        assert len(content) > 0

    def test_translate_dry_run(self):
        """Test --dry-run shows IR as JSON."""
        source = FIXTURES / "sample1_interest.cbl"
        result = runner.invoke(app, ["translate", str(source), "--dry-run"])
        assert result.exit_code == 0
        assert "INTEREST-CALCULATOR" in result.output

    def test_translate_nonexistent_file(self):
        """Test error for missing file."""
        result = runner.invoke(app, ["translate", "/nonexistent/file.cbl"])
        assert result.exit_code != 0

    def test_translate_verbose(self):
        """Test verbose output."""
        source = FIXTURES / "sample1_interest.cbl"
        with self._mock_llm():
            result = runner.invoke(app, ["translate", str(source), "--no-validate", "-v"])
        assert result.exit_code == 0


class TestInspectCommand:
    def test_inspect_summary(self):
        """Test inspect command with default format."""
        source = FIXTURES / "sample1_interest.cbl"
        result = runner.invoke(app, ["inspect", str(source)])
        assert result.exit_code == 0
        assert "INTEREST-CALCULATOR" in result.output

    def test_inspect_json(self):
        """Test inspect with JSON output."""
        source = FIXTURES / "sample1_interest.cbl"
        result = runner.invoke(app, ["inspect", str(source), "-f", "json"])
        assert result.exit_code == 0
        assert "INTEREST-CALCULATOR" in result.output

    def test_inspect_nonexistent(self):
        """Test inspect with missing file."""
        result = runner.invoke(app, ["inspect", "/nonexistent.cbl"])
        assert result.exit_code != 0


class TestValidateCommand:
    def test_validate(self, tmp_path):
        """Test validate command."""
        source = FIXTURES / "sample1_interest.cbl"
        translated = tmp_path / "output.py"
        translated.write_text("# Translated code\ndef main_program(): pass\n")
        result = runner.invoke(app, ["validate", str(source), str(translated)])
        # Will likely have validation issues but shouldn't crash
        assert result.exit_code in (0, 2)


class TestConfigCommand:
    def test_config_list(self):
        """Test config --list."""
        result = runner.invoke(app, ["config", "--list"])
        assert result.exit_code == 0
        assert "llm_model" in result.output

    def test_config_get(self):
        """Test config --get."""
        result = runner.invoke(app, ["config", "--get", "llm_model"])
        assert result.exit_code == 0

    def test_config_get_unknown(self):
        """Test config --get with unknown key."""
        result = runner.invoke(app, ["config", "--get", "nonexistent"])
        assert result.exit_code == 1


class TestHelp:
    def test_main_help(self):
        """Test --help."""
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "translate" in result.output
        assert "validate" in result.output
        assert "inspect" in result.output

    def test_translate_help(self):
        """Test translate --help."""
        result = runner.invoke(app, ["translate", "--help"])
        assert result.exit_code == 0
        assert "source" in result.output.lower()
