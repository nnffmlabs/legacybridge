from __future__ import annotations

from pathlib import Path

import pytest

from legacybridge.exceptions import ParseError
from legacybridge.ir.models import IRDocument
from legacybridge.plugins.cobol.parser import COBOLParserPlugin


def test_parse_valid_cobol(sample1_cobol: str) -> None:
    parser = COBOLParserPlugin()

    document = parser.parse(sample1_cobol, filename="sample1_interest.cbl")

    assert isinstance(document, IRDocument)
    assert document.metadata.program_id == "INTEREST-CALCULATOR"
    assert document.source_language == "cobol"
    assert document.source_file == "sample1_interest.cbl"


def test_parse_invalid_cobol() -> None:
    parser = COBOLParserPlugin()

    with pytest.raises(ParseError):
        parser.parse("this is not cobol", filename="bad.cbl")


def test_supported_extensions() -> None:
    parser = COBOLParserPlugin()

    assert parser.supported_extensions == [".cbl", ".cob", ".cpy"]


def test_detect_cobol_file() -> None:
    parser = COBOLParserPlugin()

    assert parser.detect(Path("sample1_interest.cbl")) is True
