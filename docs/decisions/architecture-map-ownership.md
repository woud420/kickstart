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
  would surface as drift, and a kickstart run per directory change is the
  wrong owner for a project's map.
- **Record the generated directory list in the manifest and re-render from
  it.** Rejected. It needs a schema change, and the recorded list goes stale
  the same way the fenced one did, with no write path that changes the
  recorded list.
- **Let projects edit the list inside the fence.** Rejected. It contradicts
  the fence contract: kickstart may replace a fenced region whole, so edits
  inside it are lost.
- **Move the list outside the fence.** Chosen. The
  [fence contract](docs-ownership-fences.md) already says content outside a
  fence is user-owned and never read. Seeding the list there gives the
  project a correct starting point that it can keep current without touching
  a region kickstart owns.

## Start Here stays managed

Start Here is derivable from the manifest, so it stays inside the fence. A CLI
names its recorded `project.entrypoint`, and every kind other than a CLI or a
system points at `src/`. A system has no root entrypoint and no `src/`, so its
line points at the manifest's `composition.component_slots` record rather than
naming the slot directories: a project may remove an unused slot, and a fenced
line naming it would be false and uneditable.

## Consequences

- No schema change. `architecture-readme` stays the ownership tag, with the
  `fenced-content` check.
- Every managed doc is a pure function of the manifest:
  `managed_docs_projections(contract, project_name, profile)` in
  `src/generator/managed_docs/projections.py` re-renders all seven, and
  `architecture_readme_content(contract, project_name)` is the fence body. One
  function, `architecture_title`, gives the title to both generation and
  planning.
- Planning reads `project.name`. Every kickstart-written manifest records it
  and every supported schema declares it, so a manifest without it is a
  target error (exit 2), as for `kickstart export backstage`.
- A README generated before this decision reports `content-drift` until
  `kickstart adopt --apply` re-renders the fence and carries the old fenced
  Layout list below it
  ([Managed Region Re-render](../contracts/managed-region-rerender.md)).
