# Manifest Amendment

Date: 2026-12-01

Status: proposed with the ENG-944 pull request. Merging that pull request
accepts this record.

## Decision

kickstart gets one manifest write outside migration, in the narrowest form
that lets a project keep its recorded facts true:

```bash
kickstart amend [REPO] (--set FACT=VALUE | --unset FACT) [--apply] [--expected-sha256 HASH] [--json]
```

- It changes **one recorded fact** per invocation, chosen from a closed, typed
  list (`AMENDABLE_FACTS` in `src/generator/manifest_amend.py`). The value must
  be one the generators can record for that project kind and language, and the
  amended manifest must pass the schema-4.0 validator before anything is
  planned.
- It writes only `.kickstart/scaffold.json` and **whole fenced regions kickstart
  already owns** whose render depends on the fact. A region depends on the fact
  exactly when its render from the amended manifest differs from its render
  from the current one.
- It never touches seeds or content outside a fence, never inserts a fence,
  never creates or deletes a file, and never merges.
- It plans by default. `--apply` writes the reviewed plan through the
  snapshot-guarded, atomic, permission-preserving replacement that
  `kickstart migrate` uses, regions first and the manifest last.

The [command contract](../contracts/manifest-amendment.md) lists the facts,
values, actions and exit codes.

## Why

Before this record, nothing changed a recorded fact after generation.
`kickstart migrate` changes only the schema version and leaves a 4.0 manifest
byte-for-byte unchanged, `adopt` supports only `--check`, and `plan` and `drift`
are read-only. A service generated with `--auth jwt` that later replaced that
code still recorded `extensions.auth: jwt`. The only way to correct it was to
edit the JSON by hand, and that left the architecture README's fenced Selected
Capabilities section stale, so `kickstart plan` and `kickstart drift` reported
drift that the project was not allowed to fix: fenced text must not be edited
by hand.

Options considered:

- **Keep hand edits.** Rejected. Editing the manifest is unreviewed and
  unvalidated, and editing the fence breaks the
  [fence contract](docs-ownership-fences.md).
- **Add fact overrides to `migrate`.** Rejected. Migration is a schema
  conversion with its own resolution policy; mixing in arbitrary fact changes
  would blur both contracts.
- **A general reconciliation or `adopt` write path** that re-derives the whole
  managed envelope. Rejected here. That is the broader proposal in the
  [scaffold metadata review](scaffold-metadata-architecture-review.md) §6, whose
  go/no-go is still open. This record does not accept it.
- **One fact, its dependent regions, nothing else.** Chosen. It meets the
  outcome with the mechanisms kickstart already trusts: the schema validator,
  pure projections, fail-closed fences and the guarded replace.

## Boundaries

This record stays inside the boundaries earlier records set:

- **Scaffold metadata review.** Kickstart owns the managed envelope; whole
  fenced regions are its to replace and everything else goes to the human (§4).
  `amend` replaces only the regions whose render the one fact changes. It does
  not re-derive the envelope, reconcile co-owned files or touch the Makefile or
  CI workflows.
- **Ownership persistence boundary** ([scaffold ownership](../contracts/scaffold-ownership.md)).
  Ownership comes from generator write plans, never from current files. `amend`
  does not change the `ownership` map. A doc that ownership records as `seed`,
  or does not record, is not re-rendered. A manifest without ownership (a
  migrated one) uses the legacy fence scope `adopt --check` uses: every managed
  doc.
- **Seeds stay the project's.** Unsetting an extension does not remove its
  generated client, handler or tests. They were seeds from the first commit.
- **Fences.** A dependent region is replaced whole. If it had drifted, the plan
  shows everything that will be overwritten. A dependent doc that is missing,
  unfenced, malformed or reached through a symlink blocks the plan (exit 1)
  rather than being created, fenced or followed.

## Consequences

- Correcting a fact is a reviewed two-step change: read the plan's diff, then
  rerun with `--apply`, optionally binding it to the reviewed
  `source_sha256`, which covers the manifest and every dependent doc.
- Every snapshot is checked before the first write. If a replacement still
  fails partway, the re-rendered regions already written match the new value
  while the manifest keeps the old one. Rerunning the same command converges.
- On a project that was in sync, an apply leaves `kickstart plan` and
  `kickstart drift` in sync. Regions that do not depend on the fact keep
  whatever drift they had; `amend` is not a repair command.
- Adding an amendable fact is a registry entry with its rule and tests. It is a
  scope decision made case by case, not something the schema grants.

## Not decided here

- **Listing generated files that existed only for a removed fact.** Deferred.
  The generator's extension files are not one typed plan: Python writes them
  through `ExtensionManager` plus package markers whose need depends on the
  other extensions, and Rust and TypeScript write some of theirs inline in the
  generator. A definite list needs those plans consolidated first. That is the
  follow-up; until then `amend` reports no file list rather than a partial one.
- **Other facts.** `execution.models`, `artifacts.worker`, `knowledge_adapter`,
  `composition.workspace_tooling` and project identity (`project.*`) stay
  fixed after generation or migration.
