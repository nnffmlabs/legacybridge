"""Translation engine — converts IR to Python via LLM."""
from __future__ import annotations

from legacybridge.config import Config
from legacybridge.ir.models import IRDocument
from legacybridge.translator.postprocessor import clean_output


class TranslationResult:
    """Result of a translation run."""

    def __init__(
        self,
        source_code: str,
        ir_snapshot: str,
        prompt_used: str,
        model_used: str,
    ) -> None:
        self.source_code = source_code
        self.ir_snapshot = ir_snapshot
        self.prompt_used = prompt_used
        self.model_used = model_used


_SYSTEM_PROMPT = (
    "You are an expert COBOL-to-Python translator. "
    "You receive structured intermediate representation (IR) in JSON format "
    "and produce clean, idiomatic Python 3.11+ code.\n\n"
    "Rules:\n"
    "- Use decimal.Decimal for all monetary and decimal calculations\n"
    "- Use dataclasses for record structures (DATA DIVISION items)\n"
    "- Add type hints to all functions and variables\n"
    "- Generate idiomatic Python, not line-by-line transliteration\n"
    "- Use pathlib for file operations\n"
    "- Use match/case for EVALUATE where appropriate\n"
    "- Preserve original business logic exactly\n"
    "- Include docstrings explaining what each function does\n"
    "- Output ONLY the Python code, no explanations\n"
)


class TranslationEngine:
    """Translates IR to Python using an LLM."""

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config.load()
        self._llm_caller = self._get_llm_caller()

    def translate(self, ir: IRDocument) -> TranslationResult:
        """Translate IR to Python code."""
        prompt = self._build_prompt(ir)
        raw_code = self._llm_caller(prompt)
        final_code = clean_output(
            raw_code,
            program_id=ir.metadata.program_id,
            source_file=ir.source_file,
        )
        return TranslationResult(
            source_code=final_code,
            ir_snapshot=ir.model_dump_json(),
            prompt_used=prompt,
            model_used=self.config.llm_model,
        )

    def _build_prompt(self, ir: IRDocument) -> str:
        """Build the translation prompt from IR."""
        sections: list[str] = []

        # Data structures
        if ir.data_sections:
            sections.append("## Data Structures (translate to Python dataclasses)")
            for section in ir.data_sections:
                sections.append(f"### {section.section_name}")
                for record in section.records:
                    fields_info = []
                    for f in record.fields:
                        fields_info.append(
                            f"  {f.name}: {f.data_type.value}"
                            f"{'(' + str(f.precision) + ',' + str(f.scale) + ')' if f.precision else ''}"
                        )
                    if fields_info:
                        sections.append(f"dataclass {record.name} (level {record.level}):\n" + "\n".join(fields_info))
                    else:
                        # Record with no sub-fields — treat as a simple variable
                        sections.append(f"# Variable: {record.name}")

        # Procedures
        if ir.procedures:
            sections.append("## Procedures (translate to Python functions)")
            for proc in ir.procedures:
                sections.append(f"### {proc.name}")
                for stmt in proc.body:
                    sections.append(f"  {stmt.kind}: {stmt.model_dump_json(exclude={'position'})}")

        if not sections:
            return "Translate the following empty COBOL program to a minimal Python script."

        return "\n\n".join(sections)

    def _get_llm_caller(self):
        """Get the LLM call function based on config."""
        try:
            import litellm
        except ImportError:
            # Fallback: return a dummy caller for testing
            return self._dummy_caller

        def litellm_caller(prompt: str) -> str:
            messages = [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
            kwargs: dict = {
                "model": self.config.llm_model,
                "messages": messages,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
            }
            if self.config.llm_api_key:
                kwargs["api_key"] = self.config.llm_api_key
            if self.config.llm_api_base:
                kwargs["api_base"] = self.config.llm_api_base

            response = litellm.completion(**kwargs)
            return response.choices[0].message.content

        return litellm_caller

    @staticmethod
    def _dummy_caller(prompt: str) -> str:
        """Fallback caller when no LLM is available."""
        return "# Translation requires an LLM provider.\npass\n"
