# Managed Region Re-render

Date: 2026-12-01

Status: proposed with the pull request that adds `kickstart adopt --apply`.
Merging that pull request accepts this record.

## Decision

`kickstart adopt` gets its first write. It is the narrowest slice of the adopt
write path, not the whole of it:

```bash
kickstart adopt [REPO]           # dry run: every managed region that differs from the current standard, with its diff
kickstart adopt [REPO] --apply   # write those regions
kickstart adopt [REPO] --check   # unchanged: the read-only conformance and drift report
```

- It writes only **whole fenced regions kickstart already owns**. Every managed
  doc in scope whose fenced content differs from the current standard's render
  (`managed_docs_projections`, the render `kickstart plan` compares against) is
  replaced inside the fence it already has.
- Scope is the one `amend` and `adopt --check` use. With recorded ownership,
  only docs recorded as managed regions; a doc tagged `seed`, or not recorded,
  is never written. With unrecorded ownership (a migrated manifest), every
  managed doc.
- **One exception** to "kickstart only writes inside its fences": the
  architecture README's Layout carry-over, below. It appends content that
  kickstart itself generated and that a plain re-render would destroy.
- It never creates a manifest or a missing file, never inserts a fence into an
  unfenced file, never touches a Makefile, a workflow or any seed, and never
  merges. A managed doc that is missing, unfenced, malformed or unreadable is
  left alone and reported, and the command exits 1. Every other region is
  still written: unlike `amend`, no manifest write depends on the regions, so
  nothing requires all-or-nothing.
- It plans by default and writes only with `--apply`, through the
  snapshot-guarded replacement `migrate` and `amend` use. A second `--apply`
  writes nothing.
- It needs a valid `.kickstart/scaffold.json`; without one it exits 2 and
  writes nothing.

The [command contract](../contracts/managed-region-rerender.md) lists the
actions, exit codes and JSON report.

## Why

[Architecture map ownership](architecture-map-ownership.md) changed the
standard render of `docs/architecture/README.md`: the fence now holds only
manifest-derived content and the `## Layout` list sits below it. Every
repository generated before that change reports `content-drift`, and the
documented remedy was a hand edit inside the fence, which is exactly what the
[fence contract](docs-ownership-fences.md) tells projects not to do. The same
happens whenever the standard render of any managed doc changes: every
existing repository drifts, and the only fix was to copy the expected side of
the diff into the fence by hand.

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
  pure projections, fail-closed fences and the guarded replace. The adopt
  write path's one recorded decision, that writes need an explicit apply flag
  and planning is the default, is kept: bare `adopt` is the dry run, matching
  `migrate` and `amend`.

## The Layout carry-over

Before the list moved out of the fence, kickstart wrote the architecture
README's `## Layout` list inside it. Since that change the list is the
project's to maintain. Replacing the old fence whole would delete the list,
and the project would have to rebuild it from git history. The carry-over is
one named, typed step (`carry_layout_over` in
`src/generator/region_rerender.py`), not a general heuristic:

- It applies only to `docs/architecture/README.md`, and only when its fence
  contains a `## Layout` heading line.
- The section runs from that heading to the next level-1 or level-2 heading
  inside the fence, or to the fence's end. Its content is moved verbatim, in
  order, with surrounding blank lines trimmed; an edit a project made inside
  the section survives. An empty section moves nothing.
- The content lands directly below the `kickstart:end` line, as generation
  writes it: a blank line, `## Layout`, the project-owned note, a blank line,
  then the entries. Whatever was already below the fence follows unchanged.
- If a `## Layout` heading already exists anywhere below the fence, nothing is
  added and the fenced copy is dropped: the project keeps its own list. The
  dry run's diff shows the removal.

For a README kickstart 0.4.6 wrote and the project did not change, the result
is byte-identical to the README the current generator writes.

## Boundaries

- **Scaffold metadata review §4.** Kickstart owns whole fenced regions;
  everything else goes to the human. This command writes those regions and,
  once per legacy README, the carry-over. It does not re-derive the managed
  envelope or reconcile co-owned files.
- **Ownership persistence** ([scaffold ownership](../contracts/scaffold-ownership.md)).
  The `ownership` map is read, never written. Seeds are never written.
- **Fences.** A region is replaced whole. Drifted content inside it is
  overwritten, and the dry run shows everything that will be. A managed doc
  that is missing, unfenced, malformed or reached through a symlink is
  reported, never created, fenced or followed.
- **The rest of the adopt write path.** Nothing else is accepted by this
  record: creating a manifest, inserting fences into pre-fence files, and
  writing co-owned Makefile or CI content stay undecided.

## Consequences

- Moving a repository to a newer kickstart is: upgrade the binary, run
  `kickstart plan REPO` to see what the new standard changes, then
  `kickstart adopt REPO --apply` to apply it. Afterwards `kickstart plan`,
  `kickstart drift` and `adopt --check` report the managed docs in sync.
- An edit made inside a fence has a supported remedy instead of a manual copy.
- `content-drift` details in `plan --ownership`, `kickstart drift` and the
  `adopt --check` drift report name `kickstart adopt --apply` as the fix.
- A later standard change that moves content out of a fence again needs its
  own named carry-over and record; this one does not generalize.
