"""Post-processing of LLM-generated Python code."""
from __future__ import annotations

import re


def extract_code_block(text: str) -> str:
    """Extract code from ```python ... ``` blocks."""
    match = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    return match.group(1).strip() if match else text.strip()


def ensure_imports(code: str, needs_decimal: bool = False,
                   needs_dataclass: bool = False,
                   needs_pathlib: bool = False) -> str:
    """Ensure required imports are present in the code."""
    existing = "\n".join(
        line for line in code.split("\n")
        if line.startswith("import ") or line.startswith("from ")
    )

    needed: list[str] = ["from __future__ import annotations"]

    if needs_decimal and "Decimal" in code and "from decimal import" not in existing:
        needed.append("from decimal import Decimal")
    if needs_dataclass and "dataclass" in code and "from dataclasses import" not in existing:
        needed.append("from dataclasses import dataclass, field")
    if needs_pathlib and "Path" in code and "from pathlib import" not in existing:
        needed.append("from pathlib import Path")

    # Only add imports that aren't already there
    new_imports = [imp for imp in needed if imp.split()[-1] not in existing]

    if new_imports:
        return "\n".join(new_imports) + "\n\n" + code
    return code


def add_module_docstring(code: str, program_id: str | None, source_file: str) -> str:
    """Add module docstring with source info."""
    if code.startswith('"""') or code.startswith("'''"):
        return code

    name = program_id or source_file
    docstring = f'"""Translated from {name} by LegacyBridge."""\n'
    return docstring + code


def clean_output(raw_code: str, program_id: str | None = None,
                 source_file: str = "<input>") -> str:
    """Full post-processing pipeline."""
    code = extract_code_block(raw_code)
    code = ensure_imports(
        code,
        needs_decimal=True,
        needs_dataclass=True,
        needs_pathlib=True,
    )
    code = add_module_docstring(code, program_id, source_file)
    return code
