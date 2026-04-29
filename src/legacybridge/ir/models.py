from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class DataType(str, Enum):
    INTEGER = "integer"
    DECIMAL = "decimal"
    STRING = "string"
    ALPHA = "alpha"
    BOOLEAN = "boolean"
    ARRAY = "array"
    RECORD = "record"
    ANY = "any"


class IRPosition(BaseModel):
    line: int
    column: int
    source: str = "<input>"


class IRField(BaseModel):
    name: str
    data_type: DataType
    size: int | None = None
    precision: int | None = None
    scale: int | None = None
    signed: bool = False
    default: str | None = None
    occurs: int | None = None
    redefines: str | None = None
    children: list[IRField] = Field(default_factory=list)
    position: IRPosition | None = None


class IRRecord(BaseModel):
    name: str
    level: int
    fields: list[IRField] = Field(default_factory=list)
    position: IRPosition | None = None


class IRVariable(BaseModel):
    name: str
    qualified_name: str | None = None
    data_type: DataType | None = None


class IRStatement(BaseModel):
    kind: str
    position: IRPosition | None = None


class IRAssignment(IRStatement):
    kind: str = "assign"
    target: IRVariable
    source: str
    is_move: bool = False


class IRCall(IRStatement):
    kind: str = "call"
    target: str
    arguments: list[str] = Field(default_factory=list)


class IRLoop(IRStatement):
    kind: str = "loop"
    condition: str | None = None
    body: list[IRStatement] = Field(default_factory=list)
    loop_type: str = "until"
    vary_var: str | None = None
    vary_from: str | None = None
    vary_to: str | None = None
    vary_by: str | None = None


class IRCondition(IRStatement):
    kind: str = "condition"
    expression: str
    then_body: list[IRStatement] = Field(default_factory=list)
    else_body: list[IRStatement] = Field(default_factory=list)


class IRSwitch(IRStatement):
    kind: str = "switch"
    subject: str
    cases: list[tuple[str, list[IRStatement]]] = Field(default_factory=list)
    default: list[IRStatement] = Field(default_factory=list)


class IRFileOperation(IRStatement):
    kind: str = "file_op"
    operation: str
    file_name: str
    record: str | None = None
    mode: str | None = None


class IRProcedure(BaseModel):
    name: str
    body: list[IRStatement] = Field(default_factory=list)
    position: IRPosition | None = None


class IRDataSection(BaseModel):
    section_name: str
    records: list[IRRecord] = Field(default_factory=list)
    fields: list[IRField] = Field(default_factory=list)


class IRMetadata(BaseModel):
    program_id: str | None = None
    author: str | None = None
    date_written: str | None = None
    remarks: str | None = None


class IRDocument(BaseModel):
    metadata: IRMetadata = Field(default_factory=IRMetadata)
    data_sections: list[IRDataSection] = Field(default_factory=list)
    procedures: list[IRProcedure] = Field(default_factory=list)
    source_language: str = "cobol"
    source_file: str = "<input>"

    def get_record(self, name: str) -> IRRecord | None:
        for section in self.data_sections:
            for record in section.records:
                if record.name == name:
                    return record
        return None

    def get_procedure(self, name: str) -> IRProcedure | None:
        for proc in self.procedures:
            if proc.name == name:
                return proc
        return None
