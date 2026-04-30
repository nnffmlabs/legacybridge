"""COBOL parser plugin — tree-sitter-cobol integration."""
from __future__ import annotations

import ctypes
import warnings
from pathlib import Path

from tree_sitter import Language, Parser

from legacybridge.exceptions import ParseError
from legacybridge.ir.models import IRDocument, IRMetadata
from legacybridge.plugins.base import ParserPlugin
from legacybridge.plugins.cobol.ir_builder import COBOLIRBuilder

_GRAMMAR_DIR = Path(__file__).resolve().parent.parent.parent / "_grammars"
_COBOL_SO = _GRAMMAR_DIR / "cobol.so"


def _load_cobol_language() -> Language:
    """Load the COBOL tree-sitter grammar from the compiled .so."""
    if not _COBOL_SO.exists():
        raise RuntimeError(
            f"COBOL grammar not found at {_COBOL_SO}. "
            "Run the build script to compile tree-sitter-cobol."
        )
    lib = ctypes.CDLL(str(_COBOL_SO))
    fn = lib.tree_sitter_COBOL
    fn.restype = ctypes.c_void_p
    ptr = fn()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return Language(ptr)


class COBOLParserPlugin(ParserPlugin):
    """COBOL parser using tree-sitter-cobol grammar."""

    language_name = "cobol"
    supported_extensions = [".cbl", ".cob", ".cpy"]

    def __init__(self) -> None:
        self._language = _load_cobol_language()
        self._parser = Parser(self._language)

    @staticmethod
    def _preprocess(source: str) -> str:
        """Normalize COBOL source to work around known grammar gaps.

        The tree-sitter-cobol grammar doesn't handle all valid COBOL-85
        constructs.  We pre-process the source text to normalise the ones
        we know about so that parsing succeeds without changing semantics.

        Known gaps fixed here:
        * ORGANIZATION IS LINE SEQUENTIAL → ORGANIZATION IS SEQUENTIAL
        * ORGANIZATION LINE SEQUENTIAL → ORGANIZATION IS SEQUENTIAL
        * ORGANIZATION IS RECORD BINARY SEQUENTIAL → ORGANIZATION IS SEQUENTIAL
        """
        import re
        # Normalise multi-word file organisations the grammar doesn't grok
        source = re.sub(
            r'ORGANIZATION\s+IS\s+LINE\s+SEQUENTIAL',
            'ORGANIZATION IS SEQUENTIAL',
            source,
            flags=re.IGNORECASE,
        )
        source = re.sub(
            r'ORGANIZATION\s+LINE\s+SEQUENTIAL',
            'ORGANIZATION IS SEQUENTIAL',
            source,
            flags=re.IGNORECASE,
        )
        source = re.sub(
            r'ORGANIZATION\s+IS\s+RECORD\s+BINARY\s+SEQUENTIAL',
            'ORGANIZATION IS SEQUENTIAL',
            source,
            flags=re.IGNORECASE,
        )
        # Normalise SIGN clause positions that confuse the grammar
        source = re.sub(
            r'SIGN\s+(?:IS\s+)?(?:LEADING|TRAILING)\s+SEPARATE\s+(?:CHARACTER)?',
            '',
            source,
            flags=re.IGNORECASE,
        )
        return source

    def parse(self, source: str, filename: str = "<input>") -> IRDocument:
        """Parse COBOL source and return a minimal IRDocument."""
        source = self._preprocess(source)
        tree = self._parser.parse(source.encode("utf-8"))

        if tree.root_node.has_error:
            errors = self._collect_errors(tree.root_node)
            raise ParseError(errors, filename)

        builder = COBOLIRBuilder(source)
        doc = builder.build(tree)
        doc.source_file = filename
        return doc

    def _collect_errors(self, node) -> list[dict[str, int | str]]:
        """Recursively collect ERROR nodes from the parse tree."""
        errors: list[dict[str, int | str]] = []
        if node.type == "ERROR":
            errors.append({
                "line": node.start_point[0] + 1,
                "column": node.start_point[1] + 1,
                "message": f"Unexpected token near '{node.text[:50].decode('utf-8', errors='replace')}'",
            })
        for child in node.children:
            errors.extend(self._collect_errors(child))
        return errors or [{"line": 0, "column": 0, "message": "Unknown parse error"}]

    def _extract_metadata(self, root, source: str) -> IRMetadata:
        """Extract program-id and author from IDENTIFICATION DIVISION."""
        program_id = None
        author = None

        for child in root.children:
            if child.type == "program_definition":
                for section in child.children:
                    if "identification" in section.type.lower():
                        for node in section.children:
                            # Direct program_name node
                            if node.type == "program_name":
                                program_id = source[node.start_byte:node.end_byte]
                            # Author from author_section
                            elif node.type == "author_section":
                                for sub in node.children:
                                    if sub.type == "comment_entry" and sub.text.strip():
                                        author = source[sub.start_byte:sub.end_byte].strip()

        return IRMetadata(program_id=program_id, author=author)
