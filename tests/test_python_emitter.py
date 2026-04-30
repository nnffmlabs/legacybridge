"""Tests for legacybridge.translator.python_emitter."""

from __future__ import annotations

import ast

import pytest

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
    IRMetadata,
    IRProcedure,
    IRRecord,
    IRSwitch,
    IRVariable,
)
from legacybridge.translator.python_emitter import (
    PythonEmitter,
    _to_pascal_case,
    _to_snake_case,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _emit(document: IRDocument) -> str:
    return PythonEmitter().emit(document)


# ---------------------------------------------------------------------------
# Name normalization
# ---------------------------------------------------------------------------

class TestNameNormalization:
    def test_simple_screaming_kebab_to_snake(self) -> None:
        assert _to_snake_case("WS-INTEREST") == "ws_interest"

    def test_multi_part_to_snake(self) -> None:
        assert _to_snake_case("ACCOUNT-NUMBER") == "account_number"

    def test_ws_prefix_kept(self) -> None:
        assert _to_snake_case("WS-TOTAL") == "ws_total"

    def test_no_prefix(self) -> None:
        assert _to_snake_case("TOTAL") == "total"

    def test_to_pascal_case(self) -> None:
        assert _to_pascal_case("ACCOUNT-RECORD") == "AccountRecord"

    def test_to_pascal_ws_prefix_kept(self) -> None:
        assert _to_pascal_case("WS-DATA-REC") == "WsDataRec"

    def test_to_pascal_no_prefix(self) -> None:
        assert _to_pascal_case("CUSTOMER") == "Customer"


# ---------------------------------------------------------------------------
# Empty document
# ---------------------------------------------------------------------------

class TestEmitEmptyDocument:
    def test_empty_document_produces_valid_python(self) -> None:
        doc = IRDocument()
        code = _emit(doc)
        # Must be valid Python
        ast.parse(code)
        assert "from __future__ import annotations" in code

    def test_empty_document_has_no_dataclass(self) -> None:
        doc = IRDocument()
        code = _emit(doc)
        assert "@dataclass" not in code


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

class TestEmitRecord:
    def test_single_record(self) -> None:
        rec = IRRecord(
            name="ACCOUNT-RECORD",
            level=1,
            fields=[
                IRField(name="ACCT-NUMBER", data_type=DataType.STRING, size=10),
                IRField(name="ACCT-BALANCE", data_type=DataType.DECIMAL),
            ],
        )
        doc = IRDocument(data_sections=[IRDataSection(section_name="WORKING", records=[rec])])
        code = _emit(doc)

        assert "@dataclass" in code
        assert "class AccountRecord:" in code
        assert "acct_number: str" in code
        assert "acct_balance: Decimal" in code
        ast.parse(code)

    def test_record_with_integer_field(self) -> None:
        rec = IRRecord(
            name="COUNT-REC",
            level=1,
            fields=[IRField(name="TOTAL", data_type=DataType.INTEGER)],
        )
        doc = IRDocument(data_sections=[IRDataSection(section_name="W", records=[rec])])
        code = _emit(doc)
        assert "total: int" in code

    def test_record_with_boolean_field(self) -> None:
        rec = IRRecord(
            name="FLAG-REC",
            level=1,
            fields=[IRField(name="IS-ACTIVE", data_type=DataType.BOOLEAN)],
        )
        doc = IRDocument(data_sections=[IRDataSection(section_name="W", records=[rec])])
        code = _emit(doc)
        assert "is_active: bool" in code


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

class TestEmitAssignment:
    def test_simple_assignment(self) -> None:
        stmt = IRAssignment(
            target=IRVariable(name="WS-RESULT"),
            source="WS-A + WS-B",
        )
        proc = IRProcedure(name="CALC", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "ws_result = ws_a + ws_b" in code
        ast.parse(code)


# ---------------------------------------------------------------------------
# Condition (if/else)
# ---------------------------------------------------------------------------

class TestEmitCondition:
    def test_if_only(self) -> None:
        stmt = IRCondition(
            expression="WS-FLAG = 'Y'",
            then_body=[
                IRAssignment(target=IRVariable(name="WS-FOUND"), source="'YES'"),
            ],
        )
        proc = IRProcedure(name="CHECK", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "if ws_flag ==" in code
        assert "ws_found =" in code
        ast.parse(code)

    def test_if_else(self) -> None:
        stmt = IRCondition(
            expression="WS-X > 0",
            then_body=[
                IRAssignment(target=IRVariable(name="WS-RESULT"), source="'POS'"),
            ],
            else_body=[
                IRAssignment(target=IRVariable(name="WS-RESULT"), source="'NEG'"),
            ],
        )
        proc = IRProcedure(name="CHECK", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "else:" in code
        ast.parse(code)


# ---------------------------------------------------------------------------
# Loop
# ---------------------------------------------------------------------------

class TestEmitLoopUntil:
    def test_while_until(self) -> None:
        stmt = IRLoop(
            loop_type="until",
            condition="EOF = 'Y'",
            body=[
                IRAssignment(target=IRVariable(name="WS-COUNT"), source="WS-COUNT + 1"),
            ],
        )
        proc = IRProcedure(name="READ-LOOP", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "while not" in code
        assert "eof ==" in code
        ast.parse(code)


class TestEmitLoopVarying:
    def test_for_range(self) -> None:
        stmt = IRLoop(
            loop_type="perform_varying",
            vary_var="I",
            vary_from="1",
            vary_to="10",
            body=[
                IRAssignment(target=IRVariable(name="WS-SUM"), source="WS-SUM + I"),
            ],
        )
        proc = IRProcedure(name="LOOP-TEST", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "for i in range(1, 11):" in code
        ast.parse(code)

    def test_for_range_with_step(self) -> None:
        stmt = IRLoop(
            loop_type="perform_varying",
            vary_var="I",
            vary_from="0",
            vary_to="10",
            vary_by="2",
            body=[],
        )
        proc = IRProcedure(name="STEP-LOOP", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "for i in range(0, 11, 2):" in code
        ast.parse(code)


# ---------------------------------------------------------------------------
# Switch
# ---------------------------------------------------------------------------

class TestEmitSwitch:
    def test_match_case(self) -> None:
        stmt = IRSwitch(
            subject="WS-CODE",
            cases=[
                ("'A'", [IRAssignment(target=IRVariable(name="WS-VAL"), source="1")]),
                ("'B'", [IRAssignment(target=IRVariable(name="WS-VAL"), source="2")]),
            ],
            default=[
                IRAssignment(target=IRVariable(name="WS-VAL"), source="0"),
            ],
        )
        proc = IRProcedure(name="SWITCH-TEST", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "match ws_code:" in code
        assert "case 'A':" in code
        assert "case 'B':" in code
        assert "case _:" in code
        ast.parse(code)


# ---------------------------------------------------------------------------
# File operations
# ---------------------------------------------------------------------------

class TestEmitFileOperations:
    def test_open(self) -> None:
        stmt = IRFileOperation(operation="open", file_name="INPUT-FILE", mode="input")
        proc = IRProcedure(name="DO-IO", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert 'input_file = open("INPUT-FILE", "r")' in code
        ast.parse(code)

    def test_read(self) -> None:
        stmt = IRFileOperation(operation="read", file_name="INPUT-FILE", record="DATA-REC")
        proc = IRProcedure(name="DO-IO", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "data_rec = input_file.readline()" in code
        ast.parse(code)

    def test_write(self) -> None:
        stmt = IRFileOperation(operation="write", file_name="OUTPUT-FILE", record="OUT-REC")
        proc = IRProcedure(name="DO-IO", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "output_file.write(out_rec)" in code
        ast.parse(code)

    def test_close(self) -> None:
        stmt = IRFileOperation(operation="close", file_name="INPUT-FILE")
        proc = IRProcedure(name="DO-IO", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "input_file.close()" in code
        ast.parse(code)


# ---------------------------------------------------------------------------
# Call
# ---------------------------------------------------------------------------

class TestEmitCall:
    def test_simple_call(self) -> None:
        stmt = IRCall(target="SUB-TASK")
        proc = IRProcedure(name="MAIN", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "sub_task()" in code
        ast.parse(code)

    def test_call_with_args(self) -> None:
        stmt = IRCall(target="COMPUTE", arguments=["WS-A", "WS-B"])
        proc = IRProcedure(name="MAIN", body=[stmt])
        doc = IRDocument(procedures=[proc])
        code = _emit(doc)
        assert "compute(ws_a, ws_b)" in code
        ast.parse(code)


# ---------------------------------------------------------------------------
# Full program
# ---------------------------------------------------------------------------

class TestEmitFullProgram:
    def test_full_program(self) -> None:
        rec = IRRecord(
            name="ACCOUNT-RECORD",
            level=1,
            fields=[
                IRField(name="ACCT-NUMBER", data_type=DataType.STRING, size=10),
                IRField(name="ACCT-BALANCE", data_type=DataType.DECIMAL),
            ],
        )
        proc = IRProcedure(
            name="MAIN-PROGRAM",
            body=[
                IRAssignment(target=IRVariable(name="WS-INTEREST"), source="WS-BALANCE * 0.05"),
                IRCondition(
                    expression="WS-INTEREST > 100",
                    then_body=[
                        IRCall(target="DISPLAY-RESULT"),
                    ],
                    else_body=[
                        IRAssignment(target=IRVariable(name="WS-INTEREST"), source="0"),
                    ],
                ),
            ],
        )
        doc = IRDocument(
            metadata=IRMetadata(program_id="INTEREST"),
            data_sections=[IRDataSection(section_name="WORKING", records=[rec])],
            procedures=[proc],
        )
        code = _emit(doc)

        # Check header
        assert "Translated from INTEREST" in code
        assert "from dataclasses import dataclass, field" in code
        assert "from decimal import Decimal" in code

        # Check dataclass
        assert "class AccountRecord:" in code
        assert "acct_number: str" in code
        assert "acct_balance: Decimal" in code

        # Check procedure
        assert "def main_program() -> None:" in code
        assert "ws_interest = ws_balance * 0.05" in code
        assert "if ws_interest > 100:" in code
        assert "display_result()" in code
        assert "else:" in code

        # Check entry point
        assert 'if __name__ == "__main__":' in code
        assert "main_program()" in code

        # Must be valid Python
        ast.parse(code)


# ---------------------------------------------------------------------------
# Valid syntax check
# ---------------------------------------------------------------------------

class TestEmittedPythonIsValidSyntax:
    def test_empty_document_valid(self) -> None:
        code = _emit(IRDocument())
        ast.parse(code)  # raises SyntaxError on failure

    def test_complex_document_valid(self) -> None:
        rec = IRRecord(
            name="DATA-REC",
            level=1,
            fields=[
                IRField(name="F1", data_type=DataType.INTEGER),
                IRField(name="F2", data_type=DataType.STRING, size=20),
                IRField(name="F3", data_type=DataType.BOOLEAN),
            ],
        )
        proc = IRProcedure(
            name="PROCESS",
            body=[
                IRAssignment(target=IRVariable(name="X"), source="1"),
                IRLoop(
                    loop_type="perform_varying",
                    vary_var="I",
                    vary_from="1",
                    vary_to="5",
                    body=[
                        IRCall(target="SUB-PROC", arguments=["I"]),
                    ],
                ),
                IRCondition(
                    expression="X > 0",
                    then_body=[IRAssignment(target=IRVariable(name="X"), source="X + 1")],
                    else_body=[IRAssignment(target=IRVariable(name="X"), source="0")],
                ),
                IRSwitch(
                    subject="X",
                    cases=[("1", [IRCall(target="HANDLE-ONE")])],
                    default=[IRCall(target="HANDLE-OTHER")],
                ),
                IRFileOperation(operation="open", file_name="DATA", mode="input"),
                IRFileOperation(operation="read", file_name="DATA", record="REC"),
                IRFileOperation(operation="close", file_name="DATA"),
            ],
        )
        doc = IRDocument(
            metadata=IRMetadata(program_id="TESTPROG"),
            data_sections=[IRDataSection(section_name="W", records=[rec])],
            procedures=[proc],
        )
        code = _emit(doc)
        ast.parse(code)
