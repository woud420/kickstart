# Architecture Map Ownership

Date: 2026-12-01

## Decision

`docs/architecture/README.md` has two owners, split at its ownership fence.

- **kickstart owns the fence**, and the fence holds only what the manifest
  records: the title (from `project.name`, the kind and the Worker execution
  profile), the intro, Selected Capabilities (from `extensions`) and Start
  Here. `kickstart plan`, `plan --ownership`, `kickstart drift` and
  `adopt --check` byte-compare it with the current standard's render, like
  every other managed doc.
- **The project owns the layout list.** Generation writes the `## Layout`
  section once, below the `kickstart:end` marker, from the directories it
  created. Its first line says the list is the project's to maintain and that
  kickstart neither checks nor rewrites it. kickstart never reads it again.

## Why

The layout list used to sit inside the fence. It was a snapshot of the
directories at generation time, so it went stale as soon as a project removed
or added a directory. The project was not allowed to correct it, because
fenced regions are whole-block replaced, and `kickstart plan` checked only that
the fence existed, so nothing reported the stale list. A system generated with
kickstart 0.4.6 and stripped of unused scaffolding still listed
`infra/terraform/`, `libs/`, `tools/` and `data/postgres/`.

The outcome required is that the map is either verifiably current or owned by
the project, never uneditable and unchecked. Options considered:

- **Derive the list from the live tree.** Rejected. The fence would then
  depend on current files rather than recorded data, every directory change
  would surface as drift, and the only fix would be re-rendering the fence,
  which needs a write command kickstart does not have.
- **Record the generated directory list in the manifest and re-render from
  it.** Rejected. It needs a schema change, and the recorded list goes stale
  the same way the fenced one did, again with no write path to refresh it.
- **Let projects edit the list inside the fence.** Rejected. It contradicts
  the fence contract: kickstart may replace a fenced region whole, so edits
  inside it are lost.
- **Move the list outside the fence.** Chosen. The
  [fence contract](docs-ownership-fences.md) already says content outside a
  fence is user-owned and never read. Seeding the list there gives the
  project a correct starting point that it can keep current without touching
  a region kickstart owns.

With nothing unrecorded left inside it, the fence is byte-compared like every
other managed doc. The presence-only exception for this file ends.

## Start Here stays managed

Start Here is derivable from the manifest, so it stays inside the fence. Its
entrypoint line is now true for every kind:

- a CLI names its recorded `project.entrypoint`;
- a system has no root entrypoint and no `src/`. The line says so and points
  at the manifest's `composition.component_slots` record rather than naming
  the slot directories, because a project may remove an unused slot (the
  0.4.6 example removed `libs/` and `tools/`) and a fenced line naming it
  would be false and uneditable, the problem this record solves;
- every other kind points at `src/`, its application source.

## Consequences

- No schema change. `architecture-readme` stays the ownership tag; its check
  is now `fenced-content`. The docs-plan `presence-only` status and the
  `fenced-presence` ownership check no longer exist. Structural checks of the
  manifest, Makefile and workflows still report `presence-only`.
- Every managed doc is a pure function of the manifest:
  `managed_docs_projections(contract, project_name, profile)` in
  `src/generator/projections.py` re-renders all seven, and
  `architecture_readme_content(contract, project_name)` is the fence body.
- The title comes from one function, `architecture_title`, used by both
  generation and planning. It reproduces the earlier per-kind titles.
- Planning reads `project.name`. Every kickstart-written manifest records it
  and every supported schema declares it, so a manifest without it is a
  target error (exit 2), as it already was for `kickstart export backstage`.
- The layout list is no longer checked by anything. That is the point: it is
  the project's prose.

## Existing repositories: one-time step

A README generated before this change still has the Layout list inside its
fence. After upgrading kickstart, `kickstart plan` reports `content-drift` for
`docs/architecture/README.md` with a diff, and `kickstart drift` and
`adopt --check` report it `changed`, exactly as for any managed doc after the
standard changes. To resolve it once:

1. Move the `## Layout` heading and its list from inside the fence to below
   `<!-- kickstart:end architecture-readme -->`. Remove entries for
   directories that no longer exist. The list is the project's from now on.
2. Run `kickstart plan`. If the file still reports `content-drift`, the
   remaining diff is the standard's own change (for a system, the entrypoint
   line). Make the fenced region read as the diff's `expected/` side: replace
   each `+` line with the matching `-` line. This aligns the region with the
   standard render; it is not a customization.
3. Run `kickstart plan` and `kickstart adopt --check` again. Both are clean.

After that, removing or adding a directory needs only an edit to the list
below the fence.

## Scope

This record covers the architecture README's fenced content and how planning
treats it. The fence mechanism (`src/generator/markers.py`) and the other
managed docs are unchanged.
