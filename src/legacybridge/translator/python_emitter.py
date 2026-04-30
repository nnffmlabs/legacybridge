"""Deterministic IR → Python code emitter."""

from __future__ import annotations

import re
from collections.abc import Iterator

from legacybridge.ir.models import (
    DataType,
    IRAssignment,
    IRCall,
    IRCondition,
    IRDataSection,
    IRDocument,
    IRField,
    IRFileOperation,
    IRLoop,
    IRProcedure,
    IRRecord,
    IRStatement,
    IRSwitch,
)
from legacybridge.ir.type_mapper import (
    field_to_python_type,
    needs_dataclass_import,
    needs_decimal_import,
)

# ---------------------------------------------------------------------------
# Name normalization helpers
# ---------------------------------------------------------------------------

_COMMON_PREFIXES = ("WS-", "WS ", "FD-", "SD-")


def _to_snake_case(name: str) -> str:
    """SCREAMING-KEBAB → snake_case."""
    return name.strip().lower().replace("-", "_")


def _to_pascal_case(name: str) -> str:
    """SCREAMING-KEBAB → PascalCase."""
    n = name.strip()
    return "".join(part.capitalize() for part in n.replace("_", "-").split("-"))


# ---------------------------------------------------------------------------
# Expression helpers
# ---------------------------------------------------------------------------

def _normalize_expression(expr: str) -> str:
    """Best-effort COBOL expression → Python expression.

    - Normalise names to snake_case
    - Convert condition '=' to '=='
    - Keep arithmetic operators as-is
    """
    # Replace COBOL-style variable references in the expression
    # A token is SCREAMING-KEBAB if it contains at least one hyphen
    # and is all uppercase / digits / hyphens.
    def _replace_token(m: re.Match) -> str:
        token = m.group(0)
        # Don't touch string literals
        if token.startswith(("'", '"')):
            return token
        # Don't touch pure numbers or Python keywords
        if token.isdigit() or token in ("True", "False", "None", "and", "or", "not"):
            return token
        # If it looks like a COBOL name (contains hyphen or is all-caps word)
        if "-" in token or (token.isupper() and token.isalpha()):
            return _to_snake_case(token)
        return token

    # Split on whitespace while keeping operators
    # We process token-by-token to handle COBOL-style hyphenated names
    parts = re.split(r'(\s+)', expr)
    result_parts = []
    for part in parts:
        if not part or part.isspace():
            result_parts.append(part)
            continue
        # Re-split on operators but keep them as separate tokens
        sub_parts = re.split(r'([+*/()<>=,])', part)
        for sp in sub_parts:
            if not sp:
                continue
            if sp.startswith(("'", '"')):
                result_parts.append(sp)
            elif "-" in sp and not sp.startswith("-") and not sp.lstrip("-").isdigit():
                # COBOL-style hyphenated name
                result_parts.append(_to_snake_case(sp))
            elif sp.isupper() and sp.isalpha() and len(sp) > 1:
                result_parts.append(_to_snake_case(sp))
            else:
                result_parts.append(sp)
    result = "".join(result_parts)

    # Normalize COBOL equality in conditions to Python ==
    # COBOL uses single '=' for comparison; Python needs '=='
    result = re.sub(r"(?<!=)=(?!=)", "==", result)

    return result


def _normalize_source(expr: str) -> str:
    """Normalize a source expression (for assignments, etc).

    Assignment sources may contain arithmetic. Don't convert '=' to '=='.
    """
    # Handle COBOL intrinsic functions
    expr = re.sub(
        r'FUNCTION\s+CURRENT-DATE',
        'datetime.now().strftime("%Y%m%d")',
        expr,
        flags=re.IGNORECASE,
    )
    expr = re.sub(
        r'FUNCTION\s+(\w+(?:-\w+)*)',
        lambda m: _to_snake_case(m.group(1)) + '()',
        expr,
        flags=re.IGNORECASE,
    )
    # Split on whitespace then on operators, normalize COBOL names
    parts = re.split(r'(\s+)', expr)
    result_parts = []
    for part in parts:
        if not part or part.isspace():
            result_parts.append(part)
            continue
        sub_parts = re.split(r'([+*/()<>=,])', part)
        for sp in sub_parts:
            if not sp:
                continue
            if sp.startswith(("'", '"')):
                result_parts.append(sp)
            elif "-" in sp and not sp.startswith("-") and not sp.lstrip("-").isdigit():
                result_parts.append(_to_snake_case(sp))
            elif sp.isupper() and sp.isalpha() and len(sp) > 1:
                result_parts.append(_to_snake_case(sp))
            else:
                result_parts.append(sp)
    return "".join(result_parts)


# ---------------------------------------------------------------------------
# Mode mapping for file operations
# ---------------------------------------------------------------------------

