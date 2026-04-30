"""Tests for legacybridge.ir.type_mapper."""

from __future__ import annotations

import pytest

from legacybridge.ir.models import DataType, IRField, IRRecord
from legacybridge.ir.type_mapper import (
    field_to_python_type,
    needs_dataclass_import,
    needs_decimal_import,
)


# ---------------------------------------------------------------------------
# field_to_python_type
# ---------------------------------------------------------------------------

class TestFieldToPythonType:
    """Test all DataType variants → correct Python type + default."""

    def test_integer(self) -> None:
        f = IRField(name="COUNT", data_type=DataType.INTEGER)
        ann, default = field_to_python_type(f)
        assert ann == "int"
        assert default == "0"

    def test_decimal(self) -> None:
        f = IRField(name="BALANCE", data_type=DataType.DECIMAL)
        ann, default = field_to_python_type(f)
        assert ann == "Decimal"
        assert default == 'Decimal("0")'

    def test_string(self) -> None:
        f = IRField(name="NAME", data_type=DataType.STRING, size=20)
        ann, default = field_to_python_type(f)
        assert ann == "str"
        assert default == '""'

    def test_alpha(self) -> None:
        f = IRField(name="CODE", data_type=DataType.ALPHA)
        ann, default = field_to_python_type(f)
        assert ann == "str"
        assert default == '""'

    def test_boolean(self) -> None:
        f = IRField(name="FLAG", data_type=DataType.BOOLEAN)
        ann, default = field_to_python_type(f)
        assert ann == "bool"
        assert default == "False"

    def test_array(self) -> None:
        f = IRField(name="ITEMS", data_type=DataType.ARRAY)
        ann, default = field_to_python_type(f)
        assert ann == "list"
        assert default == "[]"

    def test_record(self) -> None:
        f = IRField(name="DATA", data_type=DataType.RECORD)
        ann, default = field_to_python_type(f)
        assert ann == "dict"
        assert default == "{}"

    def test_any(self) -> None:
        f = IRField(name="UNKNOWN", data_type=DataType.ANY)
        ann, default = field_to_python_type(f)
        assert ann == "Any"
        assert default == "None"

    def test_signed_integer(self) -> None:
        """PIC S9(5) → ("int", "0") — signed flag doesn't change type."""
        f = IRField(name="AMT", data_type=DataType.INTEGER, signed=True)
        ann, default = field_to_python_type(f)
        assert ann == "int"
        assert default == "0"

    def test_field_with_occurs_becomes_list(self) -> None:
        f = IRField(name="ELEMENTS", data_type=DataType.INTEGER, occurs=10)
        ann, default = field_to_python_type(f)
        assert ann == "list"
        assert default == "[]"

    def test_field_with_children_becomes_dict(self) -> None:
        child = IRField(name="SUB", data_type=DataType.STRING)
        f = IRField(name="GROUP", data_type=DataType.RECORD, children=[child])
        ann, default = field_to_python_type(f)
        assert ann == "dict"
        assert default == "{}"

    def test_explicit_default_boolean_true(self) -> None:
        f = IRField(name="FLAG", data_type=DataType.BOOLEAN, default="TRUE")
        ann, default = field_to_python_type(f)
        assert ann == "bool"
        assert default == "True"

    def test_explicit_default_boolean_yes(self) -> None:
        f = IRField(name="FLAG", data_type=DataType.BOOLEAN, default="Y")
        ann, default = field_to_python_type(f)
        assert default == "True"

    def test_explicit_default_string(self) -> None:
        f = IRField(name="NAME", data_type=DataType.STRING, default="hello")
        ann, default = field_to_python_type(f)
        assert ann == "str"
        assert default == '"hello"'

    def test_explicit_default_integer(self) -> None:
        f = IRField(name="COUNT", data_type=DataType.INTEGER, default="42")
        ann, default = field_to_python_type(f)
        assert ann == "int"
        assert default == "42"

    def test_explicit_default_decimal(self) -> None:
        f = IRField(name="AMT", data_type=DataType.DECIMAL, default="99.99")
        ann, default = field_to_python_type(f)
        assert ann == "Decimal"
        assert default == 'Decimal("99.99")'


# ---------------------------------------------------------------------------
# needs_decimal_import
# ---------------------------------------------------------------------------

class TestNeedsDecimalImport:
    def test_no_fields(self) -> None:
        assert needs_decimal_import([]) is False

    def test_no_decimal_fields(self) -> None:
        fields = [
            IRField(name="A", data_type=DataType.INTEGER),
            IRField(name="B", data_type=DataType.STRING),
        ]
        assert needs_decimal_import(fields) is False

    def test_has_decimal_field(self) -> None:
        fields = [
            IRField(name="A", data_type=DataType.INTEGER),
            IRField(name="B", data_type=DataType.DECIMAL),
        ]
        assert needs_decimal_import(fields) is True

    def test_decimal_in_child(self) -> None:
        child = IRField(name="SUB", data_type=DataType.DECIMAL)
        parent = IRField(name="GRP", data_type=DataType.RECORD, children=[child])
        assert needs_decimal_import([parent]) is True


# ---------------------------------------------------------------------------
# needs_dataclass_import
# ---------------------------------------------------------------------------

class TestNeedsDataclassImport:
    def test_no_records(self) -> None:
        assert needs_dataclass_import([]) is False

    def test_has_records(self) -> None:
        rec = IRRecord(name="TEST-REC", level=1)
        assert needs_dataclass_import([rec]) is True

    def test_multiple_records(self) -> None:
        recs = [
            IRRecord(name="A", level=1),
            IRRecord(name="B", level=1),
        ]
        assert needs_dataclass_import(recs) is True
