"""Configuration management for LegacyBridge."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel


class Config(BaseModel):
    """Application configuration."""

    # LLM settings
    llm_provider: str = "openai"
    llm_model: str = "gpt-4o"
    llm_api_base: str | None = None
    llm_api_key: str | None = None

    # Translation settings
    target_language: str = "python"
    temperature: float = 0.1
    max_tokens: int = 4096

    # Validation settings
    auto_validate: bool = True
    validation_timeout: int = 30

    # Output settings
    generate_report: bool = False
    preserve_comments: bool = True

    @classmethod
    def load(cls) -> Config:
        """Load from config file + env vars."""
        cfg = cls()
        # Override from env vars
        if key := os.environ.get("LEGACYBRIDGE_API_KEY"):
            cfg.llm_api_key = key
        if provider := os.environ.get("LEGACYBRIDGE_LLM_PROVIDER"):
            cfg.llm_provider = provider
        if model := os.environ.get("LEGACYBRIDGE_LLM_MODEL"):
            cfg.llm_model = model
        if base := os.environ.get("LEGACYBRIDGE_LLM_API_BASE"):
            cfg.llm_api_base = base
        return cfg
