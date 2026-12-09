# Adopt Creates Docs Added to the Standard

Date: 2026-12-06

Status: accepted.

## Decision

`kickstart adopt --apply` creates and records the managed docs that joined the
standard after kickstart began recording ownership: `docs/README.md`
(`docs-index`) and `docs/ideas/README.md` (`ideas-readme`). The list is closed
and named once, `DOCS_ADDED_AFTER_OWNERSHIP` in
`src/generator/manifest/managed_artifacts.py`. Every other missing managed doc is still
reported and left alone.

[Plans and Root Placement](plans-and-root-placement.md) (2026-12-08) adds
`docs/plans/README.md` (`plans-readme`) to the list. Everything below applies
to it as it does to the other two.

A doc on the list is created only when no ownership record covers its path
and nothing (a file, a directory or a symlink) is at that path. It is written
exactly as generation writes it. When the manifest has an `ownership` map,
`"<path>": "<artifact id>"` is added to it and nothing else in the manifest
changes. A manifest without ownership records (a migrated one) is not written:
it has no map to add to, and `adopt` does not invent one. The created docs
and the manifest are one unit: if any part fails, the docs and directories the
run created are removed. A parent path that is a symlink or not a directory
blocks the doc instead. The
[command contract](../contracts/managed-region-rerender.md) defines the
actions, the dry run and the apply contract.

This narrows two accepted records. [Managed Region Re-render](managed-region-rerender.md)
said `adopt` never creates a file and writes no manifest;
[Manifest Amendment](manifest-amendment.md) called `amend` the one manifest
write outside migration. `adopt` still never creates a manifest or a fence and
never changes a recorded fact.

## Why

kickstart 0.4.6 and older generated neither doc, and their manifests do not
list them. After the standard added them, `adopt --apply` re-rendered
`AGENTS.md` to point to both but created neither. `adopt --check` stayed at
exit 1 for the missing `docs/ideas/`, `plan` reported both `would-create`, and
no command printed their content. A doc copied by hand is not in the ownership
map, so later changes to its wording would never reach it.

Options considered:

- **Keep the hand copy.** Rejected. Every repository repeats the same copy from
  a freshly generated project, and the copy stays outside the map, so it never
  receives a later change to the standard.
- **Create the docs without recording them.** Rejected. It saves the copy, but
  the docs stay unrecorded files that `plan --ownership`, `drift` and `adopt`
  never check or re-render.
- **Create and record them.** Chosen. A repository nobody edited ends where a
  fresh generation with the same inputs starts: the same manifest bytes and the
  same fenced regions.

The general adopt write path, which would create a manifest, insert fences into
pre-fence files and reconcile co-owned Makefile and CI content, stays
undecided ([scaffold metadata review](scaffold-metadata-architecture-review.md)
§6). This decision does not extend to other missing managed docs.

## New to the standard, or removed by the project

A doc is created only when the ownership map says nothing about its path:

| Ownership map | At the path | Result |
| --- | --- | --- |
| path not listed | nothing | `create`, then `created`: written and recorded |
| path not listed | a file, a directory or a symlink | `not-managed`: the project's own, never written |
| path listed as `seed` | anything | `not-managed`: never created or written |
| path listed as the managed doc | nothing | `missing`: the project removed it; reported, never re-created |

### Manifests without ownership records

A migrated manifest has no ownership map, and every kickstart that generates
these docs records ownership. A doc missing there was never generated, so it is
new to the standard and is created. With nothing recorded, the file itself
says whose it is:

| At the path | Result |
| --- | --- |
| nothing | `create`, then `created`: written, not recorded |
| a file with kickstart's fence for the doc | in scope: `current`, or `rerender` when it differs from the standard |
| any other file, a directory or a symlink | `not-managed`: the project's own, never written |

A doc the project deletes is created again by the next `adopt --apply`,
because nothing records that it was removed.

## Declining a doc

A project that does not want one of these docs records its path as `seed` in
`.kickstart/scaffold.json`, for example `"docs/README.md": "seed"`. `adopt`
then never creates it, and `plan`, `plan --ownership`, `drift` and `adopt`
never check it. A project that already keeps its own `docs/README.md` needs to
do nothing: an existing file is never written or recorded.

An explicitly empty ownership map lists neither path, so a repository that
claims no managed regions is offered both docs too. The dry run shows them
before anything is written, and `seed` declines them.

A manifest without ownership records has no place for `seed`. A project there
keeps its own file at the path, which is never written, or the doc is created
again.

## Consequences

- `adopt --apply` writes the manifest, and only to add these ownership entries.
- After `adopt --apply`, a repository an older kickstart generated and nobody
  edited passes `adopt --check`, `plan`, `plan --ownership`, `drift` and
  `adopt`, and its manifest is byte-identical to a fresh generation's. Its
  project-owned `## Layout` list in `docs/architecture/README.md` is not
  touched and lacks the `docs/ideas/` line.
- A repository whose manifest has no ownership records gets both docs too and
  then passes `adopt --check`, `plan` and `adopt`. Its manifest is untouched,
  so `plan --ownership` and `drift` still report the unrecorded ownership.
- A project that removes one of these docs together with its ownership entry
  gets it back on the next `adopt --apply`; recording `seed` is the way to
  decline it.
- Adding a doc to the closed list is its own decision, with tests.
