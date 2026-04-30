"""LegacyBridge CLI — command-line interface."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

from legacybridge.config import Config
from legacybridge.exceptions import ParseError, TranslationError, ValidationError
from legacybridge.ir.models import IRDocument
from legacybridge.plugins.cobol.parser import COBOLParserPlugin
from legacybridge.plugins.registry import PluginRegistry
from legacybridge.translator.engine import TranslationEngine
from legacybridge.validator.semantic import SemanticValidator

app = typer.Typer(
    name="legacybridge",
    help="AI-powered legacy code translator (COBOL → Python)",
    no_args_is_help=True,
)
console = Console()

# Global plugin registry
_registry = PluginRegistry()
_registry.register(COBOLParserPlugin())


def _load_config() -> Config:
    return Config.load()


@app.command()
def translate(
    source: Path = typer.Argument(..., help="Source file to translate", exists=True),
    output: Path | None = typer.Option(None, "-o", "--output", help="Output file (default: stdout)"),
    language: str | None = typer.Option(None, "-l", "--language", help="Source language (auto-detected)"),
    validate_flag: bool = typer.Option(True, "--validate/--no-validate", help="Run semantic validation"),
    refine_flag: bool = typer.Option(True, "--refine/--no-refine", help="Use LLM refinement (Stage 2)"),
    report: bool = typer.Option(False, "--report", help="Generate translation report"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show IR without translating"),
    verbose: bool = typer.Option(False, "-v", "--verbose", help="Verbose output"),
) -> None:
    """Translate a legacy source file to Python."""
    config = _load_config()

    # Detect plugin
    try:
        if language:
            plugin = _registry.get(language)
        else:
            plugin = _registry.detect(source)
    except KeyError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    # Parse
    try:
        source_text = source.read_text(encoding="utf-8")
        with Progress(SpinnerColumn(), TextColumn("[bold blue]Parsing..."), console=console, transient=True):
            ir = plugin.parse(source_text, filename=str(source))
    except ParseError as e:
        console.print(f"[red]Parse error:[/red] {e}")
        raise typer.Exit(code=1)

    if verbose:
        console.print(Panel(
            f"Program: {ir.metadata.program_id or 'unknown'}\n"
            f"Data sections: {len(ir.data_sections)}\n"
            f"Records: {sum(len(s.records) for s in ir.data_sections)}\n"
            f"Procedures: {len(ir.procedures)}",
            title="Parsed IR",
        ))

    if dry_run:
        console.print_json(ir.model_dump_json(indent=2))
        raise typer.Exit(code=0)

    # Translate
    try:
        engine = TranslationEngine(config)
        with Progress(SpinnerColumn(), TextColumn("[bold blue]Translating..."), console=console, transient=True):
            result = engine.translate(ir, refine=refine_flag, cobol_source=source_text)
    except TranslationError as e:
        console.print(f"[red]Translation error:[/red] {e}")
        raise typer.Exit(code=1)

    # Validate
    if validate_flag:
        validator = SemanticValidator(timeout=config.validation_timeout)
        with Progress(SpinnerColumn(), TextColumn("[bold blue]Validating..."), console=console, transient=True):
            validation = validator.validate(ir, result.source_code)

        if validation.is_passing:
            console.print(f"[green]✅ Validation: {validation.summary()}[/green]")
        else:
            console.print(f"[yellow]⚠️  Validation: {validation.summary()}[/yellow]")
            if verbose and validation.errors:
                for err in validation.errors[:5]:
                    console.print(f"  [dim]{err}[/dim]")

        if report:
            report_path = output.with_suffix(".report.json") if output else Path("translation_report.json")
            report_data = {
                "source_file": str(source),
                "program_id": ir.metadata.program_id,
                "model_used": result.model_used,
                "validation": {
                    "total": validation.total_tests,
                    "passed": validation.passed,
                    "failed": validation.failed,
                    "confidence": validation.confidence_score,
                },
            }
            report_path.write_text(json.dumps(report_data, indent=2))
            console.print(f"[dim]Report saved to {report_path}[/dim]")

    # Output
    if output:
        output.write_text(result.source_code, encoding="utf-8")
        console.print(f"[green]Translated to {output}[/green]")
    else:
        console.print(result.source_code)

    # Exit code: 0 success, 2 if validation failed
    if validate_flag and not validation.is_passing:
        raise typer.Exit(code=2)


@app.command()
def validate(
    source: Path = typer.Argument(..., help="Original source file", exists=True),
    translated: Path = typer.Argument(..., help="Translated Python file", exists=True),
) -> None:
    """Validate a translation against the original source."""
    config = _load_config()

    # Parse original
    try:
        plugin = _registry.detect(source)
    except KeyError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    try:
        ir = plugin.parse(source.read_text(), filename=str(source))
    except ParseError as e:
        console.print(f"[red]Parse error:[/red] {e}")
        raise typer.Exit(code=1)

    # Read translated
    translated_code = translated.read_text(encoding="utf-8")

    # Validate
    validator = SemanticValidator(timeout=config.validation_timeout)
    report = validator.validate(ir, translated_code)

    console.print(report.summary())
    if report.errors:
        console.print("\n[yellow]Errors:[/yellow]")
        for err in report.errors[:10]:
            console.print(f"  {err}")

    raise typer.Exit(code=0 if report.is_passing else 2)


@app.command()
def inspect(
    source: Path = typer.Argument(..., help="Source file to inspect", exists=True),
    fmt: str = typer.Option("summary", "-f", "--format", help="Output: summary, ast, ir, json"),
) -> None:
    """Inspect source file structure (AST/IR summary)."""
    try:
        plugin = _registry.detect(source)
    except KeyError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(code=1)

    try:
        ir = plugin.parse(source.read_text(), filename=str(source))
    except ParseError as e:
        console.print(f"[red]Parse error:[/red] {e}")
        raise typer.Exit(code=1)

    if fmt == "json":
        console.print_json(ir.model_dump_json(indent=2))
    elif fmt == "ir":
        console.print_json(ir.model_dump_json(indent=2))
    else:
        # Summary
        console.print(Panel(
            f"[bold]Program:[/bold] {ir.metadata.program_id or 'unknown'}\n"
            f"[bold]Author:[/bold] {ir.metadata.author or 'unknown'}\n"
            f"[bold]Language:[/bold] {ir.source_language}\n"
            f"[bold]Data sections:[/bold] {len(ir.data_sections)}\n"
            f"[bold]Records:[/bold] {sum(len(s.records) for s in ir.data_sections)}\n"
            f"[bold]Procedures:[/bold] {len(ir.procedures)}",
            title=f"Inspection: {source.name}",
        ))

        for section in ir.data_sections:
            console.print(f"\n[bold cyan]{section.section_name}[/bold cyan]")
            for record in section.records:
                console.print(f"  Level {record.level}: {record.name}")

        for proc in ir.procedures:
            stmt_count = len(proc.body)
            console.print(f"\n[bold cyan]{proc.name}[/bold cyan] ({stmt_count} statements)")
            for stmt in proc.body:
                console.print(f"  [{stmt.kind}]", style="dim")


@app.command()
def config_cmd(
    set_key: str | None = typer.Option(None, "--set", help="Set config: key=value"),
    get_key: str | None = typer.Option(None, "--get", help="Get config value"),
    list_all: bool = typer.Option(False, "--list", help="List all config"),
) -> None:
    """View or modify configuration."""
    cfg = _load_config()

    if set_key:
        key, _, value = set_key.partition("=")
        if not key or not value:
            console.print("[red]Error:[/red] Use --set key=value")
            raise typer.Exit(code=1)
        if hasattr(cfg, key):
            setattr(cfg, key, value)
            console.print(f"Set {key} = {value}")
        else:
            console.print(f"[red]Unknown config key: {key}[/red]")
            raise typer.Exit(code=1)
    elif get_key:
        if hasattr(cfg, get_key):
            console.print(str(getattr(cfg, get_key)))
        else:
            console.print(f"[red]Unknown config key: {get_key}[/red]")
            raise typer.Exit(code=1)
    elif list_all:
        for key, value in cfg.model_dump().items():
            display = value if key != "llm_api_key" or not value else "***"
            console.print(f"  {key} = {display}")
    else:
        console.print("Use --list, --get <key>, or --set key=value")


# Register config command with a name that doesn't conflict
app.registered_commands[-1].name = "config"
