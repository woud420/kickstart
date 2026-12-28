# Managed Region Re-render

`kickstart adopt [repo]` without `--check` is a dry run. It re-renders every
managed doc in scope from `.kickstart/scaffold.json`, the same render
`kickstart plan` compares against, and prints each managed doc's action and,
for each region that differs from the current standard and each doc it would
create, the diff `--apply` would write. It writes nothing. `--apply` writes
those regions and creates those docs.

```bash
kickstart plan ./api                  # what the new standard changes
kickstart adopt ./api                 # what --apply would write, file by file
kickstart adopt ./api --apply         # write it
kickstart adopt ./api --apply --json
```

Use it after upgrading kickstart, or to restore a fenced region someone edited,
instead of editing inside a fence. `adopt --check` keeps its read-only
[conformance report](adoption-tiers.md); `--check` and `--apply` together are
a usage error. The decision and its boundaries are recorded in
[Managed Region Re-render](../decisions/managed-region-rerender.md).

## What is written

- Each managed region in scope is replaced whole inside the fence it already
  has; bytes outside the fence are preserved.
- Scope follows recorded ownership: only docs the `ownership` map records as
  managed regions. A doc recorded as `seed`, or not recorded and present, is
  `not-managed` and never written. A manifest without ownership (a migrated
  one) keeps the legacy scope `adopt --check` uses, in which every managed doc
  except `docs/README.md`, `docs/ideas/README.md` and `docs/plans/README.md`
  is in scope. Each of those three is also in scope there while its file
  carries kickstart's fence for it; any other file at its path is
  `not-managed`.
- The docs added to the standard after ownership recording began,
  `docs/README.md`, `docs/ideas/README.md` and `docs/plans/README.md`, are
  created when no ownership record covers the path and nothing (a file, a
  directory or a symlink) is at the path. Each is written as generation writes
  it, with any missing parent directory. When the manifest has an `ownership` map,
  `"<path>": "<artifact id>"` is added to it; nothing else in the manifest
  changes, and it is rewritten in the serialisation generation uses. A
  manifest without ownership records is not written. A parent that is a
  symlink or not a directory, or a path that cannot be inspected, makes the
  doc `blocked`. The [decision](../decisions/adopt-creates-added-docs.md)
  explains how a doc new to the standard is told apart from one a project
  removed, and how a project declines one.
- Apart from creating those docs, the one write outside a fence is the
  architecture README's Layout carry-over: when `docs/architecture/README.md`
  still holds its `## Layout` list inside the fence, as kickstart wrote it
  before the [list moved out](../decisions/architecture-map-ownership.md), the
  section's content moves, unchanged and in order, to directly below the
  `kickstart:end` marker under the project-owned note generation writes. If a
  `## Layout` section already exists below the fence, none is added and the
  fenced copy is dropped. The entry's detail says which.
- Seeds, Makefiles, workflows and every other file are never written. The
  manifest is written only to record the docs created above, no other file is
  created, and no fence is inserted.

## What `kickstart plan` reports

`kickstart plan` compares exactly the docs this command would re-render or
create ([contract](plan-drift-scope.md)). A doc reported `not-managed` here is
`not-managed` there: its content is never compared and it does not affect
`plan`'s exit code. Once `--apply` has run without a finding, `plan` exits 0
whatever the ownership map records: every managed doc, some, none, or no map
at all. The reasons are in
[Plan Follows Recorded Ownership](../decisions/plan-follows-recorded-ownership.md).

## Repositories generated before a doc joined the standard

A repository generated before `docs/README.md`, `docs/ideas/` or `docs/plans/`
joined the standard lacks that doc, and its manifest does not record it;
kickstart 0.4.6 and older generate none of the three. `kickstart adopt REPO`
shows each missing doc as `create`, with its full content, next to the
regions it re-renders because the standard's wording changed with them
(`AGENTS.md`, `docs/README.md`, `docs/decisions/README.md` and
`docs/architecture/README.md`, as far as each differs), and
`kickstart adopt REPO --apply` writes all of it.

When the manifest records ownership, `--apply` also records each created doc
in the ownership map. For a repository nobody edited, `adopt --check`, `plan`,
`plan --ownership`, `drift` and `adopt` then exit 0, and the manifest is
byte-identical to a fresh generation's.

