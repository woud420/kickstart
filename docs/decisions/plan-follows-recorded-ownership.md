# Plan Follows Recorded Ownership

Date: 2026-12-08

Status: accepted.

## Decision

`kickstart plan` compares the managed docs `kickstart adopt` would re-render
or create, and reports every other managed doc `not-managed`. `not-managed` is
a clean status: the doc's content is never compared and it does not affect the
exit code. Both commands read the recorded scope through one function, and
tests compare the docs each one calls `not-managed`. The
[plan contract](../contracts/plan-drift-scope.md) has the scope table.

## Why

`plan` used to compare every managed doc with the full standard, whatever the
ownership map said. For a doc the map records as `seed` or does not record,
`adopt --apply` wrote nothing and reported `not-managed`, and `adopt --check`,
`plan --ownership` and `drift` exited 0. `plan` reported `content-drift`,
`unfenced` or `would-create` for the same doc and exited 1, and no kickstart
command cleared that result. Each release that changed a managed doc's wording
put more repositories into that state. Kickstart's own repository, whose
authored docs are [recorded as seeds](kickstart-self-adoption.md), was one of
them.

Options considered:

- **Keep comparing against the full standard and say how to converge.**
  Rejected. The only ways to converge are to hand-edit a file the manifest
  calls the project's own until it matches the standard, or to hand it to
  kickstart. A gate on `plan` fails until then, and the diagnostic calls a
  region "owned" that the manifest says is not.
- **Keep comparing, but exit 0 for docs outside the recorded scope.**
  Rejected. `content-drift` would then be a finding for one doc and a remark
  for another in the same report.
- **Follow recorded ownership, as `adopt` does.** Chosen. The manifest already
  says who maintains each file, and `adopt --check`, `plan --ownership` and
  `drift` already read it that way.

## Consequences

- `plan --json` has a new `not-managed` status. `in_sync` is true when every
  entry is `in-sync` or `not-managed`; a consumer that treats every status
  other than `in-sync` as a finding should read `in_sync` instead.
- `plan` no longer shows how a doc the project owns differs from the
  standard's render.
- A path recorded as `seed` with nothing at it was `would-create`, though no
  command creates it. It is now `not-managed`.
- Without ownership records, a project's own file at `docs/README.md`,
  `docs/ideas/README.md` or `docs/plans/README.md` was `unfenced`. It is now
  `not-managed`.
- `adopt`, `adopt --check`, `plan --ownership` and `drift` are unchanged.
