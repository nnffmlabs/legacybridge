# LegacyBridge

AI-powered legacy code translator — **COBOL → Python**.

Translates COBOL source files into idiomatic, functionally equivalent Python code using a **3-stage hybrid pipeline** with automated semantic validation.

## How It Works

1. **AST Emitter** (deterministic) — Generates structurally correct Python from the intermediate representation. No LLM, no hallucination risk.
2. **LLM Refiner** (optional) — Polishes the emitted code: adds type hints, docstrings, error handling, idiomatic Python patterns.
3. **Validator** — Auto-generates pytest suite to verify correctness.

## Features

- 🔍 **COBOL-85 parsing** via tree-sitter (NIST-tested grammar)
- 🏗️ **3-stage pipeline** — deterministic AST emitter → optional LLM refinement → validation
- 🧠 **LLM-powered refinement** with configurable provider (OpenAI, Anthropic, Ollama)
- ✅ **Semantic validation** — auto-generated pytest suite verifies correctness
- 🔌 **Plugin architecture** — designed for RPG, Fortran, and future languages
- 🖥️ **CLI** — simple commands with Rich output
- 📊 **134 tests** — unit + E2E, all passing

## Installation

```bash
pip install -e ".[dev]"
```

## Usage

### Translate COBOL to Python

```bash
# Translate to stdout (with LLM refinement)
legacybridge translate bank.cbl

# Translate to file with validation
legacybridge translate bank.cbl -o bank.py

# Emitter only (no LLM, deterministic output)
legacybridge translate bank.cbl --no-refine

# Show IR without translating
legacybridge translate bank.cbl --dry-run

# Skip validation
legacybridge translate bank.cbl --no-validate

# Verbose output
legacybridge translate bank.cbl -v
```

### Validate a Translation

```bash
legacybridge validate bank.cbl bank.py
```

### Inspect Source Structure

```bash
# Summary
legacybridge inspect bank.cbl

# JSON output
legacybridge inspect bank.cbl -f json
```

### Configuration

```bash
# List config
legacybridge config --list

# Set LLM provider
export LEGACYBRIDGE_LLM_PROVIDER=anthropic
export LEGACYBRIDGE_LLM_MODEL=claude-sonnet-4-20250514
export LEGACYBRIDGE_API_KEY=sk-...
```

## Architecture

```
COBOL Source → Preprocessor → tree-sitter Parser → IR (Pydantic)
                                                    ↓
                                            PythonEmitter (Stage 1)
                                            (deterministic AST → Python)
                                                    ↓
                                            LLM Refiner (Stage 2)
                                            (idiomatic Python polishing)
                                                    ↓
                                            Semantic Validator (Stage 3)
                                            (auto-generated pytest suite)
```

### Plugin System

```python
from legacybridge.plugins.base import ParserPlugin

class MyLanguagePlugin(ParserPlugin):
    language_name = "mylang"
    supported_extensions = [".ml"]

    def parse(self, source: str, filename: str = "<input>") -> IRDocument:
        # Parse and return IR
        ...
```

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Run tests
pytest tests/ -v
```

## License

MIT
