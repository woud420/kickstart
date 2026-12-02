"""Human and JSON output for bounded persisted-ownership planning and per-path lookup."""

from pathlib import Path
import typer
from rich import print
from rich.markup import escape

from src.cli.failures import exit_with_error
from src.generator.ownership_check import inspect_ownership
from src.generator.ownership_lookup import lookup_ownership
from src.utils.errors import OwnershipLookupError, OwnershipPlanTargetError


def ownership_plan(path: Path, json_output: bool) -> None:
    try:
        report = inspect_ownership(path)
    except OwnershipPlanTargetError as error:
        exit_with_error(error, code=2)
    if json_output:
        typer.echo(report.to_json(), nl=False)
    else:
        print(f"Ownership plan for {escape(str(report.root))}")
        if not report.recorded:
            print("Ownership is unrecorded; current files were not classified.")
        for entry in report.entries:
            print(f"  {escape(entry.status)}  {escape(entry.target)} ({escape(entry.detail)})")
            if entry.diff:
                typer.echo(entry.diff, nl=False)
        print(f"Generated-once seeds excluded: {report.seeds_excluded}")
    raise typer.Exit(code=0 if report.in_sync else 1)


def ownership(
    paths: list[str] = typer.Argument(..., help="Files to look up, relative to the current directory"),
    json_output: bool = typer.Option(False, "--json", help="Emit a machine-readable report"),
    staged: bool = typer.Option(False, "--staged", help="Read the paths and their manifests from the git index"),
) -> None:
    """Look up whether each path is kickstart-managed and in sync (read-only).

    Each path resolves to its nearest enclosing `.kickstart/scaffold.json`, so one
    call answers across a system's child projects. Exit codes: 0 = nothing
    drifted (seed and unmanaged paths are clean), 1 = at least one managed path
    drifted, 2 = usage error (no paths, or an unreadable or invalid manifest).
    """
    try:
        lookup = lookup_ownership(paths, Path.cwd(), staged=staged)
    except OwnershipLookupError as error:
        exit_with_error(error, code=2)
    if json_output:
        # Machine-readable output must bypass rich: console printing wraps
        # long lines and interprets bracketed path segments as markup.
        typer.echo(lookup.to_json(), nl=False)
    else:
        print(f"Ownership lookup ({'git index' if staged else 'working tree'})")
        for answer in lookup.paths:
            color = "red" if answer.status == "drifted" else "green"
            facts: str = answer.classification
            if answer.ownership_status and answer.ownership_status != answer.status:
                facts += f", {answer.ownership_status}"
            if answer.status in {"drifted", "unmanaged"}:
                facts += f": {answer.detail}"
            print(f"  [{color}]{answer.status:<11}[/] {escape(answer.path)} ({escape(facts)})")
            if answer.diff:
                typer.echo(answer.diff, nl=False)
    raise typer.Exit(code=0 if lookup.in_sync else 1)
