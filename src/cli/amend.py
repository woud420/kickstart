"""Explicit command that corrects one recorded scaffold fact and re-renders its managed regions."""

from pathlib import Path

import typer
from rich import print
from rich.markup import escape

from src.cli.failures import exit_with_error
from src.generator.changes.manifest_amend import (
    AMENDABLE_FACTS,
    BLOCKING_STATUSES,
    AmendAction,
    apply_amendment,
    describe_value,
    plan_amendment,
)
from src.utils.errors import ManifestAmendError

AMEND_EPILOG = (
    "Amendable facts: "
    + ", ".join(fact.name for fact in AMENDABLE_FACTS)
    + ". List facts take comma-separated values. Exit codes: 0 = ready plan, applied, or already at the value;"
    " 1 = blocked (a dependent managed doc is missing, unfenced, malformed or unreadable); 2 = invalid request,"
    " unusable manifest or failed apply."
)


def _request(set_value: str | None, unset: str | None) -> tuple[str, str | None]:
    if (set_value is None) == (unset is None):
        raise ManifestAmendError("pass exactly one of --set FACT=VALUE or --unset FACT")
    if unset is not None:
        return unset, None
    assert set_value is not None
    fact, separator, value = set_value.partition("=")
    if not separator or not value:
        raise ManifestAmendError("--set takes FACT=VALUE, for example --set extensions.auth=jwt")
    return fact, value


def amend(
    path: Path = typer.Argument(Path("."), help="Repository whose recorded scaffold fact should change"),
    set_value: str | None = typer.Option(None, "--set", metavar="FACT=VALUE", help="Record VALUE for FACT"),
    unset: str | None = typer.Option(None, "--unset", metavar="FACT", help="Remove FACT's recorded value"),
    apply: bool = typer.Option(False, "--apply", help="Write the manifest and the dependent managed regions"),
    expected_sha256: str | None = typer.Option(
        None, "--expected-sha256", help="Require the source hash from a reviewed plan"
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit the plan, regions and action as JSON"),
) -> None:
    """Plan a change to one recorded scaffold fact; write it and its managed regions with --apply."""
    try:
        fact, value = _request(set_value, unset)
        plan = plan_amendment(path, fact, value)
        action: AmendAction
        if plan.blocked:
            action = "blocked"
        elif apply:
            action = apply_amendment(plan, expected_sha256=expected_sha256)
        else:
            action = "already-current" if plan.already_current else "planned"
    except ManifestAmendError as error:
        exit_with_error(error, code=2)
    if json_output:
        typer.echo(plan.to_json(action), nl=False)
    else:
        print(f"Manifest amendment for {escape(str(plan.root))}: {escape(action)}")
        print(
            f"  {escape(plan.fact)}: {escape(describe_value(plan.current))} -> {escape(describe_value(plan.requested))}"
        )
        for region in plan.regions:
            color = "red" if region.status in BLOCKING_STATUSES else "green"
            detail = f" ({escape(region.detail)})" if region.detail else ""
            print(f"  [{color}]{region.status}[/]  {escape(region.target)}{detail}")
        if action == "already-current":
            print(f"{escape(plan.fact)} already records that value; nothing to apply.")
        elif action == "unchanged":
            print(f"{escape(plan.fact)} already records that value; nothing was written.")
        elif action == "blocked":
            print("Blocked: a dependent managed region cannot be re-rendered; nothing was written.")
        elif action == "applied":
            print(f"Wrote {escape(', '.join(snapshot.target for snapshot, _ in plan.writes))}.")
        else:
            typer.echo(plan.diff, nl=False)
            print("Ready; pass --apply to write the manifest and re-render the dependent regions.")
    raise typer.Exit(code=1 if action == "blocked" else 0)
