from __future__ import annotations

from legacybridge.ir.models import (
    DataType,
    IRAssignment,
    IRCall,
    IRDocument,
    IRField,
    IRLoop,
    IRMetadata,
    IRRecord,
    IRVariable,
)


def test_ir_document_serialization() -> None:
    document = IRDocument(
        metadata=IRMetadata(program_id="INTEREST-CALCULATOR"),
        source_language="cobol",
        source_file="sample1_interest.cbl",
    )

    serialized = document.model_dump_json()
    parsed = IRDocument.model_validate_json(serialized)

    assert parsed == document


def test_ir_field_pic_mapping() -> None:
    field = IRField(
        name="PRINCIPAL",
        data_type=DataType.DECIMAL,
        precision=7,
        scale=2,
    )

    assert field.data_type is DataType.DECIMAL
    assert field.precision == 7
    assert field.scale == 2


def test_ir_record_with_children() -> None:
    amount = IRField(name="AMOUNT", data_type=DataType.DECIMAL, precision=9, scale=2)
    account = IRField(name="ACCOUNT", data_type=DataType.STRING, size=12)
    record = IRRecord(name="CUSTOMER-RECORD", level=1, fields=[account, amount])

    assert record.name == "CUSTOMER-RECORD"
    assert record.fields == [account, amount]


def test_ir_statement_discrimination() -> None:
    assignment = IRAssignment(
        target=IRVariable(name="TOTAL"),
        source="PRINCIPAL + INTEREST",
    )
    call = IRCall(target="SUBPROGRAM", arguments=["TOTAL"])
    loop = IRLoop(condition="YEARS > 0")

    assert assignment.kind == "assign"
    assert call.kind == "call"
    assert loop.kind == "loop"