_FILE_MODE_MAP: dict[str, str] = {
    "input": '"r"',
    "output": '"w"',
    "extend": '"a"',
    "i-o": '"r+"',
}


# ---------------------------------------------------------------------------
# Emitter
# ---------------------------------------------------------------------------

class PythonEmitter:
    """Generates structurally correct Python from IRDocument."""

    def emit(self, document: IRDocument) -> str:
        """Full document → Python source."""
        lines: list[str] = []
        lines.extend(self._emit_header(document))

        # Emit dataclasses for all records
        for section in document.data_sections:
            for record in section.records:
                lines.extend(self._emit_record(record))
                lines.append("")

        # Emit procedures
        for proc in document.procedures:
            lines.extend(self._emit_procedure(proc))
            lines.append("")

        # Emit __main__ block
        main_proc = self._find_entry_point(document)
        if main_proc is not None:
            lines.append("")
            lines.append('if __name__ == "__main__":')
            lines.append(f"    {_to_snake_case(main_proc)}()")
            lines.append("")

        return "\n".join(lines)

    # ---- header -----------------------------------------------------------

    def _emit_header(self, document: IRDocument) -> list[str]:
        program_id = document.metadata.program_id or document.source_file
        lines: list[str] = []
        lines.append(f'"""Translated from {program_id} by LegacyBridge."""')
        lines.append("from __future__ import annotations")

        # Gather all records and fields across sections
        all_records: list[IRRecord] = []
        all_fields: list[IRField] = []
        for section in document.data_sections:
            all_records.extend(section.records)
            all_fields.extend(section.fields)

        imports_needed: list[str] = []

        if needs_dataclass_import([r for r in all_records if r.fields]):
            imports_needed.append("from dataclasses import dataclass, field")

        if needs_decimal_import(all_fields) or any(
            self._record_needs_decimal(rec) for rec in all_records
        ):
            imports_needed.append("from decimal import Decimal")

        # Check if we need typing.Any
        all_field_types = [f.data_type for f in all_fields]
        all_field_types.extend(self._collect_child_types(all_fields))
        if DataType.ANY in all_field_types:
            imports_needed.append("from typing import Any")

        lines.extend(imports_needed)
        if imports_needed or all_records or all_fields:
            lines.append("")

        return lines

    def _record_needs_decimal(self, record: IRRecord) -> bool:
        return needs_decimal_import(record.fields)

    def _collect_child_types(self, fields: list[IRField]) -> list[DataType]:
        types: list[DataType] = []
        for f in fields:
            types.append(f.data_type)
            if f.children:
                types.extend(self._collect_child_types(f.children))
        return types

    # ---- records ----------------------------------------------------------

    def _emit_record(self, record: IRRecord) -> list[str]:
        # Skip records without fields — they'll be created by assignments
        if not record.fields:
            return []

        lines: list[str] = []
        class_name = _to_pascal_case(record.name)
        lines.append("@dataclass")
        lines.append(f"class {class_name}:")

        if not record.fields:
            lines.append("    pass")
            return lines

        for f in record.fields:
            type_ann, default = field_to_python_type(f)
            field_name = _to_snake_case(f.name)
            lines.append(f"    {field_name}: {type_ann} = {default}")

        return lines

    # ---- procedures -------------------------------------------------------

    def _emit_procedure(self, proc: IRProcedure) -> list[str]:
        lines: list[str] = []
        func_name = _to_snake_case(proc.name)
        lines.append(f"def {func_name}() -> None:")
        if not proc.body:
            lines.append("    ...")
        else:
            for stmt in proc.body:
                lines.extend(self._emit_statement(stmt, indent=1))
        return lines

    # ---- statements -------------------------------------------------------

    def _emit_statement(self, stmt: IRStatement, indent: int) -> list[str]:
        prefix = "    " * indent
        lines: list[str] = []

        kind = stmt.kind

        if isinstance(stmt, IRAssignment):
            target_name = _to_snake_case(stmt.target.name)
            source = _normalize_source(stmt.source)
            lines.append(f"{prefix}{target_name} = {source}")

        elif isinstance(stmt, IRCall):
            func_name = _to_snake_case(stmt.target)
            args = ", ".join(_normalize_source(a) for a in stmt.arguments)
            lines.append(f"{prefix}{func_name}({args})")

        elif isinstance(stmt, IRLoop):
            lines.extend(self._emit_loop(stmt, indent))

        elif isinstance(stmt, IRCondition):
            lines.extend(self._emit_condition(stmt, indent))

        elif isinstance(stmt, IRSwitch):
            lines.extend(self._emit_switch(stmt, indent))

        elif isinstance(stmt, IRFileOperation):
            lines.extend(self._emit_file_op(stmt, indent))

        elif kind == "output":
            # Generic output statement → print
            expr = getattr(stmt, "expression", getattr(stmt, "source", ""))
            if expr:
                lines.append(f"{prefix}print({_normalize_source(str(expr))})")
            else:
                lines.append(f"{prefix}print()")

        elif kind == "input":
            target = getattr(stmt, "target", getattr(stmt, "variable", "value"))
            lines.append(f"{prefix}{_to_snake_case(str(target))} = input()")

        elif kind == "string_statement":
            # COBOL STRING concatenation — emit as comment
            lines.append(f"{prefix}# STRING operation (concatenation)")

        else:
            # Unknown kind — emit as comment
            lines.append(f"{prefix}# unhandled statement kind: {kind}")

        return lines

    # ---- loop -------------------------------------------------------------

    def _emit_loop(self, stmt: IRLoop, indent: int) -> list[str]:
        prefix = "    " * indent
        lines: list[str] = []

        if stmt.loop_type == "perform_varying" and stmt.vary_var:
            var = _to_snake_case(stmt.vary_var)
            start = _normalize_source(stmt.vary_from or "0")
            end_raw = stmt.vary_to or "0"
            step = stmt.vary_by or "1"
            # range is exclusive on the upper bound; COBOL PERFORM VARYING is inclusive
            # so we add 1 to the upper bound if it's a number
            try:
                end_num = int(end_raw) + 1
                end = str(end_num)
            except ValueError:
                end = _normalize_source(end_raw) + " + 1"

            if step == "1":
                lines.append(f"{prefix}for {var} in range({start}, {end}):")
            else:
                lines.append(f"{prefix}for {var} in range({start}, {end}, {_normalize_source(step)}):")
        else:
            # "until" or default: while not condition
            cond = stmt.condition or "True"
            cond_norm = _normalize_expression(cond)
            lines.append(f"{prefix}while not ({cond_norm}):")

        if stmt.body:
            for s in stmt.body:
                lines.extend(self._emit_statement(s, indent + 1))
        else:
            lines.append(f"{prefix}    ...")

        return lines

    # ---- condition --------------------------------------------------------

    def _emit_condition(self, stmt: IRCondition, indent: int) -> list[str]:
        prefix = "    " * indent
        lines: list[str] = []
        expr = _normalize_expression(stmt.expression)
        lines.append(f"{prefix}if {expr}:")

        if stmt.then_body:
            for s in stmt.then_body:
                lines.extend(self._emit_statement(s, indent + 1))
        else:
            lines.append(f"{prefix}    ...")

        if stmt.else_body:
            lines.append(f"{prefix}else:")
            for s in stmt.else_body:
                lines.extend(self._emit_statement(s, indent + 1))

        return lines

    # ---- switch -----------------------------------------------------------

    def _emit_switch(self, stmt: IRSwitch, indent: int) -> list[str]:
        prefix = "    " * indent
        lines: list[str] = []
        subject = _normalize_expression(stmt.subject)
        lines.append(f"{prefix}match {subject}:")

        for case_val, case_body in stmt.cases:
            lines.append(f"{prefix}    case {case_val}:")
            if case_body:
                for s in case_body:
                    lines.extend(self._emit_statement(s, indent + 2))
            else:
                lines.append(f"{prefix}        ...")

        if stmt.default:
            lines.append(f"{prefix}    case _:")
            for s in stmt.default:
                lines.extend(self._emit_statement(s, indent + 2))

        return lines

    # ---- file operations --------------------------------------------------

    def _emit_file_op(self, stmt: IRFileOperation, indent: int) -> list[str]:
        prefix = "    " * indent
        lines: list[str] = []
        file_var = _to_snake_case(stmt.file_name)
        op = stmt.operation.lower()

        if op == "open":
            mode_str = _FILE_MODE_MAP.get(stmt.mode or "input", '"r"')
            lines.append(f'{prefix}{file_var} = open("{stmt.file_name}", {mode_str})')

        elif op == "read":
            record_var = _to_snake_case(stmt.record) if stmt.record else "line"
            lines.append(f"{prefix}{record_var} = {file_var}.readline()")

        elif op == "write":
            record_var = _to_snake_case(stmt.record) if stmt.record else "line"
            lines.append(f"{prefix}{file_var}.write({record_var})")

        elif op == "close":
            lines.append(f"{prefix}{file_var}.close()")

        else:
            lines.append(f"{prefix}# unhandled file operation: {op}")

        return lines

    # ---- entry point detection --------------------------------------------

    def _find_entry_point(self, document: IRDocument) -> str | None:
        if not document.procedures:
            return None

        # Look for a procedure whose name contains "main"
        for proc in document.procedures:
            if "main" in proc.name.lower():
                return proc.name

        # If only one procedure, it's the entry point
        if len(document.procedures) == 1:
            return document.procedures[0].name

        # Otherwise, pick the first procedure
        return document.procedures[0].name