When the manifest has no ownership records (a migrated or schema 3.x one),
`--apply` creates the docs and leaves the manifest untouched. `adopt --check`,
`plan` and `adopt` then exit 0; `plan --ownership` and `drift` still report
that ownership is unrecorded. A later `adopt` keeps each doc current while it
carries kickstart's fence, and creates it again if it is deleted.

An explicitly empty ownership map claims no managed regions. `--apply` creates
and records each missing doc and re-renders nothing else. `plan` reports every
other managed doc `not-managed`, as this command does, and exits 0.

A `docs/README.md` the project already wrote stays the project's: it is
`not-managed`, never written and not recorded, while the other docs are still
created. `kickstart plan` reports it `not-managed` too.

One step remains manual: optionally add the `docs/ideas/` and `docs/plans/`
lines to the project-owned `## Layout` list in `docs/architecture/README.md`.
`adopt` never touches that list.

## Actions

Every report has one entry per managed doc.

| Action | Finding | Meaning |
| --- | --- | --- |
| `rerender` | no | Dry run: `--apply` will replace the region. The entry carries the diff. |
| `rerendered` | no | `--apply` replaced the region. |
| `create` | no | Dry run: `--apply` will create the doc and, when the manifest has an ownership map, record it there. The entry carries the whole doc as added lines. |
| `created` | no | `--apply` created the doc. The detail says whether it was recorded. |
| `current` | no | The region already holds the current standard's render. |
| `not-managed` | no | Ownership records the file as a seed, or does not record it and something is at its path; never written. |
| `missing` | yes | A managed file in scope does not exist. Never re-created. |
| `unfenced` | yes | The file has no fence for this region. A fence is never inserted. |
| `malformed-markers` | yes | Fail-closed marker parsing rejected the file. |
| `unreadable` | yes | The file is not UTF-8, not a regular file, or reached through a symlink. |
| `blocked` | yes | A doc to create has a parent that is a symlink or not a directory, or a path that cannot be inspected. Nothing is created. |

Findings do not stop the other regions from being written.

## Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | No finding: after the run (or, for a dry run, after `--apply`) nothing is left for the managed docs. Includes nothing to do. |
| 1 | At least one finding remains; this command does not fix it. Every other region was written (`--apply`) or would be (dry run). |
| 2 | Usage error, no report: `--check` with `--apply`, a missing target, a missing, invalid, symlinked or stale manifest, a Worker manifest without `project.language` (record it with `kickstart migrate --language`), or a failed write. |

## Apply contract

The manifest snapshot used to plan a run authorizes every write, even when
the manifest itself is absent from `writes`. Before the first write, `--apply`
checks that the manifest still has the same identity and bytes. Both the
manifest and its `.kickstart` directory must be free of symlinks. If a
project has since marked a doc as `seed`, the run stops without changing
any file.

Kickstart repeats the check immediately before each atomic replacement
and before creating each directory or doc. If ownership changes between
writes, the run stops at the next check and reports which regions it
already replaced. Rerun the command to plan against the new ownership.
These checks do not lock the project against concurrent writers.

Writes reuse the [migration apply contract](manifest-migration.md#apply-contract):
each planned file's bytes and identity are captured, every snapshot is checked
before the first write and again before each atomic replacement, symlinked
docs are refused, and permissions are preserved. A file changed since planning
fails the apply before anything is written. If a replacement still fails
partway, the regions already written hold the standard render; the error says
which, and rerunning the command finishes the rest. A second `--apply` writes
nothing.

The created docs and the manifest that records them are one unit, written
after the regions. Before the first write, every doc to create is also
checked to be still absent below plain directories,
so a doc that appeared since planning writes nothing. Each doc is created
exclusively, so a file that appears meanwhile is never overwritten. The new
manifest is validated against schema 4.0 and written last, through the
snapshot guard. If any part of the unit fails, the docs and directories the
run created are removed again, directories only while empty. The error
reports the manifest state, the regions already re-rendered and anything
that could not be removed. Kickstart leaves another writer's manifest
changes intact. The regions stay independent of the unit. For a manifest
without ownership records the unit is the created docs alone.

## JSON

`--json` emits `{"root", "mode", "complete", "writes", "entries"}`: `mode` is
`dry-run` or `apply`, `complete` is false when a finding remains, `writes`
lists the files the dry run would write or the apply wrote (docs in report
order, then `.kickstart/scaffold.json` when created docs are recorded), and each entry
has `artifact`, `target`, `action`, `detail` and `diff` (a unified diff from
`current/<target>` to `standard/<target>`, empty when nothing is written; for
`create` and `created`, the whole doc as added lines).
