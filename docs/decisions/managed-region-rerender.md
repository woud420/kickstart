# Managed Region Re-render

Date: 2026-12-01

Status: accepted.

## Decision

`kickstart adopt` takes the narrowest slice of the adopt write path: it
re-renders the **whole fenced regions kickstart already owns** to the current
standard. Bare `kickstart adopt` is a dry run, `--apply` writes, and
`--check` keeps its read-only report. Scope is the one `amend` and
`adopt --check` use. The only write outside a fence is the architecture
README's Layout carry-over, below. It never creates a manifest, a file or a
fence, never touches a Makefile, a workflow or a seed, and never merges. The
[command contract](../contracts/managed-region-rerender.md) defines what is
written, the actions, exit codes and JSON.

A finding on one doc does not stop the other regions from being written:
unlike `amend`, no manifest write depends on the regions, so nothing requires
all-or-nothing.

[Adopt Creates Docs Added to the Standard](adopt-creates-added-docs.md)
(2026-12-06) narrows this record: `adopt --apply` also creates
`docs/README.md` and `docs/ideas/README.md` where no ownership record covers
them and nothing is at their path, and adds their ownership entries to a
manifest that has an ownership map. Those docs and that manifest write form
their own all-or-nothing unit; the regions stay independent of it.
[Plans and Root Placement](plans-and-root-placement.md) (2026-12-08) adds
`docs/plans/README.md` to those docs.

## Why

[Architecture map ownership](architecture-map-ownership.md) changed the
standard render of `docs/architecture/README.md`, so every repository
generated before that change reports `content-drift`, and the documented
remedy was a hand edit inside the fence, which the
[fence contract](docs-ownership-fences.md) tells projects not to do. The same
happens whenever the standard render of any managed doc changes.

Options considered:

- **Keep the documented hand edit.** Rejected. It asks projects to edit inside
  a fence, and it recurs with every change to the standard.
- **Put the write in `kickstart upgrade`.** Rejected. `upgrade` replaces the
  installed binary and never has a repository in hand.
- **The full adopt write path**: create the manifest, insert fences, reconcile
  co-owned Makefile and CI content. Not accepted here. It is the broader
  proposal in the [scaffold metadata review](scaffold-metadata-architecture-review.md)
  §6, whose go/no-go is still open.
- **Re-render the whole regions kickstart already owns, nothing else.**
  Chosen. It is the review's §4 boundary, "whole fenced regions are
  kickstart's to replace", applied with mechanisms kickstart already trusts:
  pure projections, fail-closed fences and the guarded replace. Planning stays
  the default and writes need an explicit apply flag, matching `migrate` and
  `amend`.

## The Layout carry-over

Before the list moved out of the fence, kickstart wrote the architecture
README's `## Layout` list inside it. Replacing that fence whole would delete a
list the project owns, and the project would have to rebuild it from git
history, so the carry-over moves the fenced section below the fence instead.
It is one named, typed step (`carry_layout_over` in
`src/generator/changes/region_rerender.py`), not a general heuristic. For a README
kickstart 0.4.6 wrote and the project did not change, the result is
byte-identical to what the current generator writes.

## Consequences

- `content-drift` details in `plan --ownership`, `kickstart drift` and the
  `adopt --check` drift report name `kickstart adopt --apply` as the fix.
- Creating a manifest, inserting fences into pre-fence files, and writing
  co-owned Makefile or CI content stay undecided.
- A later standard change that moves content out of a fence again needs its
  own named carry-over and record; this one does not generalize.
