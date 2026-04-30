"""Translation engine — converts IR to Python via AST emitter + optional LLM."""
from __future__ import annotations

from legacybridge.config import Config
from legacybridge.ir.models import IRDocument
from legacybridge.translator.postprocessor import clean_output
from legacybridge.translator.python_emitter import PythonEmitter


class TranslationResult:
    """Result of a translation run."""

    def __init__(
        self,
        source_code: str,
        ir_snapshot: str,
        prompt_used: str,
        model_used: str,
        stages: dict[str, str] | None = None,
    ) -> None:
        self.source_code = source_code
        self.ir_snapshot = ir_snapshot
        self.prompt_used = prompt_used
        self.model_used = model_used
        self.stages = stages or {}


_REFINEMENT_PROMPT = (
    "You are an expert COBOL-to-Python code refiner. "
    "You receive structurally correct but non-idiomatic Python code that was "
    "machine-generated from COBOL source.\n\n"
    "Your task:\n"
    "1. Improve variable names where COBOL conventions remain (e.g., ws_interest → interest)\n"
    "2. Add type hints and docstrings to all functions\n"
    "3. Add proper error handling (try/except for file I/O)\n"
    "4. Use Python idioms (pathlib, f-strings, context managers where appropriate)\n"
    "5. Preserve ALL business logic exactly — do NOT change any calculation or control flow\n"
    "6. Add comments explaining the original COBOL intent where unclear\n"
    "7. Output ONLY the improved Python code, no explanations\n\n"
    "Original COBOL source for reference:\n{cobol_source}\n"
)


class TranslationEngine:
    """Translates IR to Python using AST emitter + optional LLM refinement.

    Pipeline:
        Stage 1 (deterministic): IR → PythonEmitter → structurally correct Python
        Stage 2 (optional): LLM refines the emitted code for idiomatic Python
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config.load()
        self._emitter = PythonEmitter()
        self._llm_caller = self._get_llm_caller()

    def translate(
        self,
        ir: IRDocument,
        refine: bool = True,
        cobol_source: str | None = None,
    ) -> TranslationResult:
        """Translate IR to Python code.

        Args:
            ir: The intermediate representation to translate.
            refine: Whether to use LLM refinement (Stage 2).
            cobol_source: Original COBOL source for LLM context.
        """
        stages: dict[str, str] = {}

        # Stage 1: Deterministic AST emission
        ast_code = self._emitter.emit(ir)
        stages["ast"] = ast_code

        # Stage 2: Optional LLM refinement
        prompt_used = ""
        model_used = "python-emitter"

        if refine and self._llm_available():
            prompt = self._build_refinement_prompt(ast_code, cobol_source)
            refined_code = self._llm_caller(prompt)
            final_code = clean_output(
                refined_code,
                program_id=ir.metadata.program_id,
                source_file=ir.source_file,
            )
            stages["refined"] = final_code
            prompt_used = prompt
            model_used = self.config.llm_model
        else:
            final_code = ast_code

        return TranslationResult(
            source_code=final_code,
            ir_snapshot=ir.model_dump_json(),
            prompt_used=prompt_used,
            model_used=model_used,
            stages=stages,
        )

    def _llm_available(self) -> bool:
        """Check if an LLM caller is configured."""
        return self._llm_caller is not self._dummy_caller

    def _build_refinement_prompt(
        self, ast_code: str, cobol_source: str | None
    ) -> str:
        """Build prompt for LLM refinement stage."""
        source_ref = cobol_source or "(not available)"
        system = _REFINEMENT_PROMPT.format(cobol_source=source_ref)
        user = (
            f"Improve the following machine-generated Python code:\n\n"
            f"```python\n{ast_code}\n```"
        )
        return f"{system}\n\n{user}"

    def _get_llm_caller(self):
        """Get the LLM call function based on config."""
        try:
            import litellm
        except ImportError:
            return self._dummy_caller

        # Check if we have actual credentials
        if not self.config.llm_api_key and not self.config.llm_model:
            return self._dummy_caller

        def litellm_caller(prompt: str) -> str:
            import litellm as llm

            messages = [
                {"role": "system", "content": "You are a code refinement assistant."},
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

            response = llm.completion(**kwargs)
            return response.choices[0].message.content

        return litellm_caller

    @staticmethod
    def _dummy_caller(prompt: str) -> str:
        """Fallback caller when no LLM is available."""
        return "# Translation requires an LLM provider.\npass\n"
