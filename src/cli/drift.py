"""Standalone scaffold drift command and the adoption report's shared renderer."""

from pathlib import Path

from rich import print
from rich.markup import escape
import typer

from src.cli.failures import exit_with_error
from src.generator.inspection.drift import DriftReport, inspect_drift
from src.generator.inspection.fact_check import FactStatus
from src.utils.errors import DriftTargetError


_FACT_COLORS: dict[FactStatus, str] = {"supported": "green", "unsupported": "red", "unchecked": "yellow"}


def _print_facts(report: DriftReport) -> None:
    if not report.facts:
        print("Recorded facts: none")
        return
    print("Recorded facts:")
    for fact in report.facts:
        print(f"  [{_FACT_COLORS[fact.status]}]{fact.status}[/] {escape(fact.fact)}: {escape(fact.value)}")
        if fact.status == "unsupported":
            print(f"    expected any of: {escape(', '.join(item.describe() for item in fact.expected))}")
        print(f"    {escape(fact.detail)}")


def print_drift(report: DriftReport) -> None:
    print(f"Drift check for {escape(str(report.root))}")
    if not report.recorded:
        print("Ownership is unrecorded; drift coverage is unavailable.")
    for entry in report.entries:
        color = "green" if entry.ok else "red"
        print(f"  [{color}]{entry.status}[/] {escape(entry.artifact_class)}: {escape(entry.target)}")
        if entry.detail:
            print(f"    {escape(entry.detail)}")
        if entry.diff:
            typer.echo(entry.diff, nl=False)
    print(f"Generated-once seeds excluded: {report.seeds_excluded}")
    _print_facts(report)


def drift(
    path: Path = typer.Argument(Path("."), help="Repository to inspect"),
    json_output: bool = typer.Option(False, "--json", help="Emit a machine-readable report"),
) -> None:
    """Check recorded scaffold ownership and recorded-fact evidence without writing. Exit 0 = clean, 1 = findings or unavailable coverage, 2 = usage error."""
    try:
        report = inspect_drift(path)
    except DriftTargetError as error:
        exit_with_error(error, code=2)
    if json_output:
        typer.echo(report.to_json(), nl=False)
    else:
        print_drift(report)
    raise typer.Exit(code=0 if report.in_sync else 1)
