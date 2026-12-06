# Managed Region Re-render

`kickstart adopt [repo]` without `--check` is a dry run. It re-renders every
managed doc in scope from `.kickstart/scaffold.json`, the same render
`kickstart plan` compares against, and prints each managed doc's action and,
for each region that differs from the current standard, the diff `--apply`
would write. It writes nothing. `--apply` writes those regions.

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
  managed regions. A doc recorded as `seed`, or not recorded, is `not-managed`
  and never written. A manifest without ownership (a migrated one) keeps the
  legacy scope `adopt --check` uses, in which every managed doc except
  `docs/README.md` and `docs/ideas/README.md` is in scope.
- The one write outside a fence is the architecture README's Layout
  carry-over: when `docs/architecture/README.md` still holds its `## Layout`
  list inside the fence, as kickstart wrote it before the
  [list moved out](../decisions/architecture-map-ownership.md), the section's
  content moves, unchanged and in order, to directly below the `kickstart:end`
  marker under the project-owned note generation writes. If a `## Layout`
  section already exists below the fence, none is added and the fenced copy is
  dropped. The entry's detail says which.
- The manifest, seeds, Makefiles, workflows and every other file are never
  written. No file is created and no fence is inserted.

## Repositories generated before `docs/ideas/`

kickstart 0.4.6 and older generate neither `docs/README.md` nor `docs/ideas/`,
and their manifests do not record them. To bring such a repository to the
current standard:

1. Run `kickstart adopt REPO`, review the diffs, then `kickstart adopt REPO --apply`.
   It re-renders the `AGENTS.md`, `docs/decisions/README.md` and
   `docs/architecture/README.md` regions and reports the two new docs `not-managed`.
2. Create `docs/ideas/README.md` by hand: `adopt --check` requires `docs/ideas/`
   at [Level 1](adoption-tiers.md#level-1--conformant).
3. Optionally add `docs/README.md`, and a `docs/ideas/` line to the project-owned
   `## Layout` list in `docs/architecture/README.md`.

Both new docs stay project-owned: `plan --ownership`, `drift` and `adopt` never
check or write them, and `kickstart plan`, which compares against the full
standard, keeps reporting them `would-create` or `unfenced`.

## Actions

Every report has one entry per managed doc.

| Action | Finding | Meaning |
| --- | --- | --- |
| `rerender` | no | Dry run: `--apply` will replace the region. The entry carries the diff. |
| `rerendered` | no | `--apply` replaced the region. |
| `current` | no | The region already holds the current standard's render. |
| `not-managed` | no | Ownership records the file as a seed or does not record it; never written. |
| `missing` | yes | The managed file does not exist. Never created. |
| `unfenced` | yes | The file has no fence for this region. A fence is never inserted. |
| `malformed-markers` | yes | Fail-closed marker parsing rejected the file. |
| `unreadable` | yes | The file is not UTF-8, not a regular file, or reached through a symlink. |

Findings do not stop the other regions from being written.

## Exit codes

| Exit | Meaning |
| --- | --- |
| 0 | No finding: after the run (or, for a dry run, after `--apply`) nothing is left for the managed docs. Includes nothing to do. |
| 1 | At least one finding remains; this command does not fix it. Every other region was written (`--apply`) or would be (dry run). |
| 2 | Usage error, no report: `--check` with `--apply`, a missing target, a missing or invalid manifest (this command needs a valid one), a Worker manifest without `project.language` (record it with `kickstart migrate --language`), or a failed write. |

## Apply contract

Writes reuse the [migration apply contract](manifest-migration.md#apply-contract):
each planned file's bytes and identity are captured, every snapshot is checked
before the first write and again before each atomic replacement, symlinked
docs are refused, and permissions are preserved. A file changed since planning
fails the apply before anything is written. If a replacement still fails
partway, the regions already written hold the standard render; the error says
which, and rerunning the command finishes the rest. A second `--apply` writes
nothing.

## JSON

`--json` emits `{"root", "mode", "complete", "writes", "entries"}`: `mode` is
`dry-run` or `apply`, `complete` is false when a finding remains, `writes`
lists the files the dry run would write or the apply wrote, and each entry has
`artifact`, `target`, `action`, `detail` and `diff` (a unified diff from
`current/<target>` to `standard/<target>`, empty when nothing is written).
