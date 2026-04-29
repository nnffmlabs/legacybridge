# LegacyBridge

AI-powered legacy code translator — **COBOL → Python**.

Translates COBOL source files into idiomatic, functionally equivalent Python code using a hybrid AST + LLM approach with automated semantic validation.

## Features

- 🔍 **COBOL-85 parsing** via tree-sitter (NIST-tested grammar)
- 🧠 **LLM-powered translation** with configurable provider (OpenAI, Anthropic, Ollama)
- ✅ **Semantic validation** — auto-generated pytest suite verifies correctness
- 🔌 **Plugin architecture** — designed for RPG, Fortran, and future languages
- 🖥️ **CLI** — simple commands with Rich output

## Installation

```bash
pip install -e ".[dev]"
```

## Usage

### Translate COBOL to Python

```bash
# Translate to stdout
legacybridge translate bank.cbl

# Translate to file with validation
legacybridge translate bank.cbl -o bank.py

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
COBOL Source → tree-sitter Parser → IR (JSON) → LLM Translation → Python Code
                                         ↓
                                  Semantic Validator
                                  (auto-generated tests)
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
