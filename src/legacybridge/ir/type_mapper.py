"""COBOL PIC / IR DataType → Python type mapping."""

from __future__ import annotations

from legacybridge.ir.models import DataType, IRField, IRRecord

# Map each DataType to (python_type_annotation, default_value_literal)
_TYPE_MAP: dict[DataType, tuple[str, str]] = {
    DataType.INTEGER: ("int", "0"),
    DataType.DECIMAL: ("Decimal", 'Decimal("0")'),
    DataType.STRING: ("str", '""'),
    DataType.ALPHA: ("str", '""'),
    DataType.BOOLEAN: ("bool", "False"),
    DataType.ARRAY: ("list", "[]"),
    DataType.RECORD: ("dict", "{}"),
    DataType.ANY: ("Any", "None"),
}


def field_to_python_type(field: IRField) -> tuple[str, str]:
    """Return (type_annotation, default_value) for an IRField.

    Examples:
        PIC 9(5)     → ("int", "0")
        PIC 9(7)V99  → ("Decimal", 'Decimal("0")')
        PIC X(20)    → ("str", '""')
        PIC S9(5)    → ("int", "0")  # signed
    """
    type_ann, default = _TYPE_MAP.get(field.data_type, ("Any", "None"))

    # If the field has children (group / record), override to dict
    if field.children:
        return ("dict", "{}")

    # If the field has an occurs clause, wrap in list
    if field.occurs is not None:
        return ("list", "[]")

    # honour explicit default if present
    if field.default is not None:
        # keep type annotation, but use the IR default
        # convert simple boolean/string/number literals to Python
        default = _coerce_default(field.default, field.data_type)

    return (type_ann, default)


def _coerce_default(value: str, data_type: DataType) -> str:
    """Best-effort conversion of an IR default literal to a Python literal."""
    if data_type == DataType.BOOLEAN:
        return "True" if value.upper() in ("TRUE", "YES", "Y", "1") else "False"
    if data_type == DataType.STRING or data_type == DataType.ALPHA:
        # strip surrounding quotes if already present
        if value.startswith('"') and value.endswith('"'):
            return value
        if value.startswith("'") and value.endswith("'"):
            return f'"{value[1:-1]}"'
        return f'"{value}"'
    if data_type == DataType.DECIMAL:
        return f'Decimal("{value}")'
    if data_type == DataType.INTEGER:
        return value
    return value


def needs_decimal_import(fields: list[IRField]) -> bool:
    """Check if any field (including nested children) requires Decimal."""
    for f in fields:
        if f.data_type == DataType.DECIMAL:
            return True
        if f.children and needs_decimal_import(f.children):
            return True
    return False


def needs_dataclass_import(records: list[IRRecord]) -> bool:
    """Check if there are records (need @dataclass)."""
    return len(records) > 0
