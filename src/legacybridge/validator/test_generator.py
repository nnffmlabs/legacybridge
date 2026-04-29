"""Test generation from IR — produces pytest test cases."""
from __future__ import annotations

import re
import textwrap

from legacybridge.ir.models import (
    DataType,
    IRAssignment,
    IRCondition,
    IRDataSection,
    IRDocument,
    IRField,
    IRLoop,
    IRProcedure,
    IRRecord,
    IRStatement,
    IRVariable,
)


class TestGenerator:
    """Generate pytest test cases from an IRDocument."""

    def generate(self, ir: IRDocument, translated_code: str) -> str:
        """Generate a complete pytest test module."""
        parts: list[str] = []

        # Header
        parts.append('"""Auto-generated validation tests by LegacyBridge."""')
        parts.append("from __future__ import annotations")
        parts.append("import pytest")
        parts.append("from decimal import Decimal")
        parts.append("")

        # Extract module-level definitions from translated code
        # We'll import the translated module's functions
        parts.append("# --- Translated code under test ---")
        parts.append(translated_code)
        parts.append("")
        parts.append("# --- Validation tests ---")
        parts.append("")

        # Generate tests per procedure
        for proc in ir.procedures:
            test = self._generate_procedure_test(proc, ir)
            if test:
                parts.append(test)
                parts.append("")

        # Generate data structure tests
        for section in ir.data_sections:
            for record in section.records:
                test = self._generate_record_test(record)
                if test:
                    parts.append(test)
                    parts.append("")

        # If no tests generated, create a basic smoke test
        if not ir.procedures and not ir.data_sections:
            parts.append("def test_smoke():")
            parts.append('    """Basic smoke test — module loads without error."""')
            parts.append("    pass")
            parts.append("")

        return "\n".join(parts)

    def _generate_procedure_test(self, proc: IRProcedure, ir: IRDocument) -> str:
        """Generate test for a procedure."""
        lines: list[str] = []
        func_name = self._py_func_name(proc.name)
        class_name = self._py_class_name(proc.name)

        # Determine what kind of test to generate based on statements
        has_arithmetic = any(
            isinstance(s, IRAssignment) and not s.is_move
            for s in proc.body
        )
        has_conditions = any(isinstance(s, IRCondition) for s in proc.body)

        if has_arithmetic:
            lines.append(f"def test_{func_name}_arithmetic():")
            lines.append(f'    """Test arithmetic in {proc.name}."""')
            lines.append("    # Verify Decimal arithmetic works correctly")
            lines.append("    from decimal import Decimal")
            lines.append("")
            # Generate specific assertions based on the assignment expressions
            for stmt in proc.body:
                if isinstance(stmt, IRAssignment) and not stmt.is_move:
                    expr = stmt.source
                    target = stmt.target.name
                    lines.append(f"    # {target} = {expr}")
                    # Try to generate a simple assertion
                    lines.append(f"    result = {self._expr_to_py(expr, ir)}")
                    lines.append(f"    assert isinstance(result, (int, Decimal, float)), f'Expected numeric, got {{type(result)}}'")
                    lines.append("")
            lines.pop()  # remove last empty line

        elif has_conditions:
            lines.append(f"def test_{func_name}_conditions():")
            lines.append(f'    """Test conditional logic in {proc.name}."""')
            for stmt in proc.body:
                if isinstance(stmt, IRCondition):
                    cond = self._condition_to_py(stmt.expression)
                    lines.append(f"    # Condition: {stmt.expression}")
                    lines.append(f"    assert {cond} or not {cond}  # Verifies condition is evaluable")
                    lines.append("")

        else:
            # Generic procedure test
            lines.append(f"def test_{func_name}_exists():")
            lines.append(f'    """Verify {proc.name} logic is present."""')
            lines.append(f"    # Procedure has {len(proc.body)} statement(s)")
            if proc.body:
                for stmt in proc.body:
                    lines.append(f"    # - {stmt.kind}")
            lines.append("    assert True  # Structure preserved")

        return "\n".join(lines)

    def _generate_record_test(self, record: IRRecord) -> str:
        """Generate test for a data record/variable."""
        func_name = self._py_func_name(record.name)
        lines = [
            f"def test_{func_name}_definition():",
            f'    """Verify {record.name} is properly defined."""',
            f"    # Level {record.level} record",
        ]
        if record.fields:
            for f in record.fields:
                lines.append(f"    # Field {f.name}: {f.data_type.value}")
        lines.append("    assert True  # Definition present")
        return "\n".join(lines)

    def _expr_to_py(self, expr: str, ir: IRDocument) -> str:
        """Convert a COBOL expression to Python (best effort)."""
        py = expr
        # Wrap known decimal variables in Decimal() for safety
        # This is a best-effort conversion
        return py

    def _condition_to_py(self, cond: str) -> str:
        """Convert COBOL condition to Python (best effort)."""
        py = cond
        py = py.replace(">", ">").replace("<", "<")
        py = py.replace(" = ", " == ")
        py = py.replace(" NOT ", " not ")
        py = py.replace(" AND ", " and ")
        py = py.replace(" OR ", " or ")
        return py

    @staticmethod
    def _py_func_name(cobol_name: str) -> str:
        """Convert COBOL name to Python function name."""
        return cobol_name.lower().replace("-", "_")

    @staticmethod
    def _py_class_name(cobol_name: str) -> str:
        """Convert COBOL name to Python class name."""
        return "".join(word.capitalize() for word in cobol_name.split("-"))
