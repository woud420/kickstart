"""`kickstart adopt` without --check: preview managed regions re-rendered and docs new to the standard, or write them."""

from pathlib import Path
from typing import NoReturn

import typer
from rich import print
from rich.markup import escape

from src.cli.failures import exit_with_error
from src.generator.changes.region_rerender import RerenderReport, apply_rerender, plan_rerender
from src.utils.errors import RegionRerenderError


def rerender_regions(path: Path, apply: bool, json_output: bool) -> NoReturn:
    """Plan, and with ``apply`` write, every region that differs from the current standard and every doc to create."""
    try:
        report = plan_rerender(path)
        if apply:
            report = apply_rerender(report)
    except RegionRerenderError as error:
        exit_with_error(error, code=2)
    if json_output:
        # Machine-readable output bypasses rich, which wraps lines and reads brackets as markup.
        typer.echo(report.to_json(), nl=False)
    else:
        _print_report(report)
    raise typer.Exit(code=0 if report.complete else 1)


def _print_report(report: RerenderReport) -> None:
    print(f"Managed regions for {escape(str(report.root))}: {'applied' if report.applied else 'dry run'}")
    for entry in report.entries:
        color = "red" if entry.finding else "green"
        detail = f" ({escape(entry.detail)})" if entry.detail else ""
        print(f"  [{color}]{entry.action}[/]  {escape(entry.target)}{detail}")
        if entry.diff and not report.applied:
            typer.echo(entry.diff, nl=False)
    writes = escape(", ".join(report.writes))
    if not report.writes:
        print("Nothing to re-render; no file was written.")
    elif report.applied:
        print(f"Wrote {writes}.")
    else:
        print(f"Ready; pass --apply to write {writes}.")
    if report.findings:
        targets = escape(", ".join(entry.target for entry in report.findings))
        print(
            f"[red]Left for the project:[/] {targets}. This command never fences or repairs a managed doc, "
            "and creates only docs new to the standard where nothing occupies their path."
        )
