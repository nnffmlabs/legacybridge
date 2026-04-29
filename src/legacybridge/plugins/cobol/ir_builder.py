"""COBOL AST → IR converter.

Converts tree-sitter parse tree nodes into LegacyBridge IR models.
"""
from __future__ import annotations

import re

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
    IRPosition,
    IRProcedure,
    IRRecord,
    IRStatement,
    IRSwitch,
    IRVariable,
)


class COBOLIRBuilder:
    """Builds an IRDocument from a tree-sitter parse tree."""

    def __init__(self, source: str) -> None:
        self._source = source
        self._source_bytes = source.encode("utf-8")

    def build(self, tree) -> IRDocument:
        """Build IR from a tree-sitter Tree."""
        root = tree.root_node

        # Find the program_definition child
        program = None
        for child in root.children:
            if child.type == "program_definition":
                program = child
                break

        if program is None:
            return IRDocument()

        metadata = IRMetadata()
        data_sections: list[IRDataSection] = []
        procedures: list[IRProcedure] = []

        for child in program.children:
            if child.type == "identification_division":
                metadata = self._build_identification(child)
            elif child.type == "data_division":
                data_sections = self._build_data_division(child)
            elif child.type == "procedure_division":
                procedures = self._build_procedure_division(child)

        return IRDocument(
            metadata=metadata,
            data_sections=data_sections,
            procedures=procedures,
            source_language="cobol",
        )

    def _text(self, node) -> str:
        """Get the source text for a node."""
        return self._source[node.start_byte:node.end_byte]

    def _pos(self, node) -> IRPosition:
        """Create an IRPosition from a tree-sitter node."""
        return IRPosition(
            line=node.start_point[0] + 1,
            column=node.start_point[1] + 1,
        )

    # ── IDENTIFICATION DIVISION ──────────────────────────────────

    def _build_identification(self, node) -> IRMetadata:
        """Extract metadata from IDENTIFICATION DIVISION."""
        program_id = None
        author = None

        for child in node.children:
            if child.type == "program_name":
                program_id = self._text(child)
            elif child.type == "author_section":
                for sub in child.children:
                    if sub.type == "comment_entry" and self._text(sub).strip():
                        author = self._text(sub).strip()

        return IRMetadata(program_id=program_id, author=author)

    # ── DATA DIVISION ────────────────────────────────────────────

    def _build_data_division(self, node) -> list[IRDataSection]:
        """Convert DATA DIVISION into IRDataSections."""
        sections: list[IRDataSection] = []

        for child in node.children:
            if child.type == "working_storage_section":
                fields, records = self._build_data_items(child)
                sections.append(IRDataSection(
                    section_name="WORKING-STORAGE",
                    records=records,
                    fields=fields,
                ))
            elif child.type == "file_section":
                fields, records = self._build_data_items(child)
                sections.append(IRDataSection(
                    section_name="FILE",
                    records=records,
                    fields=fields,
                ))
            elif child.type == "linkage_section":
                fields, records = self._build_data_items(child)
                sections.append(IRDataSection(
                    section_name="LINKAGE",
                    records=records,
                    fields=fields,
                ))

        return sections

    def _build_data_items(self, section_node) -> tuple[list[IRField], list[IRRecord]]:
        """Parse data_description nodes into fields and records."""
        fields: list[IRField] = []
        records: list[IRRecord] = []

        for child in section_node.children:
            if child.type == "data_description":
                field = self._build_data_description(child)
                if field is not None:
                    level_str = self._get_child_text(child, "level_number")
                    if level_str:
                        level = int(level_str)
                        if level == 1 or level == 77:
                            records.append(IRRecord(
                                name=field.name,
                                level=level,
                                fields=field.children,
                                position=self._pos(child),
                            ))
                        else:
                            fields.append(field)

        return fields, records

    def _build_data_description(self, node) -> IRField | None:
        """Parse a single data_description into an IRField."""
        name = self._get_child_text(node, "entry_name")
        if name is None:
            return None

        data_type = DataType.STRING
        size = None
        precision = None
        scale = None
        signed = False
        default = None
        occurs = None
        redefines = None

        # PIC clause
        pic_text = self._get_child_text(node, "picture_clause")
        if pic_text:
            data_type, size, precision, scale, signed = self._parse_pic(pic_text)

        # VALUE clause
        val_text = self._get_child_text(node, "value_clause")
        if val_text:
            # Extract the value after VALUE
            m = re.search(r"VALUE\s+(.+)", val_text, re.IGNORECASE)
            if m:
                default = m.group(1).strip().rstrip(".")

        # OCCURS
        occurs_text = self._get_child_text(node, "occurs_clause")
        if occurs_text:
            m = re.search(r"OCCURS\s+(\d+)", occurs_text, re.IGNORECASE)
            if m:
                occurs = int(m.group(1))
                data_type = DataType.ARRAY

        # REDEFINES
        for child in node.children:
            if child.type == "redefines_clause":
                redefines = self._text(child).strip()

        return IRField(
            name=name,
            data_type=data_type,
            size=size,
            precision=precision,
            scale=scale,
            signed=signed,
            default=default,
            occurs=occurs,
            redefines=redefines,
            position=self._pos(node),
        )

    def _parse_pic(self, pic_text: str) -> tuple[DataType, int | None, int | None, int | None, bool]:
        """Parse a PIC clause into (data_type, size, precision, scale, signed)."""
        pic = pic_text.upper().replace("PIC", "").strip()

        # PIC 9(n)V9(m) — decimal
        m = re.match(r"9\((\d+)\)V9\((\d+)\)", pic)
        if m:
            precision = int(m.group(1))
            scale = int(m.group(2))
            return DataType.DECIMAL, precision + scale, precision, scale, False

        # PIC 9(n) — integer
        m = re.match(r"9\((\d+)\)", pic)
        if m:
            size = int(m.group(1))
            return DataType.INTEGER, size, size, None, False

        # PIC X(n) — string
        m = re.match(r"X\((\d+)\)", pic)
        if m:
            size = int(m.group(1))
            return DataType.STRING, size, None, None, False

        # PIC A(n) — alpha
        m = re.match(r"A\((\d+)\)", pic)
        if m:
            size = int(m.group(1))
            return DataType.ALPHA, size, None, None, False

        # PIC S9(n)V9(m) — signed decimal
        m = re.match(r"S9\((\d+)\)V9\((\d+)\)", pic)
        if m:
            precision = int(m.group(1))
            scale = int(m.group(2))
            return DataType.DECIMAL, precision + scale, precision, scale, True

        # PIC S9(n) — signed integer
        m = re.match(r"S9\((\d+)\)", pic)
        if m:
            size = int(m.group(1))
            return DataType.INTEGER, size, size, None, True

        # Fallback: count characters
        if "9" in pic:
            count = pic.count("9")
            return DataType.INTEGER, count, count, None, pic.startswith("S")
        if "X" in pic:
            count = pic.count("X")
            return DataType.STRING, count, None, None, False

        return DataType.STRING, None, None, None, False

    def _get_child_text(self, node, child_type: str) -> str | None:
        """Get text of first child with given type."""
        for child in node.children:
            if child.type == child_type:
                return self._text(child)
        return None

    # ── PROCEDURE DIVISION ───────────────────────────────────────

    # Statement node types that appear as children of procedure_division
    _STATEMENT_TYPES = frozenset({
        "compute_statement", "display_statement", "stop_statement",
        "move_statement", "accept_statement", "perform_statement",
        "perform_statement_call_proc",
        "if_header", "if_statement", "evaluate_statement",
        "open_statement", "close_statement",
        "read_statement", "write_statement",
        "rewrite_statement", "delete_statement",
        "string_statement", "unstring_statement",
        "inspect_statement", "go_to_statement",
        "exit_statement", "continue_statement",
    })

    def _build_procedure_division(self, node) -> list[IRProcedure]:
        """Convert PROCEDURE DIVISION into IRProcedures."""
        procedures: list[IRProcedure] = []
        current_name: str | None = None
        current_body: list[IRStatement] = []

        # Collect if-header children into a virtual if block
        if_children: list[object] = []  # tree-sitter nodes
        in_if = False

        children = list(node.children)

        i = 0
        while i < len(children):
            child = children[i]

            if child.type == "paragraph_header":
                # Flush any pending if block
                if in_if and if_children:
                    stmt = self._build_if_from_parts(if_children)
                    if stmt:
                        current_body.append(stmt)
                    if_children = []
                    in_if = False

                # Save previous paragraph
                if current_name is not None:
                    procedures.append(IRProcedure(
                        name=current_name,
                        body=current_body,
                    ))
                header_text = self._text(child).rstrip(".")
                current_name = header_text.strip()
                current_body = []

            elif child.type == "if_header":
                # Start collecting IF block parts
                if in_if and if_children:
                    stmt = self._build_if_from_parts(if_children)
                    if stmt:
                        current_body.append(stmt)
                if_children = [child]
                in_if = True

            elif child.type == "END_IF" or child.type == "end_if":
                if_children.append(child)
                stmt = self._build_if_from_parts(if_children)
                if stmt:
                    current_body.append(stmt)
                if_children = []
                in_if = False

            elif in_if:
                if_children.append(child)

            elif child.type in self._STATEMENT_TYPES:
                stmt = self._build_statement(child)
                if stmt is not None:
                    current_body.append(stmt)

            i += 1

        # Flush remaining if block
        if in_if and if_children:
            stmt = self._build_if_from_parts(if_children)
            if stmt:
                current_body.append(stmt)

        # Save last paragraph
        if current_name is not None:
            procedures.append(IRProcedure(
                name=current_name,
                body=current_body,
            ))

        return procedures

    def _build_if_from_parts(self, parts: list) -> IRCondition | None:
        """Build an IRCondition from if_header + body parts."""
        condition_text = ""
        then_body: list[IRStatement] = []
        else_body: list[IRStatement] = []
        in_else = False

        for part in parts:
            if part.type == "if_header":
                # Extract condition from expr child
                for sub in part.children:
                    if sub.type == "expr":
                        condition_text = self._text(sub).strip()
            elif part.type == "else_header":
                in_else = True
            elif part.type in ("END_IF", "end_if"):
                pass  # end marker
            elif part.type in self._STATEMENT_TYPES:
                stmt = self._build_statement(part)
                if stmt:
                    if in_else:
                        else_body.append(stmt)
                    else:
                        then_body.append(stmt)

        return IRCondition(
            kind="condition",
            expression=condition_text,
            then_body=then_body,
            else_body=else_body,
            position=IRPosition(line=parts[0].start_point[0] + 1, column=parts[0].start_point[1] + 1) if parts else None,
        )

    def _build_statement(self, node) -> IRStatement | None:
        """Convert a statement node to the appropriate IRStatement."""
        if node.type == "compute_statement":
            return self._build_compute(node)
        elif node.type == "move_statement":
            return self._build_move(node)
        elif node.type == "display_statement":
            return self._build_display(node)
        elif node.type == "accept_statement":
            return self._build_accept(node)
        elif node.type in ("perform_statement", "perform_statement_call_proc"):
            return self._build_perform(node)
        elif node.type == "if_statement":
            return self._build_if(node)
        elif node.type == "evaluate_statement":
            return self._build_evaluate(node)
        elif node.type in ("open_statement", "close_statement",
                           "read_statement", "write_statement",
                           "rewrite_statement", "delete_statement"):
            return self._build_file_op(node)
        elif node.type == "stop_statement":
            return None
        elif node.type == "go_to_statement":
            return IRCall(
                kind="call",
                target=self._text(node).replace("GO TO", "").replace("GO", "").strip(),
                position=self._pos(node),
            )
        else:
            return IRStatement(
                kind=node.type,
                position=self._pos(node),
            )

    def _build_compute(self, node) -> IRAssignment:
        """COMPUTE target = expression."""
        target_name = None
        source_expr = None

        for child in node.children:
            if child.type == "arithmetic_x":
                target_name = self._text(child).strip()
            elif child.type == "expr":
                source_expr = self._text(child).strip()

        return IRAssignment(
            kind="assign",
            target=IRVariable(name=target_name or "UNKNOWN"),
            source=source_expr or "",
            is_move=False,
            position=self._pos(node),
        )

    def _build_move(self, node) -> IRAssignment:
        """MOVE source TO target."""
        parts = self._text(node).replace("MOVE", "", 1).strip()
        # Simple MOVE: "MOVE X TO Y"
        m = re.match(r"(.+?)\s+TO\s+(.+)", parts, re.IGNORECASE)
        source = m.group(1).strip() if m else parts
        target = m.group(2).strip() if m else "UNKNOWN"

        return IRAssignment(
            kind="assign",
            target=IRVariable(name=target),
            source=source,
            is_move=True,
            position=self._pos(node),
        )

    def _build_display(self, node) -> IRStatement:
        """DISPLAY — capture as output statement."""
        items = []
        for child in node.children:
            if child.type not in ("DISPLAY",):
                items.append(self._text(child))

        return IRStatement(
            kind="output",
            position=self._pos(node),
        )

    def _build_accept(self, node) -> IRStatement:
        """ACCEPT — capture as input statement."""
        return IRStatement(
            kind="input",
            position=self._pos(node),
        )

    def _build_perform(self, node) -> IRStatement:
        """PERFORM — direct call or loop."""
        text = self._text(node)

        # PERFORM UNTIL
        m = re.match(r"PERFORM\s+UNTIL\s+(.+)", text, re.IGNORECASE)
        if m:
            return IRLoop(
                kind="loop",
                condition=m.group(1).strip(),
                loop_type="until",
                position=self._pos(node),
            )

        # PERFORM VARYING
        m = re.match(r"PERFORM\s+VARYING\s+(\w+)\s+FROM\s+(\S+)\s+TO\s+(\S+)(?:\s+BY\s+(\S+))?", text, re.IGNORECASE)
        if m:
            return IRLoop(
                kind="loop",
                loop_type="perform_varying",
                vary_var=m.group(1),
                vary_from=m.group(2),
                vary_to=m.group(3),
                vary_by=m.group(4) or "1",
                position=self._pos(node),
            )

        # Simple PERFORM paragraph-name
        # Look for perform_procedure > label child
        for child in node.children:
            if child.type == "perform_procedure":
                for sub in child.children:
                    if sub.type == "label":
                        return IRCall(
                            kind="call",
                            target=self._text(sub).strip(),
                            position=self._pos(node),
                        )
                # Fallback: use text of perform_procedure
                return IRCall(
                    kind="call",
                    target=self._text(child).strip(),
                    position=self._pos(node),
                )
            elif child.type == "qualified_word":
                return IRCall(
                    kind="call",
                    target=self._text(child).strip(),
                    position=self._pos(node),
                )

        # Fallback: first word after PERFORM
        words = text.split()
        if len(words) > 1:
            return IRCall(
                kind="call",
                target=words[1].strip("."),
                position=self._pos(node),
            )

        return IRStatement(kind="perform", position=self._pos(node))

    def _build_if(self, node) -> IRCondition:
        """IF/ELSE — condition with then/else bodies."""
        condition_text = ""
        then_body: list[IRStatement] = []
        else_body: list[IRStatement] = []
        in_else = False

        for child in node.children:
            if child.type == "condition" or child.type == "expr":
                condition_text = self._text(child).strip()
            elif child.type == "else":
                in_else = True
            elif child.type in ("compute_statement", "move_statement",
                                "display_statement", "accept_statement",
                                "perform_statement", "if_statement",
                                "stop_statement", "go_to_statement"):
                stmt = self._build_statement(child)
                if stmt is not None:
                    if in_else:
                        else_body.append(stmt)
                    else:
                        then_body.append(stmt)

        return IRCondition(
            kind="condition",
            expression=condition_text,
            then_body=then_body,
            else_body=else_body,
            position=self._pos(node),
        )

    def _build_evaluate(self, node) -> IRSwitch:
        """EVALUATE — switch/case."""
        subject = ""
        cases: list[tuple[str, list[IRStatement]]] = []
        default_body: list[IRStatement] = []

        current_case_value = None
        current_case_body: list[IRStatement] = []
        in_when = False
        in_other = False

        for child in node.children:
            if child.type == "expr":
                subject = self._text(child).strip()
            elif child.type == "when_clause":
                # Save previous case
                if current_case_value is not None:
                    cases.append((current_case_value, current_case_body))

                in_when = True
                in_other = False
                current_case_value = ""
                current_case_body = []

                for sub in child.children:
                    if sub.type in ("condition", "expr", "value_item"):
                        current_case_value = self._text(sub).strip()
                    elif sub.type in ("compute_statement", "move_statement",
                                      "display_statement", "perform_statement"):
                        stmt = self._build_statement(sub)
                        if stmt:
                            current_case_body.append(stmt)

            elif child.type == "when_other":
                in_other = True
                in_when = False
                # Save last case
                if current_case_value is not None:
                    cases.append((current_case_value, current_case_body))
                    current_case_value = None

                for sub in child.children:
                    if sub.type in ("compute_statement", "move_statement",
                                    "display_statement", "perform_statement"):
                        stmt = self._build_statement(sub)
                        if stmt:
                            default_body.append(stmt)

        # Save last case if no WHEN-OTHER
        if current_case_value is not None:
            cases.append((current_case_value, current_case_body))

        return IRSwitch(
            kind="switch",
            subject=subject,
            cases=cases,
            default=default_body,
            position=self._pos(node),
        )

    def _build_file_op(self, node) -> IRFileOperation:
        """OPEN/CLOSE/READ/WRITE/REWRITE/DELETE."""
        text = self._text(node)
        op = node.type.replace("_statement", "").upper()
        file_name = ""

        # Try to find the file name (usually a qualified_word)
        for child in node.children:
            if child.type == "qualified_word":
                file_name = self._text(child).strip()
                break

        if not file_name:
            # Fallback: extract first word-like token after the operation keyword
            words = text.split()
            for w in words[1:]:
                w = w.strip(".,;")
                if w.isalnum() or "-" in w:
                    file_name = w
                    break

        mode = None
        if "INPUT" in text.upper():
            mode = "input"
        elif "OUTPUT" in text.upper():
            mode = "output"
        elif "I-O" in text.upper():
            mode = "io"
        elif "EXTEND" in text.upper():
            mode = "extend"

        return IRFileOperation(
            kind="file_op",
            operation=op,
            file_name=file_name,
            mode=mode,
            position=self._pos(node),
        )
