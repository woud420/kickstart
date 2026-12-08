# Kickstart self-adoption

Date: 2026-10-17

Kickstart records its own existing repository as a manually adopted Python CLI
using schema 4.0. The manifest enables the same read-only adoption and derived
export consumers used by generated repositories. It does not claim that this
repository was generated from a current CLI template. Authoring a 3.0 manifest
as a migration fixture was not chosen; legacy migration coverage stays in its
dedicated fixtures.

## Recorded identity and lifecycle

The manifest records the package name from `pyproject.toml`, a Python `cli`
using Typer and the `modular-cli` vocabulary with command adapters under
`src/cli` and the entrypoint `src/cli/main.py` (the package script
`src.cli.main:app`), a local CLI with a Python package artifact, and lifecycle
commands that name existing Makefile targets. It claims no deployment command,
provider target, service extension or knowledge adapter; optional binary
packaging is an existing build target, not an artifact field.

- `operation_root` is omitted: generation, stack policy, telemetry and other
  behavior span existing modules rather than one `src/operations` directory.
  The repository's authored agent map remains the detailed map.
- `generated_by` is `unknown`. The manifest is authored for adoption, so a
  current generator version or revision would invent historical provenance.

## Ownership boundary

The repository keeps its authored documentation. Recorded documentation and
the custom CI workflow are seeds, other unlisted files also stay user-owned,
and no fences are inserted. The manifest and Makefile have the structural
`manifest-shape` and `make-check` roles. This is a declared adoption boundary,
not a way to suppress missing fences in a managed scaffold: ownership must
describe who maintains each file. How adoption scopes fence readiness to
recorded ownership is in [adoption tiers](../contracts/adoption-tiers.md).

`kickstart plan --json` enumerates the standard projection targets and reports
these authored files `not-managed`
([Plan Follows Recorded Ownership](plan-follows-recorded-ownership.md));
`kickstart plan --ownership --json` inspects the recorded boundary. Neither
rewrites them.

## Enforcement

`make adopt-check`, part of `make check`, requires the checked-in manifest and
runs the read-only adoption check; the explicit file requirement matters
because ordinary adoption accepts a conformant repository without a manifest.
Integration tests validate the manifest identity against package metadata,
dry-run every recorded lifecycle target, check read-only adoption, and export
Backstage twice on a scratch copy with identical bytes. The result is a
`Component` named `kickstart` with type `tool` and the anonymous owner and
experimental lifecycle defaults; a real catalog registration needs its own
owner and lifecycle decision. The scratch catalog is not checked in or
registered anywhere.
