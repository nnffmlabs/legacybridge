from __future__ import annotations


class LegacyBridgeError(Exception):
    """Base exception for LegacyBridge failures."""


class ParseError(LegacyBridgeError):
    """Raised when source parsing fails."""

    def __init__(self, errors: list[dict[str, int | str]], filename: str = "<input>") -> None:
        self.errors = errors
        self.filename = filename
        detail = "; ".join(
            f"line {error.get('line')}, column {error.get('column')}: {error.get('message')}"
            for error in errors
        )
        message = f"Failed to parse {filename}"
        if detail:
            message = f"{message}: {detail}"
        super().__init__(message)


class TranslationError(LegacyBridgeError):
    """Raised when translation or LLM execution fails."""


class ValidationError(LegacyBridgeError):
    """Raised when validation fails."""
