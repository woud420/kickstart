"""Documentation and repository adoption commands; only `adopt --apply` writes (src/cli/adopt_apply.py)."""

from pathlib import Path

import typer
from rich import print
from rich.markup import escape

from src.cli.adopt_apply import rerender_regions
from src.cli.drift import print_drift
from src.cli.failures import exit_with_error
from src.cli.ownership import ownership_plan
from src.generator.inspection.adoption import AdoptionTargetError, inspect_repo
from src.generator.inspection.docs_plan import DocsPlanTargetError, inspect_docs
from src.utils.errors import DriftTargetError


def plan(
    path: Path = typer.Argument(Path("."), help="Repository to inspect"),
    ownership: bool = typer.Option(False, "--ownership", help="Inspect only the persisted ownership index"),
    json_output: bool = typer.Option(False, "--json", help="Emit a machine-readable report"),
) -> None:
    """Show how managed docs differ from the standard's render (read-only).

    Compares each fenced managed doc against what the current standard would
    render from `.kickstart/scaffold.json`. A doc the ownership map records as
    a seed, or does not record, is the project's own: it is listed as
    not-managed and never compared. `--ownership` instead checks the
    persisted regions and structural facts, excluding generated-once seeds.
    Exit codes: 0 = in sync, 1 = drift
    or structural findings, 2 = usage error (no repo or no plannable manifest).
    """
    if ownership:
        ownership_plan(path, json_output)
        return
    try:
        report = inspect_docs(path)
    except DocsPlanTargetError as error:
        exit_with_error(error, code=2)

    if json_output:
        # Machine-readable output bypasses rich, which wraps lines and reads brackets as markup.
        typer.echo(report.to_json(), nl=False)
    else:
        print(f"[bold]Docs plan for {escape(str(report.root))}[/]")
        for entry in report.entries:
            if entry.status == "in-sync":
                suffix = f" (profile: {escape(entry.profile)})" if entry.profile else ""
                print(f"  [green]{entry.status}[/]  {escape(entry.target)}{suffix}")
            elif entry.ok:
                print(f"  [green]{entry.status}[/]  {escape(entry.target)} ({escape(entry.detail)})")
            else:
                print(f"  [red]{entry.status}[/]  {escape(entry.target)} ({escape(entry.detail)})")
                if entry.diff:
                    typer.echo(entry.diff, nl=False)

    raise typer.Exit(code=0 if report.in_sync else 1)


def adopt(
    path: Path = typer.Argument(Path("."), help="Existing repository to check or re-render"),
    check: bool = typer.Option(False, "--check", help="Report standard-artifact status without writing"),
    apply: bool = typer.Option(False, "--apply", help="Write the regions, docs and manifest entries the dry run shows"),
    json_output: bool = typer.Option(False, "--json", help="Emit a machine-readable report"),
) -> None:
    """Check a repo against the standard, or re-render the managed regions kickstart owns.

    --check reports standard artifacts, recorded scaffold drift and
    root-level spec or plan files (SPEC.md, rust-spec.md, PLAN-*.md) without
    writing. Exit codes: 0 = repo matches the standard, 1 = gaps found,
    2 = usage error.

    Without --check, adopt is a dry run: it prints each managed region whose
    fenced content differs from the current standard, with its diff, and writes
    nothing. --apply writes them. It needs a valid .kickstart/scaffold.json and
    never inserts a fence or writes outside one, except to move an older
    architecture README's fenced Layout list below the fence. The only files it
    creates are docs added to the standard after ownership was recorded
    (docs/README.md, docs/ideas/README.md, docs/plans/README.md) that no
    ownership record covers and nothing occupies; it records each one when the
    manifest has an ownership map. Exit codes:
    0 = nothing left for managed docs, 1 = a managed doc is missing, unfenced,
    malformed, unreadable or blocked and was left alone, 2 = usage error,
    missing or invalid manifest, or failed write.
    """
    if check and apply:
        print("[red]--check never writes; pass --check or --apply, not both.[/]")
        raise typer.Exit(code=2)
    if not check:
        rerender_regions(path, apply, json_output)

    try:
        report = inspect_repo(path)
    except (AdoptionTargetError, DriftTargetError) as error:
        exit_with_error(error, code=2)

    if json_output:
        # Machine-readable output bypasses rich, which wraps lines and reads brackets as markup.
        typer.echo(report.to_json(), nl=False)
    else:
        print(f"[bold]Adoption check for {escape(str(report.root))}[/]")
        level_color = "green" if report.complete else "red"
        print(
            f"  [{level_color}]level[/]   achieved: {escape(report.achieved_level)} / "
            f"claimed: {escape(report.claimed_level)}"
        )
        for status in report.artifacts:
            if status.ok:
                print(f"  [green]ok[/]      {escape(status.path)}")
            else:
                print(f"  [red]needed[/]  {escape(status.path)} ({escape(status.issue)})")
        for name in report.misplaced:
            print(f"  [red]move[/]    {escape(name)} (specifications and plans live under docs/, not at the root)")

        if report.drift is not None:
            print_drift(report.drift)

    raise typer.Exit(code=0 if report.complete else 1)
